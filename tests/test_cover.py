"""Exercise the playback loop without hardware, credentials or network."""
import sys
import unittest
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from PIL import Image
import radio_logos
import music_covers

with patch.dict(sys.modules, {
    "sonos_settings": SimpleNamespace(demaster=False),
    "display_controller": SimpleNamespace(DisplayController=object, SonosDisplaySetupError=Exception),
    "async_demaster": SimpleNamespace(),
    "sonos_user_data": SimpleNamespace(SonosData=object),
    "webhook_handler": SimpleNamespace(SonosWebhook=object),
}):
    import go_sonos_highres as app


class CoverTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        buf = BytesIO()
        Image.new("RGB", (600, 600), "red").save(buf, "PNG")
        self.png = buf.getvalue()
        self.display = SimpleNamespace(is_showing=True, update=Mock(), hide_album=Mock(), show_album=Mock())
        self.track = SimpleNamespace(
            status="PLAYING", type="radio", station="egoFM", trackname="First",
            artist="Artist", image_uri="https://example.org/a", is_track_new=Mock(return_value=True)
        )
        self.download = AsyncMock(return_value=self.png)
        self.enterContext(patch.object(app, "get_image_data", self.download))

    def test_palette_transparency(self):
        buf = BytesIO()
        Image.new("P", (2, 2)).save(buf, "PNG", transparency=0)
        image = app.decode_image(buf.getvalue())
        self.assertEqual(image.mode, "RGBA")
        self.assertEqual(image.getpixel((0, 0))[3], 0)

    async def test_direct_retry_same_title(self):
        self.enterContext(patch.object(app.sys, "path", ["."] + sys.path[1:]))
        self.download.side_effect = [None, None, self.png]
        with patch.object(app, "time", wraps=app.time) as clock:
            for now, calls in [(0, 1), (9, 1), (10, 2), (69, 2), (70, 3), (140, 3)]:
                clock.monotonic.return_value = now
                await self.redraw()
                self.track.is_track_new.return_value = False
                self.assertEqual(self.download.await_count, calls)

    async def redraw(self):
        await app.redraw(None, self.track, self.display)

    async def test_outage_and_same_track_recovery(self):
        await self.redraw()
        self.display.update.reset_mock()
        self.display.hide_album.side_effect = lambda: setattr(self.display, "is_showing", False)
        self.track.status = "API error"
        for self.track.failures in range(1, 6):
            await self.redraw()
        self.display.hide_album.assert_not_called()
        with self.assertLogs(app.__name__, level="WARNING") as logs:
            for self.track.failures in range(6, 101):
                await self.redraw()
                self.display.hide_album.assert_called_once_with()
        self.assertEqual(len(logs.records), 1)
        self.display.update.assert_not_called()
        self.track.status = "PLAYING"
        self.track.failures = 0
        self.track.is_track_new.return_value = False
        await self.redraw()
        self.display.show_album.assert_called_once_with()
        self.display.update.assert_called_once()
        self.download.assert_awaited_once()

    async def test_outage_while_already_dark(self):
        self.display.is_showing = False
        self.track.status = "API error"
        self.track.failures = 10
        await self.redraw()
        self.display.hide_album.assert_not_called()
        self.display.show_album.assert_not_called()
        self.display.update.assert_not_called()

    async def test_outage_pauses_radio_without_waking_on_stop(self):
        self.display.radio_logos = Mock()
        self.track.status = "API error"
        self.track.failures = 6
        with self.assertLogs(app.__name__, level="WARNING"):
            await self.redraw()
        self.display.radio_logos.pause.assert_called_once_with()
        self.display.hide_album.assert_called_once_with()
        self.display.is_showing = False
        self.track.status = "STOPPED"
        await self.redraw()
        self.display.show_album.assert_not_called()
        self.display.update.assert_not_called()

    async def test_radio_updates_text_without_reloading(self):
        await self.redraw()
        self.track.trackname = "News"
        await self.redraw()
        self.assertEqual(self.display.update.call_count, 2)
        self.assertEqual(self.display.update.call_args.args[2].trackname, "News")
        self.download.assert_awaited_once()

    async def test_music_uses_url_not_album_name(self):
        self.track.type = "track"
        await self.redraw()
        self.track.trackname = "Second"
        await self.redraw()
        self.download.assert_awaited_once()
        self.track.image_uri += "2"
        await self.redraw()
        self.assertEqual(self.download.await_count, 2)

    async def test_station_change_breaks_cache(self):
        await self.redraw()
        self.track.station = "Fritz"
        await self.redraw()
        self.assertEqual(self.download.await_count, 2)

    async def test_expired_image_reloads(self):
        await self.redraw()
        key, expires, data = self.display._last_cover
        self.display._last_cover = key, expires - app.COVER_TTL, data
        await self.redraw()
        self.assertEqual(self.download.await_count, 2)

    async def test_truncated_image_falls_back_and_retries_on_next_title(self):
        self.download.side_effect = [self.png[:len(self.png)//2], self.png]
        with patch.object(app.sys, "path", ["."] + sys.path[1:]):
            await self.redraw()
        fallback = self.display.update.call_args.args[1]
        self.assertTrue(fallback.filename.endswith("sonos.png"))
        fallback.close()
        await self.redraw()
        self.assertEqual(self.download.await_count, 2)
        self.assertEqual(self.display.update.call_args.args[1].size, (600, 600))

    async def test_pause_resume_reuses_logo(self):
        await self.redraw()
        self.track.status = "PAUSED_PLAYBACK"
        await self.redraw()
        self.display.hide_album.assert_called_once()
        self.display.is_showing = False
        self.track.status = "PLAYING"
        self.track.is_track_new.return_value = False
        await self.redraw()
        self.display.show_album.assert_called_once()
        self.download.assert_awaited_once()

    async def test_unchanged_poll(self):
        self.track.is_track_new.return_value = False
        await self.redraw()
        self.download.assert_not_awaited()
        self.display.update.assert_not_called()

    async def test_spotify_redraw_before_and_after_download(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        folder = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(sys, "path", ["."] + sys.path[1:]))
        self.track.type = "track"
        self.track.image_uri = "http://192.168.1.2:1400/getaa?u=x-sonos-spotify%3atrack"
        self.track.next_image_uri = None
        music = self.display.music_covers = app.MusicCovers(None, app.decode_image, directory=folder)
        with patch.object(music_covers, "download", new_callable=AsyncMock, return_value=self.png) as download:
            await self.redraw()
            self.display.update.assert_called_once()
            self.assertIsNone(music.image)
            await music.task
            self.track.is_track_new.return_value = False
            await self.redraw()
            await self.redraw()
            self.assertEqual(self.display.update.call_count, 2)
            self.assertIs(self.display.update.call_args.args[1], music.image)
            self.track.status = "PAUSED_PLAYBACK"
            await self.redraw()
            self.display.hide_album.assert_called_once()
            self.assertIsNone(music.url)
            download.assert_awaited_once()

    async def test_timing_cache_and_privacy(self):
        self.track.type = "track"
        with patch.object(app.perf, "enabled", True), self.assertLogs("performance") as logs:
            for _ in range(2):
                with app.perf.measure("poll"):
                    await self.redraw()
        first, second = logs.output
        self.assertIn("cover=network", first)
        self.assertIn("download_ms=", first)
        self.assertIn("cover=ram", second)
        self.assertNotIn("download_ms=", second)
        for line in logs.output:
            for field in ("decode_ms=", "display_ms=", "total_ms="):
                self.assertIn(field, line)
            self.assertNotIn(self.track.image_uri, line)
            self.assertNotIn(self.track.trackname, line)

    async def test_default_and_idle_are_quiet(self):
        with self.assertNoLogs("performance"):
            with app.perf.measure("poll"):
                await self.redraw()
            self.track.is_track_new.return_value = False
            with patch.object(app.perf, "enabled", True), app.perf.measure("poll"):
                await self.redraw()

    def test_timing_nested_resize(self):
        with patch.object(app.perf, "enabled", True), self.assertLogs("performance") as logs:
            with patch.object(app.perf.time, "perf_counter", side_effect=[0., 1., 2., 3., 5., 6.]):
                with app.perf.measure("poll"), app.perf.stage("display_ms"):
                    with app.perf.stage("resize_ms"):
                        pass
        self.assertIn("resize_ms=1000.0", logs.output[0])
        self.assertIn("ui_ms=3000.0", logs.output[0])
        self.assertIn("total_ms=6000.0", logs.output[0])

    def test_invalid_bytes(self):
        self.assertIsNone(app.decode_image(b"invalid"))


class RadioTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        import json
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from urllib.parse import urlencode

        self.directory = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(sys, "path", ["."] + sys.path[1:]))
        self.api = "http://localhost:5005"
        self.origin = "https://cdn-profiles.tunein.com/station/logo.png?t=1"
        self.favorite = "https://sali.sonos.radio/image?" + urlencode(
            {"w": 60, "image": self.origin, "partnerId": "tunein"})
        self.rows = json.dumps([{"title": "egoFM", "albumArtUri": self.favorite}]).encode()
        out = BytesIO()
        Image.new("RGB", (600, 600), "blue").save(out, "PNG")
        self.png = out.getvalue()
        self.fetch = self.enterContext(patch("radio_logos.fetch", new_callable=AsyncMock))
        self.logos = app.RadioLogos(None, self.api, app.decode_image, self.directory)

    async def resolve(self, station="egoFM", url="http://speaker/getaa"):
        self.logos.current(station, url)
        if self.logos.task:
            await self.logos.task
        return self.logos.image

    async def test_truncated_speaker_then_high_res_and_restart(self):
        broken = self.png[:len(self.png)//2]
        self.fetch.side_effect = [broken, self.rows, self.png, broken]
        self.assertEqual((await self.resolve()).size, (600, 600))
        self.assertIn("w=720", self.fetch.await_args.args[1])
        self.logos = app.RadioLogos(None, self.api, app.decode_image, self.directory)
        self.assertEqual((await self.resolve()).size, (600, 600))
        self.assertEqual(self.fetch.await_count, 4)

    async def test_lookup_has_own_timing(self):
        self.fetch.return_value = self.png
        with patch.object(app.perf, "enabled", True), self.assertLogs("performance") as logs:
            with app.perf.measure("poll"), app.perf.stage("display_ms"):
                await self.resolve()
        lookup, frame = logs.output
        self.assertIn("trigger=radio_lookup", lookup)
        self.assertIn("source=speaker", lookup)
        self.assertIn("parent=", lookup)
        self.assertNotIn("download_ms=", frame)

    async def test_original_then_preview(self):
        self.fetch.side_effect = [None, self.rows, TimeoutError(), b"broken", self.png]
        self.assertIsNotNone(await self.resolve())
        self.assertEqual(self.fetch.await_args_list[-2].args[1], self.origin)
        self.assertEqual(self.fetch.await_args.args[1], self.favorite)

    async def test_new_url_has_priority(self):
        self.fetch.side_effect = [self.png, self.png]
        await self.resolve()
        await self.resolve()
        await self.resolve(url="http://speaker/new")
        self.assertEqual(self.fetch.await_count, 2)
        self.assertEqual(list(self.directory.iterdir()), [])

    async def test_stale_logo_survives_timeout(self):
        import os
        self.fetch.side_effect = [None, self.rows, self.png, None, TimeoutError()]
        await self.resolve()
        path, = self.directory.glob("*.logo")
        os.utime(path, (0, 0))
        self.logos = app.RadioLogos(None, self.api, app.decode_image, self.directory)
        self.assertIsNotNone(await self.resolve())
        self.assertEqual(path.read_bytes(), self.png)

    async def test_failure_is_throttled(self):
        self.fetch.side_effect = [None, TimeoutError()]
        self.assertIsNone(await self.resolve())
        self.assertIsNone(await self.resolve())
        self.assertEqual(self.fetch.await_count, 2)

    async def test_invalid_favorite_hosts(self):

        for url in (self.favorite.replace("tunein.com", "example.org"),
                    self.favorite.replace("sali.sonos.radio", "localhost")):
            self.assertEqual(radio_logos.candidates(url), [])

    async def test_switch_and_pause_cancel_slow_lookup(self):
        import asyncio
        started = asyncio.Event()

        async def slow(session, url):
            if url.endswith("/detailed"):
                started.set()
                await asyncio.Event().wait()
            return None

        self.fetch.side_effect = slow
        self.logos.current("egoFM", "a")
        await asyncio.wait_for(started.wait(), 1)
        old = self.logos.task
        self.logos.current("Fritz", "b")
        await asyncio.sleep(0)
        self.assertTrue(old.cancelled())
        current = self.logos.task
        self.logos.pause()
        await asyncio.sleep(0)
        self.assertTrue(current.cancelled())
        self.assertFalse(self.logos.changed)

    async def test_background_result_displayed_without_title_change(self):
        self.fetch.side_effect = [None, self.rows, self.png]
        display = SimpleNamespace(is_showing=True, update=Mock(), radio_logos=self.logos)
        track = SimpleNamespace(status="PLAYING", type="radio", station="egoFM",
                                trackname="News", artist="egoFM", image_uri="a",
                                is_track_new=Mock(side_effect=[True, False, True]))
        await app.redraw(None, track, display)
        display.update.call_args.args[1].close()
        await self.logos.task
        await app.redraw(None, track, display)
        self.assertEqual(display.update.call_args.args[1].size, (600, 600))
        track.trackname = "Weather"
        await app.redraw(None, track, display)
        self.assertEqual(self.fetch.await_count, 3)
        self.assertEqual(display.update.call_count, 3)

    async def test_prune_oldest_logo(self):
        import os
        old = self.directory / "old.logo"
        old.write_bytes(self.png)
        os.utime(old, (0, 0))
        self.fetch.side_effect = [None, self.rows, self.png]
        with patch.object(radio_logos, "MAX_CACHE", len(self.png)):
            await self.resolve()
        self.assertFalse(old.exists())
        self.assertEqual(len(list(self.directory.glob("*.logo"))), 1)


class TransportTests(unittest.IsolatedAsyncioTestCase):
    async def test_local_http_and_size_limit(self):
        from aiohttp import web
        from aiohttp.test_utils import TestClient, TestServer

        async def handler(request):
            return web.Response(body=b"12345")

        server = web.Application()
        server.router.add_get("/cover", handler)
        async with TestClient(TestServer(server)) as client:
            url = str(client.make_url("/cover"))
            self.assertEqual(await radio_logos.fetch(client.session, url), b"12345")
            with patch.object(radio_logos, "MAX_FILE", 4):
                self.assertIsNone(await radio_logos.fetch(client.session, url))


class ImageLimitTests(unittest.IsolatedAsyncioTestCase):
    @staticmethod
    def png_header(width, height):
        # Alter only the header of a tiny file, never allocate the advertised bitmap.
        import struct
        import zlib
        stream = BytesIO()
        Image.new("RGB", (1, 1)).save(stream, "PNG")
        raw = stream.getvalue()
        header = raw[12:16] + struct.pack(">II", width, height) + raw[24:29]
        return raw[:12] + header + struct.pack(">I", zlib.crc32(header)) + raw[33:]

    def test_large_png_rejected_before_load(self):
        from PIL import PngImagePlugin
        with patch.object(PngImagePlugin.PngImageFile, "load") as load:
            for size in ((9000, 9000), (4097, 1), (1, 4097)):
                with self.assertLogs(app.__name__, level="WARNING") as logs:
                    self.assertIsNone(app.decode_image(self.png_header(*size)))
                self.assertIn("dimensions exceed", logs.output[0])
            load.assert_not_called()

    def test_jpeg_scaled_by_decoder(self):
        stream = BytesIO()
        with Image.new("L", (3000, 3000)) as source:
            source.save(stream, "JPEG")
        with app.decode_image(stream.getvalue()) as image:
            self.assertEqual(image.size, (750, 750))

    def test_png_edge_and_retained_size(self):
        for size, expected in ((720, 720), (1500, 1440), (4096, 1440)):
            stream = BytesIO()
            Image.new("RGB", (size, 10)).save(stream, "PNG")
            with app.decode_image(stream.getvalue()) as image:
                self.assertEqual(image.width, expected)

    def test_byte_limit_before_open(self):
        with patch.object(app.Image, "open") as opened:
            self.assertIsNone(app.decode_image(bytes(2 * 1024**2 + 1)))
            opened.assert_not_called()

    async def test_stream_limits_across_sources(self):
        from aiohttp import web
        from aiohttp.test_utils import TestClient, TestServer

        async def handler(request):
            if request.path == "/fixed":
                return web.Response(body=b"12345", content_type="image/png")
            response = web.StreamResponse(headers={"Content-Type": "image/png"})
            await response.prepare(request)
            await response.write(b"1234")
            if request.path == "/over":
                await response.write(b"5")
            await response.write_eof()
            return response

        server = web.Application()
        server.router.add_get("/{path}", handler)
        async with TestClient(TestServer(server)) as client:
            for module, name, fetch in ((app, "MAX_IMAGE", app.get_image_data),
                                        (music_covers, "MAX_IMAGE", music_covers.download),
                                        (radio_logos, "MAX_FILE", radio_logos.fetch)):
                with patch.object(module, name, 4):
                    for path, expected in (("/fixed", None), ("/over", None), ("/exact", b"1234")):
                        self.assertEqual(await fetch(client.session, str(client.make_url(path))), expected)

    async def test_oversized_cover_not_cached(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        folder = Path(self.enterContext(TemporaryDirectory()))
        music = music_covers.MusicCovers(None, app.decode_image, directory=folder)
        url = "http://localhost:1400/getaa?u=x-sonos-spotify%3atrack"
        with patch.object(music_covers, "download", return_value=self.png_header(9000, 9000)):
            music.sync(url, None)
            music.current()
            await music.task
        self.assertIsNone(music.image)
        self.assertFalse(list(folder.iterdir()))

    def test_existing_oversized_cache_entry_removed(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        folder = Path(self.enterContext(TemporaryDirectory()))
        music = music_covers.MusicCovers(None, app.decode_image, directory=folder)
        url = "http://localhost:1400/getaa?u=x-sonos-spotify%3atrack"
        path = music.path(url)
        path.write_bytes(self.png_header(9000, 9000))
        with self.assertLogs(app.__name__, level="WARNING"):
            self.assertIsNone(music.read(url))
        self.assertFalse(path.exists())

    async def test_fallback_then_valid_replacement(self):
        display = SimpleNamespace(is_showing=True, update=Mock())
        track = SimpleNamespace(status="PLAYING", type="track", trackname="Song", artist="Artist",
                                station="", image_uri="https://example.org/a", is_track_new=lambda: True)
        valid = BytesIO()
        Image.new("RGB", (720, 720)).save(valid, "PNG")
        with patch.object(sys, "path", ["."] + sys.path[1:]), patch.object(
                app, "get_image_data", side_effect=[self.png_header(9000, 9000), valid.getvalue()]):
            with self.assertLogs(app.__name__, level="WARNING"):
                await app.redraw(None, track, display)
            self.assertTrue(display.update.call_args.args[1].filename.endswith("sonos.png"))
            self.assertFalse(hasattr(display, "_last_cover"))
            await app.redraw(None, track, display)
            self.assertEqual(display.update.call_args.args[1].size, (720, 720))


class ConcurrentFrameTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        import asyncio
        self.started = asyncio.Event()
        self.release = asyncio.Event()
        self.frames = []
        self.display = SimpleNamespace(is_showing=True, hide_album=Mock(),
            update=lambda code, image, data: self.frames.append((data.trackname, image.getpixel((0, 0)))))
        self.data = SimpleNamespace(status="PLAYING", trackname="A", type="track",
                                    artist="Artist", station="", image_uri="a",
                                    is_track_new=Mock(return_value=True))
        self.cancelled = False

        async def fetch(session, url):
            if url == "a":
                self.started.set()
                try:
                    await self.release.wait()
                except asyncio.CancelledError:
                    # Even a late result from a transport that ignores cancellation must be dropped.
                    self.cancelled = True
            buf = BytesIO()
            Image.new("RGB", (2, 2), "red" if url == "a" else "blue").save(buf, "PNG")
            return buf.getvalue()

        self.enterContext(patch.object(app, "get_image_data", side_effect=fetch))
        self.first = asyncio.create_task(app.redraw(None, self.data, self.display))
        await asyncio.wait_for(self.started.wait(), 2)

    async def finish(self):
        import asyncio
        await asyncio.wait_for(app.redraw(None, self.data, self.display), 2)
        await self.first
        self.assertIsNone(self.display._render_task)
        self.assertFalse(self.display._render_lock.locked())

    async def test_new_title_wins_over_late_cover(self):
        self.data.trackname = "B"
        self.data.image_uri = "b"
        await self.finish()
        self.assertTrue(self.cancelled)
        self.assertEqual(self.frames, [("B", (0, 0, 255))])
        self.assertEqual(self.display._last_cover[0][0], "b")

    async def test_pause_discards_pending_cover(self):
        self.data.status = "PAUSED_PLAYBACK"
        await self.finish()
        self.display.hide_album.assert_called_once()
        self.assertEqual(self.frames, [])
        self.assertFalse(hasattr(self.display, "_last_cover"))

    async def test_same_title_does_not_cancel(self):
        self.data.is_track_new.return_value = False
        self.release.set()
        await self.finish()
        self.assertFalse(self.cancelled)
        self.assertEqual(self.frames, [("A", (255, 0, 0))])

    async def test_shutdown_propagates(self):
        import asyncio
        self.first.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await self.first
        self.assertTrue(self.cancelled)
        self.assertFalse(self.display._render_lock.locked())
        self.assertEqual(self.frames, [])

    async def test_room_change_without_callback(self):
        self.data.room = "Bad"
        self.release.set()
        await self.first
        self.assertEqual(self.frames, [])
        self.data.is_track_new.return_value = False
        await self.finish()
        self.assertEqual(self.frames, [("A", (255, 0, 0))])
