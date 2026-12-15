"""Exercise the playback loop without hardware, credentials or network."""
import sys
import unittest
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from PIL import Image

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

    async def redraw(self):
        await app.redraw(None, self.track, self.display)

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

    def test_invalid_bytes(self):
        self.assertIsNone(app.decode_image(b"invalid"))
