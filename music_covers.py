"""One active Sonos Spotify image transfer, with a bounded local cache."""
import asyncio
import hashlib
import logging
from pathlib import Path
import tempfile
import time
from urllib.parse import urlsplit

from aiohttp import ClientError
import performance as perf

LOG = logging.getLogger(__name__)
LIMIT = 100 * 1024**2
MAX_IMAGE = 2 * 1024**2
AGE = 30 * 86400


def speaker(url):
    try:
        parts = urlsplit(url or "")
        if (parts.scheme == "http" and parts.hostname and parts.port == 1400
                and parts.username is None and parts.path == "/getaa"
                and "u=x-sonos-spotify" in parts.query.lower()):
            return parts.netloc
    except ValueError:
        pass
    return None


async def read_limited(response, limit):
    """Bound streamed data even for chunked or compressed responses."""
    if response.content_length is not None and response.content_length > limit:
        return None
    data = bytearray()
    async for part in response.content.iter_chunked(65536):
        if len(part) > limit - len(data):
            return None
        data.extend(part)
    return bytes(data)


async def download(session, url):
    async with session.get(url, timeout=10, allow_redirects=False) as response:
        response.raise_for_status()
        return await read_limited(response, MAX_IMAGE)


def prune(directory):
    files = []
    total = 0
    now = time.time()
    for path in directory.glob("*.cover"):
        stat = path.stat()
        if now - stat.st_mtime >= AGE:
            path.unlink()
        else:
            files.append((stat.st_mtime, path, stat.st_size))
            total += stat.st_size
    for _, path, size in sorted(files):
        if total <= LIMIT:
            break
        path.unlink()
        total -= size


class MusicCovers:
    def __init__(self, session, decode, prefetch=True, directory=None):
        self.session = session
        self.decode = decode
        self.prefetch = prefetch
        self.directory = directory or Path.home() / ".cache/music-screen-api/music"
        self.task = None
        self.loading = None
        self.ram = None
        self.reset()

    def cancel(self):
        if self.task:
            self.task.cancel()
        self.task = self.loading = None

    def reset(self):
        self.cancel()
        self.url = self.next_url = self.prepared = self.image = None
        self.changed = False
        self.attempted = False
        self.retry_at = self.deadline = 0

    def path(self, url):
        return self.directory / (hashlib.sha256(url.encode()).hexdigest() + ".cover")

    def read(self, url):
        path = self.path(url)
        try:
            stat = path.stat()
            if stat.st_size <= MAX_IMAGE and time.time() - stat.st_mtime < AGE:
                with perf.stage("decode_ms"):
                    image = self.decode(path.read_bytes())
                if image is not None:
                    return image
            path.unlink()
        except FileNotFoundError:
            pass
        except OSError as error:
            LOG.warning("Music cache read failed: %s", error)
        return None

    def save(self, url, data):
        try:
            self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=self.directory, delete=False) as f:
                tmp = Path(f.name)
                try:
                    f.write(data)
                    f.close()
                    tmp.replace(self.path(url))
                finally:
                    tmp.unlink(missing_ok=True)
            prune(self.directory)
        except OSError as error:
            LOG.warning("Music cache write failed: %s", error)

    def sync(self, url, following):
        """Promote a queued transfer if it just became the current track."""
        if url != self.url:
            if self.loading != url:
                self.cancel()
            self.url = url
            self.image = None
            self.changed = True
            self.retry_at = 0
            self.deadline = time.monotonic() + 15
            self.attempted = False
            if self.prepared and self.prepared[0] == url:
                self.image = self.prepared[1]
                self.source = "prefetch"
            elif self.ram and self.ram[0] == url and time.monotonic() < self.ram[2]:
                self.image = self.ram[1]
                self.source = "ram"
            self.prepared = None
        if not self.prefetch or following == url or speaker(following) != speaker(url):
            following = None
        if following != self.next_url:
            if self.loading and self.loading != url:
                self.cancel()
            self.next_url = following
            self.prepared = None
            self.attempted = False
        self.tick()

    def tick(self):
        if not self.url or self.task:
            return
        if self.image is None:
            if self.retry_at and time.monotonic() >= self.retry_at:
                self.changed = True
            return
        if self.next_url and not self.attempted and time.monotonic() >= self.deadline:
            self.attempted = True
            self.start(self.next_url, True)

    def current(self):
        self.changed = False
        if self.image is None and not self.task and time.monotonic() >= self.retry_at:
            self.image = self.read(self.url)
            self.source = "disk"
            if self.image is None:
                self.start(self.url, False)
        if self.image is not None:
            self.ram = (self.url, self.image, time.monotonic() + 300)
            perf.field("cover", self.source)
            self.source = "ram"
        else:
            perf.field("cover", "music_pending" if self.task else "unavailable")
        return self.image

    def start(self, url, ahead):
        self.loading = url
        self.task = asyncio.create_task(self.resolve(url, ahead))

    async def resolve(self, url, ahead):
        try:
            with perf.measure("prefetch" if ahead else "music_lookup"):
                image = self.read(url) if ahead else None
                perf.field("source", "disk" if image is not None else "network")
                if image is None:
                    with perf.stage("download_ms"):
                        data = await download(self.session, url)
                    if asyncio.current_task() is not self.task:
                        return
                    with perf.stage("decode_ms"):
                        image = self.decode(data)
                    if image is None:
                        perf.field("result", "invalid")
                        return
                    self.save(url, data)
                if self.url == url:
                    self.image = image
                    self.source = "prefetch" if ahead else "network"
                    self.changed = True
                else:
                    self.prepared = (url, image)
                perf.field("result", "ready")
        except (ClientError, asyncio.TimeoutError, OSError, ValueError) as error:
            LOG.warning("Music cover unavailable: %s", type(error).__name__)
        finally:
            if asyncio.current_task() is self.task:
                self.task = self.loading = None
                if self.url == url and self.image is None:
                    self.retry_at = time.monotonic() + (60 if self.retry_at else 10)
