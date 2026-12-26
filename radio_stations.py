"""Identify radio streams that Sonos plays without a station name.

Home Assistant hands over only the stream address. Look it up at Radio Browser,
then fall back to the name the stream itself announces (icy-name).
Test an address on the Pi with: python3 radio_stations.py '<uri from /status>'
"""
import asyncio
import ipaddress
import json
import logging
from pathlib import Path
import re
import socket
import sys
import tempfile
import time
from urllib.parse import urljoin, urlsplit

from aiohttp import ClientError, ClientTimeout
from music_covers import MAX_IMAGE, read_limited

LOG = logging.getLogger(__name__)
PREFIX = "x-rincon-mp3radio://"
AGENT = {"User-Agent": "fischmal-music-screen-api/1.1 (+https://github.com/fischmal/music-screen-api)"}
POOL = "all.api.radio-browser.info"
SERVERS = ("de1.api.radio-browser.info", "de2.api.radio-browser.info")
MAX_JSON = 1024 * 1024
MAX_STATIONS = 100
AGE = 30 * 86400
RETRY_MISSING = 3600
RETRY_ERROR = 60
GENERIC = {"no name", "unnamed server", "unspecified name", "this is my server name", "default stream", "stream", "radio"}
# Trailing stream details such as "| MP3 128k" or "(AAC+ 64 kbps)", never bare numbers.
_CODEC = r"(?:mp3|he-?aac(?:v2)?|aacp|aac\+?|ogg|opus|flac|hls|\d{2,3}\s?(?:kbps|kbit/s|kb/s|k))"
TECHNICAL = re.compile(rf"(?:[\s|,/(\[@-]+{_CODEC})+[\s)\]]*$", re.I)
ERRORS = (ClientError, asyncio.TimeoutError, OSError, ValueError)


def public_url(url):
    """Allow web addresses only. Never query or publish addresses in the home network."""
    try:
        parts = urlsplit(url)
        host = parts.hostname or ""
        parts.port
    except ValueError:
        return False
    if parts.scheme not in ("http", "https") or parts.username is not None:
        return False
    try:
        return ipaddress.ip_address(host).is_global
    except ValueError:
        return ("." in host and not host.replace(".", "").isdigit()
                and not host.endswith((".local", ".lan", ".home", ".internal", ".localhost", ".box", ".home.arpa")))


def stream_urls(uri):
    """Undo the Sonos prefix, which hides whether the stream used http or https."""
    if not uri.startswith(PREFIX):
        return []
    rest = uri[len(PREFIX):]
    if rest.startswith(("http://", "https://")):
        urls = [rest]
    else:
        urls = ["https://" + rest, "http://" + rest]
    return [url for url in urls if public_url(url)]


def clean_name(value):
    if not isinstance(value, str):
        return ""
    try:
        value = value.encode("utf-8", "surrogateescape").decode("utf-8")
    except UnicodeDecodeError:
        value = value.encode("utf-8", "surrogateescape").decode("latin-1")
    value = " ".join("".join(c if c.isprintable() else " " for c in value).split())[:100]
    return "" if value.casefold() in GENERIC else value


def short_name(value):
    """Drop stream details and an abbreviation that only repeats the name."""
    value = TECHNICAL.sub("", value).strip() or value
    first, separator, rest = value.partition(" | ")
    if separator and rest.isupper() and len(rest) <= 4 and first[:1].upper() == rest[0]:
        letters = iter(first.upper())
        if all(letter in letters for letter in rest):
            return first
    return value


def station(row, name=""):
    logo = row.get("favicon")
    return {"name": short_name(clean_name(row.get("name"))) or name,
            "logo": logo if isinstance(logo, str) and public_url(logo) else ""}


def best(rows, name=""):
    """Rows are sorted by popularity. Prefer the first one with a usable logo."""
    found = [entry for entry in (station(row, name) for row in rows) if entry["name"]]
    return next((entry for entry in found if entry["logo"]), found[0] if found else None)


def address(url):
    return url.partition("://")[2] if isinstance(url, str) else None


async def servers():
    """Follow the project's advice and resolve the server pool instead of pinning one host."""
    loop = asyncio.get_running_loop()
    names = []
    try:
        for info in await asyncio.wait_for(loop.getaddrinfo(POOL, 443, type=socket.SOCK_STREAM), 5):
            name, _ = await asyncio.wait_for(loop.getnameinfo(info[4], socket.NI_NAMEREQD), 5)
            if name.endswith(".api.radio-browser.info"):
                names.append(name)
    except (OSError, asyncio.TimeoutError):
        pass
    return list(dict.fromkeys([*names, *SERVERS]))[:3]


async def query(session, hosts, path, **params):
    params.update(hidebroken="true", order="clickcount", reverse="true", limit="100")
    error = None
    for host in list(hosts):
        try:
            async with session.get(f"https://{host}/json/stations/{path}", params=params, headers=AGENT,
                                   timeout=ClientTimeout(total=8), allow_redirects=False) as response:
                if response.status != 200:
                    raise ValueError(f"HTTP {response.status}")
                rows = json.loads(await read_limited(response, MAX_JSON) or b"null")
                if not isinstance(rows, list):
                    raise ValueError("Unexpected answer")
                return [row for row in rows if isinstance(row, dict)]
        except ERRORS as err:
            error = err
            hosts.remove(host)
            hosts.append(host)
    raise error or ValueError("No server")


async def stream_name(session, url):
    """Read only the response headers. Leaving the block closes the endless stream."""
    async with session.get(url, headers={**AGENT, "Icy-MetaData": "1"},
                           timeout=ClientTimeout(total=8)) as response:
        return clean_name(response.headers.get("icy-name")) if response.status == 200 else ""


async def identify(session, uri):
    """Return name and logo, None if unknown. Raise if nothing could be asked."""
    urls = stream_urls(uri)
    if not urls:
        return None
    hosts = await servers()
    error = None
    try:
        for url in urls:
            found = best(await query(session, hosts, "byurl", url=url))
            if found:
                return found
    except ERRORS as err:
        error = err

    name = ""
    for url in urls:
        try:
            name = await stream_name(session, url)
        except ERRORS as err:
            LOG.debug("Stream not readable: %s", type(err).__name__)
        if name:
            break
    if not name:
        if error:
            raise error
        return None
    try:
        # byurl knows only the submitted address, Home Assistant plays the resolved one.
        rows = await query(session, hosts, "search", name=name)
    except ERRORS:
        return {"name": short_name(name), "logo": "", "partial": True}
    wanted = {address(url) for url in urls}
    same = [row for row in rows if wanted & {address(row.get("url")), address(row.get("url_resolved"))}]
    exact = [row for row in rows if clean_name(row.get("name")).casefold() == name.casefold()]
    found = best(same, short_name(name)) or {"name": short_name(name), "logo": ""}
    if not found["logo"]:
        found["logo"] = (best(exact, name) or found)["logo"]
    return found


async def fetch_logo(session, url):
    """Follow a few redirects, but check every target."""
    for _ in range(4):
        if not public_url(url):
            return None
        async with session.get(url, headers=AGENT, timeout=ClientTimeout(total=8),
                               allow_redirects=False) as response:
            if response.status in (301, 302, 303, 307, 308):
                url = urljoin(url, response.headers.get("location", ""))
                continue
            return await read_limited(response, MAX_IMAGE) if response.status == 200 else None
    return None


class RadioStations:
    """Resolve the current stream in the background and remember the result."""

    def __init__(self, session, path=None):
        self.session = session
        self.path = path or Path.home() / ".cache/music-screen-api/stations.json"
        self.uri = self.task = None
        self.retry_at = 0
        self.changed = False
        self.known = self._load()

    def _load(self):
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return {uri: dict(row, name=short_name(row["name"])) for uri, row in data.items()
                    if isinstance(row, dict) and isinstance(row.get("name"), str) and row["name"]
                    and isinstance(row.get("logo"), str) and isinstance(row.get("time"), (int, float))}
        except (OSError, ValueError, AttributeError):
            return {}

    def _save(self):
        name = None
        try:
            self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=self.path.parent, delete=False) as tmp:
                name = Path(tmp.name)
                json.dump(self.known, tmp, ensure_ascii=False)
            name.replace(self.path)
        except OSError as err:
            LOG.warning("Station list not saved: %s", type(err).__name__)
            if name:
                name.unlink(missing_ok=True)

    def reset(self):
        if self.task is not None:
            self.task.cancel()
        self.uri = self.task = None
        self.retry_at = 0
        self.changed = False

    def current(self, uri):
        """Return the known station at once. Start a lookup if it is missing or old."""
        if uri != self.uri:
            self.reset()
            self.uri = uri
        row = self.known.get(uri)
        fresh = row and 0 <= time.time() - row["time"] < AGE
        if not fresh and self.task is None and time.monotonic() >= self.retry_at and stream_urls(uri):
            self.task = asyncio.create_task(self._lookup(uri))
        return row

    async def _lookup(self, uri):
        delay = RETRY_MISSING
        try:
            found = await identify(self.session, uri)
            if found and found.pop("partial", False):
                delay = RETRY_ERROR
                stamp = 0  # usable now, but ask again for the logo
            else:
                stamp = time.time()
            if found:
                old = self.known.pop(uri, None)
                if old and not found["logo"]:
                    found["logo"] = old["logo"]
                self.known[uri] = dict(found, time=stamp)
                while len(self.known) > MAX_STATIONS:
                    self.known.pop(next(iter(self.known)))
                self._save()
                self.changed = True
                LOG.info("Radio station identified: %s (%s)", found["name"], "logo" if found["logo"] else "no logo")
            else:
                LOG.info("Radio station unknown, using the generic name")
        except ERRORS as err:
            delay = RETRY_ERROR
            LOG.warning("Radio station lookup failed: %s", type(err).__name__)
        finally:
            if self.task is asyncio.current_task():
                self.task = None
                self.retry_at = time.monotonic() + delay


async def main(uri):
    from aiohttp import ClientSession
    async with ClientSession() as session:
        print(json.dumps(await identify(session, uri), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    asyncio.run(main(sys.argv[1]))
