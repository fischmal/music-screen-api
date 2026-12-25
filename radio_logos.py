"""Non-blocking radio artwork lookup. Persist only validated station logos."""
import asyncio
import hashlib
from io import BytesIO
import json
import logging
import performance as perf
import os
from pathlib import Path
import tempfile
import time
from urllib.parse import parse_qs, urlencode, urlsplit

from aiohttp import ClientError
from PIL import Image
from music_covers import MAX_IMAGE, read_limited
from radio_stations import fetch_logo

LOG = logging.getLogger(__name__)
DAY = 86400
MAX_FILE = MAX_IMAGE
MAX_CACHE = 50 * 1024 * 1024
MIN_CANVAS = 240


def candidates(uri):
    """Only follow the Sonos Radio -> TuneIn format, never arbitrary nested URLs."""
    try:
        parts = urlsplit(uri)
        args = parse_qs(parts.query, max_num_fields=16)
        original = args["image"][0]
        inner = urlsplit(original)
    except (ValueError, KeyError, TypeError):
        return []
    if (parts.scheme != "https" or parts.netloc != "sali.sonos.radio"
            or parts.path != "/image" or args.get("partnerId") != ["tunein"]
            or inner.scheme != "https" or inner.netloc != "cdn-profiles.tunein.com"):
        return []
    def proxy(width):
        return "https://sali.sonos.radio/image?" + urlencode(
            {"w": width, "image": original, "partnerId": "tunein"})
    return list(dict.fromkeys([proxy(720), original, proxy(args.get("w", ["60"])[0])]))


async def fetch(session, url):
    async with session.get(url, timeout=8, allow_redirects=False) as response:
        if response.status != 200:
            return None
        return await read_limited(response, MAX_FILE)


def save(directory, path, data):
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=directory, delete=False) as tmp:
        name = Path(tmp.name)
        try:
            tmp.write(data)
            tmp.close()
            name.replace(path)
        finally:
            name.unlink(missing_ok=True)
    files = sorted(directory.glob("*.logo"), key=lambda p: p.stat().st_mtime)
    total = sum(p.stat().st_size for p in files)
    for old in files:
        if total <= MAX_CACHE:
            break
        total -= old.stat().st_size
        old.unlink()


def on_canvas(image):
    """Web logos vary in shape and transparency. The display expects an opaque square."""
    image = image.convert("RGBA")
    edge = max(*image.size, MIN_CANVAS)
    canvas = Image.new("RGB", (edge, edge), "white")
    canvas.paste(image, ((edge - image.width) // 2, (edge - image.height) // 2), image)
    return canvas


class RadioLogos:
    def __init__(self, session, api, decode, directory=None):
        self.session = session
        self.api = api
        self.decode = decode
        self.directory = directory or Path.home() / ".cache/music-screen-api/radio"
        self.favorites = {}
        self.refresh_at = 0
        self.key = self.task = self.image = None
        self.web_logo = ""
        self.retry_at = 0
        self.changed = False

    def _logo(self, data):
        with perf.stage("decode_ms"):
            image = self.decode(data)
        if image is not None:
            with perf.stage("resize_ms"):
                image.thumbnail((720, 720))
        return image

    def reset(self):
        if self.task is not None:
            self.task.cancel()
        self.key = self.task = self.image = None
        self.changed = False
        self.retry_at = 0

    def pause(self):
        if self.task is not None:
            self.task.cancel()
            self.task = None
        self.changed = False

    def needs_update(self):
        return self.changed or (
            self.key is not None and self.image is None and self.task is None
            and time.monotonic() >= self.retry_at
        )

    def current(self, station, url, web_logo=""):
        key = (station.strip().casefold(), url)
        if key != self.key:
            self.reset()
            self.key = key
        self.web_logo = web_logo
        if self.task is None and time.monotonic() >= self.retry_at:
            self.task = asyncio.create_task(self._resolve(*key))
        self.changed = False
        return self.image

    async def _favorite(self, station):
        if time.monotonic() >= self.refresh_at:
            try:
                raw = await fetch(self.session, self.api + "/favorites/detailed")
            except (ClientError, asyncio.TimeoutError, OSError):
                raw = None
            self.refresh_at = time.monotonic() + 60
            if raw:
                rows = json.loads(raw)
                if isinstance(rows, list):
                    self.favorites = {
                        row["title"].strip().casefold(): row["albumArtUri"]
                        for row in rows if isinstance(row, dict)
                        and isinstance(row.get("title"), str)
                        and isinstance(row.get("albumArtUri"), str)
                    }
                    self.refresh_at = time.monotonic() + DAY
        return candidates(self.favorites.get(station, ""))

    async def _resolve(self, station, url):
        with perf.measure("radio_lookup"):
            perf.field("source", "memory" if self.image is not None else "none")
            await self._lookup(station, url)

    async def _lookup(self, station, url):
        try:
            path = self.directory / (hashlib.sha256(station.encode()).hexdigest() + ".logo")
            try:
                if self.image is None and path.stat().st_size <= MAX_FILE:
                    self.image = self._logo(path.read_bytes())
                    if self.image is not None:
                        perf.field("source", "disk")
                        LOG.info("Radio artwork: disk cache for %s", station)
                        self.changed = True
            except OSError:
                pass

            # Always give new track-specific artwork priority over a station logo.
            if url:
                try:
                    with perf.stage("download_ms"):
                        data = await fetch(self.session, url)
                    with perf.stage("decode_ms"):
                        image = self.decode(data)
                    if image is not None:
                        perf.field("source", "speaker")
                        LOG.info("Radio artwork: playback cover for %s", station)
                        self.image = image
                        self.changed = True
                        return
                except (ClientError, asyncio.TimeoutError, ValueError):
                    pass
            if self.image is not None and path.exists() and time.time() - path.stat().st_mtime < 7 * DAY:
                return
            for label, candidate in zip(("Sonos 720", "TuneIn", "Sonos preview"),
                                        await self._favorite(station)):
                try:
                    with perf.stage("download_ms"):
                        data = await fetch(self.session, candidate)
                    image = self._logo(data)
                except (ClientError, asyncio.TimeoutError, ValueError):
                    continue
                if image is not None:
                    self.image = image
                    self.changed = True
                    perf.field("source", label.replace(" ", "_"))
                    save(self.directory, path, data)
                    LOG.info("Station logo cached for %s via %s", station, label)
                    return
            if self.web_logo:
                with perf.stage("download_ms"):
                    data = await fetch_logo(self.session, self.web_logo)
                image = self._logo(data)
                if image is not None:
                    self.image = on_canvas(image)
                    self.changed = True
                    perf.field("source", "Radio_Browser")
                    out = BytesIO()
                    self.image.save(out, "PNG")
                    if out.tell() <= MAX_FILE:
                        save(self.directory, path, out.getvalue())
                    LOG.info("Station logo cached for %s via Radio Browser", station)
        except (OSError, ValueError, ClientError, asyncio.TimeoutError) as err:
            LOG.warning("Radio logo unavailable: %s", type(err).__name__)
        finally:
            if self.task is asyncio.current_task():
                self.task = None
                delay = 60 if self.retry_at else 10
                self.retry_at = time.monotonic() + (300 if self.image is not None else delay)
