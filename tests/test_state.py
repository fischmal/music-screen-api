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
                self.assertFalse(self.data.poll_due())
                self.clock.return_value += delay
                self.assertTrue(self.data.poll_due())
            await self.data.refresh()
        self.assertEqual(self.data.failures, 0)
        self.assertEqual(self.data.status, "STOPPED")
        self.assertEqual(self.http.get.call_args.kwargs["timeout"].total, 4)
        self.assertFalse(self.data.poll_due())

    async def test_radio_nulls(self):
        self.response.json.return_value = {"playbackState": "PLAYING", "currentTrack": {
            "type": "radio", "stationName": "egoFM", "title": None, "album": None,
            "albumArtUri": None, "artist": None}}
        await self.data.refresh()
        self.assertEqual(self.data.station, "egoFM")
        self.assertEqual(self.data.trackname, "")

    async def test_radio_start_then_song(self):
        track = dict(type="radio", stationName="egoFM", title=" ZPSTR_BUFFERING ",
                     artist="ZPSTREAM", album="ZPSTREAM_CONNECTING")
        event = dict(playbackState="PLAYING", currentTrack=track)
        await self.data.refresh(event)
        self.assertEqual(self.data.trackname or self.data.station, "egoFM")
        self.assertEqual((self.data.artist, self.data.album), ("", ""))
        self.assertEqual(track["title"], " ZPSTR_BUFFERING ")
        self.data.is_track_new()
        track.update(title="On Air", artist="Band", album="Live")
        self.response.json.return_value = event
        await self.data.refresh()
        self.assertTrue(self.data.is_track_new())
        self.assertEqual((self.data.trackname, self.data.artist), ("On Air", "Band"))

    async def test_radio_status_filter_is_narrow(self):
        for kind, station, title in [("track", "", "ZPSTREAM"), ("radio", "", "ZPSTREAM"),
                                     ("radio", "Fritz", "ZPSTREAM Live")]:
            await self.data.refresh(dict(playbackState="PLAYING", currentTrack=dict(
                type=kind, stationName=station, title=title, artist="Band")))
            self.assertEqual(self.data.trackname, title)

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
        self.assertTrue(self.data.poll_due())
        self.assertTrue(self.data.webhook_active)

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

    async def simulate(self, seconds):
        for _ in range(seconds):
            self.clock.return_value += 1
            if self.data.poll_due():
                await self.data.refresh()

    async def test_webhook_silence_and_resume(self):
        for status in ("STOPPED", "PAUSED_PLAYBACK"):
            event = {"playbackState": status}
            self.response.json.return_value = event
            await self.data.refresh(event)
            before = self.data.poll_count
            await self.simulate(600)
            self.assertEqual(self.data.poll_count - before, 20)
            self.assertTrue(self.data.webhook_active)
            self.assertEqual(self.data.webhook_miss_count, 0)
        self.assertEqual(self.data.webhook_count, 2)

    async def test_long_playback_ignores_progress_and_queue(self):
        event = {"playbackState": "PLAYING", "currentTrack": {"type": "track", "title": "A"}}
        await self.data.refresh(event)
        self.response.json.return_value = dict(event, elapsedTime=65, volume=10,
                                               nextTrack={"title": "B"})
        await self.simulate(300)
        self.assertEqual(self.data.poll_count, 30)
        self.assertTrue(self.data.webhook_active)

    async def test_missed_start_then_webhook_recovers(self):
        await self.data.refresh({"playbackState": "PAUSED_PLAYBACK"})
        event = {"playbackState": "PLAYING", "currentTrack": {"type": "radio", "stationName": "Fritz"}}
        self.response.json.return_value = event
        await self.simulate(29)
        self.assertEqual(self.data.poll_count, 0)
        with self.assertLogs(api.__name__, level="WARNING"):
            await self.simulate(1)
        self.assertEqual(self.data.status, "PLAYING")
        self.assertFalse(self.data.webhook_active)
        self.assertEqual(self.data.webhook_miss_count, 1)
        await self.simulate(3)
        self.assertEqual(self.data.poll_count, 4)
        await self.data.refresh(event)
        self.assertTrue(self.data.webhook_active)
        self.assertEqual(self.data.poll_interval, 10)

    async def test_missed_track_and_pause(self):
        event = {"playbackState": "PLAYING", "currentTrack": {"type": "track", "title": "A"}}
        for change in ({"playbackState": "PLAYING", "currentTrack": {"type": "track", "title": "B"}},
                       {"playbackState": "PAUSED_PLAYBACK"}):
            await self.data.refresh(event)
            self.response.json.return_value = change
            with self.assertLogs(api.__name__, level="WARNING"):
                await self.simulate(10)
            self.assertEqual(self.data.poll_interval, 1)
            self.assertEqual(self.data.status, change["playbackState"])
        self.assertEqual(self.data.webhook_miss_count, 2)

    async def test_without_webhook_and_after_room_switch(self):
        await self.simulate(5)
        self.assertEqual(self.data.poll_count, 5)
        await self.data.refresh({"playbackState": "STOPPED"})
        self.data.set_room("Bad")
        self.assertTrue(self.data.poll_due())
        self.assertEqual(self.data.poll_interval, 1)

    async def test_failed_control_poll_resumes_fast_mode(self):
        await self.data.refresh({"playbackState": "STOPPED"})
        self.clock.return_value += 60
        self.response.json.side_effect = ClientError()
        await self.data.refresh()
        self.assertFalse(self.data.webhook_active)
        self.clock.return_value += 1
        self.assertTrue(self.data.poll_due())
