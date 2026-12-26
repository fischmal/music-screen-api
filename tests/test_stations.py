import asyncio
from io import BytesIO
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

from aiohttp import ClientError, ClientSession, web
from PIL import Image

import radio_logos
import radio_stations as rs

with patch.dict(sys.modules, {"sonos_settings": SimpleNamespace(artist_and_album_newlook=True)}):
    import sonos_user_data as api

URI = "x-rincon-mp3radio://st01.sslstream.dlf.de/dlf/01/128/mp3/stream.mp3?aggregator=web"
HTTPS = "https://" + URI[len(rs.PREFIX):]
LOGO = "https://www.example.org/logo.png"
DLF = {"name": " Deutschlandfunk ", "favicon": LOGO, "url": "https://short.example.org/dlf", "url_resolved": HTTPS}


def event(title="Hintergrund", station="", uri=URI):
    return {"playbackState": "PLAYING", "currentTrack": {
        "type": "radio", "title": title, "stationName": station, "uri": uri}}


class AddressTests(unittest.TestCase):
    def test_stream_urls(self):
        self.assertEqual(rs.stream_urls(URI), [HTTPS, HTTPS.replace("https", "http", 1)])
        self.assertEqual(rs.stream_urls(rs.PREFIX + "http://a.de/x"), ["http://a.de/x"])
        for uri in ("", "x-sonosapi-stream:s1", "spotify:track:1", rs.PREFIX + "192.168.1.5:8000/live",
                    rs.PREFIX + "icecast:8000/live", rs.PREFIX + "pi.fritz.box/live", rs.PREFIX + "a:b@c.de/x",
                    rs.PREFIX + "[::1]/x", rs.PREFIX + "127.1/x", rs.PREFIX + "a.de:xx/"):
            with self.subTest(uri):
                self.assertEqual(rs.stream_urls(uri), [])

    def test_names(self):
        self.assertEqual(rs.clean_name(" egoFM\r\n Live "), "egoFM Live")
        self.assertEqual(rs.clean_name(b"Fr\xfchst\xfcck".decode("utf-8", "surrogateescape")), "Frühstück")
        for value in (None, 5, "", "no name", "Unspecified name"):
            self.assertEqual(rs.clean_name(value), "")

    def test_short_names(self):
        for value, expected in (("Deutschlandfunk | DLF | MP3 128k", "Deutschlandfunk"),
                                ("egoFM Bayern (AAC+ 64 kbps)", "egoFM Bayern"),
                                ("NDR Info - 128 kbit/s MP3", "NDR Info"),
                                ("ANTENNE BAYERN | Top 40", "ANTENNE BAYERN | Top 40"),
                                ("SWR3 | POP", "SWR3 | POP"), ("Radio 100", "Radio 100"),
                                ("BAYERN 3", "BAYERN 3"), ("1LIVE", "1LIVE"), ("MP3 128k", "MP3"), ("", "")):
            with self.subTest(value):
                self.assertEqual(rs.short_name(value), expected)

    def test_prefers_logo_and_rejects_local_logo(self):
        rows = [{"name": "A", "favicon": "http://10.0.0.1/a.png"}, {"name": "B", "favicon": LOGO}]
        self.assertEqual(rs.best(rows), {"name": "B", "logo": LOGO})
        self.assertEqual(rs.best(rows[:1]), {"name": "A", "logo": ""})
        self.assertIsNone(rs.best([]))


class IdentifyTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.enterContext(patch.object(rs, "servers", new=AsyncMock(return_value=["x"])))
        self.query = self.enterContext(patch.object(rs, "query", new_callable=AsyncMock))
        self.icy = self.enterContext(patch.object(rs, "stream_name", new_callable=AsyncMock))

    async def test_direct_hit(self):
        self.query.side_effect = [[], [DLF]]
        self.assertEqual(await rs.identify(None, URI), {"name": "Deutschlandfunk", "logo": LOGO})
        self.icy.assert_not_awaited()

    async def test_resolved_address_via_stream_name(self):
        other = dict(DLF, name="DLF Nova", url_resolved="https://other.example.org/")
        self.query.side_effect = [[], [], [other, DLF]]
        self.icy.return_value = "DLF"
        self.assertEqual((await rs.identify(None, URI))["name"], "Deutschlandfunk")

    async def test_only_same_name_lends_logo(self):
        for name, logo in (("DLF", LOGO), ("DLF Nova", "")):
            self.query.side_effect = [[], [], [{"name": name, "favicon": LOGO}]]
            self.icy.return_value = "DLF"
            self.assertEqual(await rs.identify(None, URI), {"name": "DLF", "logo": logo})

    async def test_directory_offline(self):
        self.query.side_effect = ClientError()
        self.icy.return_value = "DLF"
        self.assertTrue((await rs.identify(None, URI))["partial"])
        self.icy.return_value = ""
        with self.assertRaises(ClientError):
            await rs.identify(None, URI)

    async def test_unknown_and_local(self):
        self.query.return_value = []
        self.icy.return_value = ""
        self.assertIsNone(await rs.identify(None, URI))
        self.query.reset_mock()
        self.assertIsNone(await rs.identify(None, rs.PREFIX + "192.168.1.5:8000/live"))
        self.query.assert_not_awaited()


class StationTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())) / "sub/stations.json"
        self.identify = self.enterContext(patch.object(rs, "identify", new_callable=AsyncMock))
        self.identify.return_value = {"name": "Deutschlandfunk", "logo": LOGO}
        self.stations = rs.RadioStations(None, self.path)
        self.data = api.SonosData("localhost", 5005, "Küche", None, self.stations)

    async def test_name_appears_and_survives_restart(self):
        await self.data.refresh(event())
        self.assertEqual((self.data.station, self.data.trackname), ("Radio", "Hintergrund"))
        await self.stations.task
        self.assertTrue(self.stations.changed)
        self.data.is_track_new()
        await self.data.refresh(event())
        self.assertTrue(self.data.is_track_new())
        self.assertEqual((self.data.station, self.data.artist, self.data.station_logo),
                         ("Deutschlandfunk", "Deutschlandfunk", LOGO))
        again = rs.RadioStations(None, self.path)
        self.assertEqual(again.current(URI)["name"], "Deutschlandfunk")
        self.assertIsNone(again.task)
        self.assertEqual(self.identify.await_count, 1)

    async def test_song_split_like_favorite(self):
        self.stations.current(URI)
        await self.stations.task
        await self.data.refresh(event("Bilderbuch - Bungalow"))
        self.assertEqual((self.data.artist, self.data.trackname), ("Bilderbuch", "Bungalow"))

    async def test_file_name_is_no_title(self):
        uri = rs.PREFIX + "streams.example.org/egofm.mp3?ar-distributor=radio-browser&x=a%20b"
        self.identify.return_value = {"name": "egoFM Bayern", "logo": LOGO}
        await self.data.refresh(event(uri.rpartition("/")[2], uri=uri))
        self.assertEqual((self.data.station, self.data.trackname), ("Radio", ""))
        await self.stations.task
        for title in (uri.rpartition("/")[2], "egofm.mp3?ar-distributor=radio-browser&x=a b"):
            await self.data.refresh(event(title, uri=uri))
            self.assertEqual((self.data.trackname, self.data.artist), ("", "egoFM Bayern"))
        await self.data.refresh(event("Mr. Brightside", uri=uri))
        self.assertEqual(self.data.trackname, "Mr. Brightside")

    async def test_long_name_in_existing_cache_is_shortened(self):
        self.path.parent.mkdir()
        self.path.write_text(json.dumps({URI: {"name": "Deutschlandfunk | DLF | MP3 128k", "logo": LOGO, "time": 9e9}}))
        self.assertEqual(rs.RadioStations(None, self.path).known[URI]["name"], "Deutschlandfunk")

    async def test_favorite_is_untouched(self):
        await self.data.refresh(event(station="egoFM"))
        self.assertEqual((self.data.station, self.data.station_logo), ("egoFM", ""))
        self.identify.assert_not_called()

    async def test_logo_does_not_leak_to_next_station(self):
        self.stations.current(URI)
        await self.stations.task
        await self.data.refresh(event())
        await self.data.refresh(event(station="egoFM"))
        self.assertEqual(self.data.station_logo, "")

    async def test_switch_cancels_and_failure_is_throttled(self):
        async def slow(*_):
            await asyncio.sleep(9)
        self.identify.side_effect = slow
        self.stations.current(URI)
        first = self.stations.task
        await asyncio.sleep(0)
        self.identify.side_effect = ClientError()
        self.stations.current(URI + "&b")
        await self.stations.task
        await asyncio.gather(first, return_exceptions=True)
        self.assertTrue(first.cancelled())
        self.assertIsNone(self.stations.current(URI + "&b"))
        self.assertIsNone(self.stations.task)

    async def test_partial_result_is_asked_again(self):
        self.identify.return_value = {"name": "DLF", "logo": "", "partial": True}
        self.stations.current(URI)
        await self.stations.task
        self.assertEqual(self.stations.current(URI)["name"], "DLF")
        self.assertIsNone(self.stations.task)
        self.stations.retry_at = 0
        self.stations.current(URI)
        self.assertIsNotNone(self.stations.task)
        await self.stations.task

    async def test_damaged_file_and_limit(self):
        self.path.parent.mkdir()
        for text in ("{", "[]", '{"a": 1, "b": {"name": 3}}'):
            self.path.write_text(text)
            self.assertEqual(rs.RadioStations(None, self.path).known, {})
        with patch.object(rs, "MAX_STATIONS", 2):
            for n in range(4):
                self.stations.current(f"{URI}&n={n}")
                await self.stations.task
        self.assertEqual(len(json.loads(self.path.read_text())), 2)


class NetworkTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        out = BytesIO()
        Image.new("RGBA", (100, 50), (255, 0, 0, 255)).save(out, "PNG")
        self.png = out.getvalue()

        async def stream(request):
            self.icy = request.headers.get("Icy-MetaData")
            response = web.StreamResponse(headers={"icy-name": "egoFM", "Content-Type": "audio/mpeg"})
            await response.prepare(request)
            try:
                while True:
                    await response.write(b"x" * 1000)
                    await asyncio.sleep(0.01)
            except (ConnectionError, asyncio.CancelledError):
                pass
            return response

        async def logo(_):
            return web.Response(body=self.png, content_type="image/png")

        async def moved(_):
            raise web.HTTPFound("/logo")

        async def loop(_):
            raise web.HTTPFound("/loop")

        app = web.Application()
        app.add_routes([web.get("/stream", stream), web.get("/logo", logo),
                        web.get("/moved", moved), web.get("/loop", loop)])
        runner = web.AppRunner(app, shutdown_timeout=0.1)
        await runner.setup()
        self.addAsyncCleanup(runner.cleanup)
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        self.base = f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}"
        self.session = ClientSession()
        self.addAsyncCleanup(self.session.close)

    async def test_endless_stream_returns_name(self):
        self.assertEqual(await asyncio.wait_for(rs.stream_name(self.session, self.base + "/stream"), 2), "egoFM")
        self.assertEqual(self.icy, "1")

    async def test_logo_redirects(self):
        self.assertIsNone(await rs.fetch_logo(self.session, self.base + "/logo"))
        with patch.object(rs, "public_url", return_value=True):
            self.assertEqual(await rs.fetch_logo(self.session, self.base + "/moved"), self.png)
            self.assertIsNone(await rs.fetch_logo(self.session, self.base + "/loop"))

    async def test_web_logo_becomes_square_and_cached(self):
        def decode(data):
            return Image.open(BytesIO(data)) if data else None
        with TemporaryDirectory() as folder, \
                patch.object(radio_logos, "fetch", new=AsyncMock(return_value=b"[]")), \
                patch.object(radio_logos, "fetch_logo", new=AsyncMock(return_value=self.png)) as fetch:
            for _ in range(2):
                logos = radio_logos.RadioLogos(None, "http://x", decode, Path(folder))
                logos.current("Deutschlandfunk", "", LOGO)
                await logos.task
                self.assertEqual((logos.image.size, logos.image.mode), ((240, 240), "RGB"))
                self.assertEqual(logos.image.getpixel((0, 0)), (255, 255, 255))
                self.assertEqual(logos.image.getpixel((120, 120)), (255, 0, 0))
            self.assertEqual(fetch.await_count, 1)


if __name__ == "__main__":
    unittest.main()
