import sys
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import aiohttp
from aiohttp import web

with patch.dict(sys.modules, {"sonos_settings": SimpleNamespace(artist_and_album_newlook=True)}):
    from sonos_user_data import SonosData
    from webhook_handler import SonosWebhook


class LocalControlTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.http = MagicMock()
        response = self.http.get.return_value.__aenter__.return_value
        response.raise_for_status = MagicMock()
        response.json = AsyncMock(return_value={"playbackState": "STOPPED"})
        self.data = SonosData("localhost", 5005, "Küche", self.http)
        self.handler = SonosWebhook(None, self.data, AsyncMock())
        self.addAsyncCleanup(self.handler.stop)
        sites = []
        site = web.TCPSite

        def ephemeral(runner, host, port):
            self.assertEqual((host, port), ("127.0.0.1", 8080))
            sites.append(site(runner, host, 0))
            return sites[-1]

        with patch.object(web, "TCPSite", ephemeral):
            await self.handler.listen()
        host, port = self.handler.runner.addresses[0]
        self.assertEqual(host, "127.0.0.1")
        self.base = f"http://{host}:{port}"
        self.client = aiohttp.ClientSession()
        self.addAsyncCleanup(self.client.close)

    async def test_invalid_room_keeps_previous_selection(self):
        for form in ({}, {"room": " "}, {"room": ".."}, {"room": "A/B"},
                     {"room": "https://example.invalid"}, {"room": "A\nB"},
                     [("room", "A"), ("room", "B")]):
            async with self.client.post(self.base + "/set-room", data=form) as res:
                self.assertEqual(res.status, 400)
            self.assertEqual(self.data.room, "Küche")
        self.http.get.assert_not_called()

    async def test_local_status_and_poll(self):
        async with self.client.get(self.base + "/status") as res:
            self.assertEqual((await res.json())["room"], "Küche")
        await self.data.refresh()
        self.assertEqual(self.http.get.call_args.args[0], "http://localhost:5005/K%C3%BCche/state")
        self.assertFalse(self.http.get.call_args.kwargs["allow_redirects"])
        self.assertEqual(self.data.status, "STOPPED")

    async def test_room_change_resumes_polling(self):
        self.data.webhook_active = True
        self.data._speaker_uri = "old"
        async with self.client.post(self.base + "/set-room", data={"room": "Bad #2 & 3"}) as res:
            self.assertEqual(res.status, 200)
        self.assertFalse(self.data.webhook_active)
        self.assertIsNone(self.data._speaker_uri)
        await self.data.refresh()
        self.assertEqual(self.http.get.call_args.args[0],
                         "http://localhost:5005/Bad%20%232%20%26%203/state")

    async def test_local_callback(self):
        state = {"type": "transport-state", "data": {
            "roomName": "Küche", "state": {"playbackState": "STOPPED"}}}
        async with self.client.post(self.base + "/", json=state) as res:
            self.assertEqual(res.status, 200)
        self.handler.callback.assert_awaited_once()
        self.assertTrue(self.data.webhook_active)

    async def test_unrelated_notifications_do_not_slow_polling(self):
        for event in ({"type": "volume-change"}, {"type": "topology-change"},
                      {"type": "transport-state", "data": {"roomName": "Bad"}}):
            async with self.client.post(self.base + "/", json=event) as resp:
                self.assertEqual(resp.status, 200)
        self.assertFalse(self.data.webhook_active)
        self.handler.callback.assert_not_awaited()
        self.assertEqual(self.data.webhook_count, 0)

    async def test_invalid_notification_preserves_state(self):
        for state in (None, {}, {"playbackState": "PLAYING"}):
            event = {"type": "transport-state", "data": {"roomName": "Küche", "state": state}}
            async with self.client.post(self.base + "/", json=event) as resp:
                self.assertEqual(resp.status, 400)
        self.handler.callback.assert_not_awaited()
        self.assertFalse(self.data.webhook_active)
        self.http.get.assert_not_called()

    async def test_transport_to_standby(self):
        for status in ("PLAYING", "PAUSED_PLAYBACK", "STOPPED"):
            state = {"playbackState": status, "currentTrack": {"type": "radio", "stationName": "Fritz"}}
            event = {"type": "transport-state", "data": {"roomName": "Küche", "state": state}}
            async with self.client.post(self.base + "/", json=event) as resp:
                self.assertEqual(resp.status, 200)
            self.assertEqual(self.data.status, status)
        async with self.client.get(self.base + "/status") as resp:
            info = await resp.json()
        self.assertEqual((info["poll_count"], info["webhook_count"]), (0, 3))
        self.assertEqual(self.handler.callback.await_count, 3)
        self.assertEqual(info["poll_interval_s"], 30)
        self.assertEqual(info["webhook_miss_count"], 0)
        self.assertNotIn("_event_track", info)
