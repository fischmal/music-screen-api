import asyncio
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from aiohttp import ClientError

with patch.dict(sys.modules, {"sonos_settings": SimpleNamespace(artist_and_album_newlook=True)}):
    import sonos_user_data as api


class StateTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.http = MagicMock()
        self.response = self.http.get.return_value.__aenter__.return_value
        self.response.raise_for_status = MagicMock()
        self.response.json = AsyncMock(return_value={"playbackState": "STOPPED"})
        self.data = api.SonosData("localhost", 5005, "Küche", self.http)
        self.clock = self.enterContext(patch.object(api, "time")).monotonic
        self.clock.return_value = 100

    async def test_retry_then_recover(self):
        self.response.json.side_effect = [asyncio.TimeoutError(), ClientError(), ValueError(),
                                          {}, None, {"playbackState": "STOPPED"}]
        with self.assertLogs(api.__name__, level="INFO"):
            for delay in (1, 2, 4, 8, 8):
                await self.data.refresh()
                self.assertFalse(self.data.poll_due(1, 60))
                self.clock.return_value += delay
                self.assertTrue(self.data.poll_due(1, 60))
            await self.data.refresh()
        self.assertEqual(self.data.failures, 0)
        self.assertEqual(self.data.status, "STOPPED")
        self.assertEqual(self.http.get.call_args.kwargs["timeout"].total, 4)
        self.assertFalse(self.data.poll_due(1, 60))

    async def test_radio_nulls(self):
        self.response.json.return_value = {"playbackState": "PLAYING", "currentTrack": {
            "type": "radio", "stationName": "egoFM", "title": None, "album": None,
            "albumArtUri": None, "artist": None}}
        await self.data.refresh()
        self.assertEqual(self.data.station, "egoFM")
        self.assertEqual(self.data.trackname, "")

    async def test_missing_track(self):
        self.response.json.return_value = {"playbackState": "PLAYING"}
        with self.assertLogs(api.__name__):
            await self.data.refresh()
        self.assertEqual(self.data.status, "API error")

    async def test_webhook_wins(self):
        async def late():
            await self.data.refresh({"playbackState": "PAUSED_PLAYBACK"})
            return {"playbackState": "STOPPED"}
        self.response.json.side_effect = late
        await self.data.refresh()
        self.assertEqual(self.data.status, "PAUSED_PLAYBACK")
        self.clock.return_value += 131
        with self.assertLogs(api.__name__):
            self.assertTrue(self.data.poll_due(1, 60))
        self.assertFalse(self.data.webhook_active)

    async def test_stop(self):
        self.response.json.side_effect = asyncio.CancelledError
        with self.assertRaises(asyncio.CancelledError):
            await self.data.refresh()
        self.assertFalse(self.data.failures)

    async def test_http_error_skips_json(self):
        self.response.raise_for_status.side_effect = ClientError()
        with self.assertLogs(api.__name__):
            await self.data.refresh()
        self.response.json.assert_not_awaited()
        self.assertEqual(self.data.failures, 1)

    async def test_next_without_type_and_queue_change(self):
        for suffix in ("one", "two"):
            uri = "http://192.168.1.2:1400/getaa?u=x-sonos-spotify" + suffix
            await self.data.refresh({"playbackState": "PLAYING", "currentTrack": {
                "type": "track", "title": "Flasche Luft", "duration": 209,
                "albumArtUri": "/getaa?u=x-sonos-spotify-current"},
                "nextTrack": {"type": None, "absoluteAlbumArtUri": uri}})
            self.assertEqual(self.data.next_image_uri, uri)
        await self.data.refresh({"playbackState": "PAUSED_PLAYBACK"})
        self.assertIsNone(self.data.next_image_uri)

    async def test_webhook_silence_and_resume(self):
        event = {"playbackState": "STOPPED"}
        await self.data.refresh(event)
        for seconds in range(1, 134):
            self.clock.return_value = 100 + seconds
            if self.data.poll_due(1, 60):
                await self.data.refresh()
        self.assertEqual(self.data.poll_count, 6)  # 60, 120, 130, 131, 132, 133
        self.assertFalse(self.data.webhook_active)
        await self.data.refresh(event)
        self.assertTrue(self.data.webhook_active)
        self.assertEqual(self.data.webhook_count, 2)
        self.assertFalse(self.data.poll_due(1, 60))

    async def test_failed_control_poll_resumes_fast_mode(self):
        await self.data.refresh({"playbackState": "STOPPED"})
        self.clock.return_value += 60
        self.response.json.side_effect = ClientError()
        await self.data.refresh()
        self.assertFalse(self.data.webhook_active)
        self.clock.return_value += 1
        self.assertTrue(self.data.poll_due(1, 60))
