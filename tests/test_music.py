"""Sonos Spotify queue, cancellation and persistent cache."""
import asyncio
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

import music_covers as covers

A, B, C = ["http://192.168.1.2:1400/getaa?s=1&u=x-sonos-spotify%3aspotify%253atrack%253a" + s
           for s in "abc"]


def decode(raw):
    return raw if raw in (b"a", b"b", b"c") else None


class MusicTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.fetch = self.enterContext(patch.object(covers, "download", new_callable=AsyncMock))
        self.clock = self.enterContext(patch.object(covers, "time", wraps=covers.time)).monotonic
        self.clock.return_value = 10
        self.music = covers.MusicCovers(None, decode, directory=self.folder)
        self.addCleanup(self.music.reset)

    async def test_timeout_backoff_per_url(self):
        self.fetch.side_effect = TimeoutError()
        for url, now, deadline in [(A, 10, 20), (A, 20, 80), (B, 21, 31)]:
            self.clock.return_value = now
            self.music.sync(url, None)
            self.music.current()
            await self.music.task
            self.assertEqual(self.music.retry_at, deadline)
            self.music.current()
            self.assertIsNone(self.music.task)

    async def play(self):
        self.fetch.return_value = b"a"
        self.music.sync(A, B)
        self.assertIsNone(self.music.current())
        await self.music.task
        self.assertTrue(self.music.changed)
        self.assertEqual(self.music.current(), b"a")

    async def test_stable_then_prefetch(self):
        await self.play()
        self.clock.return_value = 24
        self.music.sync(A, B)
        self.assertIsNone(self.music.task)
        self.fetch.return_value = b"b"
        self.clock.return_value = 25
        self.music.tick()
        await self.music.task
        self.assertFalse(self.music.changed)
        self.music.sync(B, C)
        self.assertEqual(self.music.current(), b"b")
        self.assertEqual(self.fetch.await_count, 2)

    async def test_promote_in_flight(self):
        await self.play()
        self.fetch.return_value = b"b"
        self.clock.return_value = 25
        self.music.tick()
        task = self.music.task
        self.music.sync(B, C)
        self.assertIsNone(self.music.current())
        self.assertIs(task, self.music.task)
        await task
        self.assertEqual(self.music.current(), b"b")

    async def test_stale_download_cannot_win(self):
        async def late(session, url):
            if url == A:
                try:
                    await asyncio.Event().wait()
                except asyncio.CancelledError:
                    return b"a"
            return b"c"

        self.fetch.side_effect = late
        self.music.sync(A, B)
        self.music.current()
        old = self.music.task
        await asyncio.sleep(0)
        self.music.sync(C, None)
        self.music.current()
        await asyncio.gather(old, self.music.task)
        self.assertEqual(self.music.current(), b"c")
        self.assertFalse(self.music.path(A).exists())

    async def test_pause_resume_and_restart(self):
        await self.play()
        self.clock.return_value = 25
        self.music.tick()
        task = self.music.task
        self.music.reset()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.music.sync(A, None)
        self.assertEqual(self.music.current(), b"a")
        other = covers.MusicCovers(None, decode, directory=self.folder)
        other.sync(A, None)
        self.assertEqual(other.current(), b"a")
        self.fetch.assert_awaited_once()

    async def test_invalid_is_not_saved_or_retried_each_poll(self):
        self.fetch.return_value = b"broken"
        self.music.sync(A, B)
        self.music.current()
        await self.music.task
        self.music.sync(A, B)
        self.assertFalse(self.music.changed)
        self.assertFalse(self.music.path(A).exists())
        self.clock.return_value += 61
        self.music.tick()
        self.assertTrue(self.music.changed)

    async def test_queue_restrictions(self):
        await self.play()
        self.clock.return_value += 20
        for url in (None, A, B.replace(".2:", ".3:"), B.replace("getaa", "other"), "file:///test"):
            self.music.sync(A, url)
            self.assertIsNone(self.music.task)
        self.music.prefetch = False
        self.music.sync(A, B)
        self.assertIsNone(self.music.task)

    async def test_changed_queue(self):
        await self.play()
        self.clock.return_value += 20
        self.music.tick()
        task = self.music.task
        self.fetch.return_value = b"c"
        self.music.sync(A, C)
        replacement = self.music.task
        with self.assertRaises(asyncio.CancelledError):
            await task
        await replacement
        self.music.sync(C, None)
        self.assertEqual(self.music.current(), b"c")

    def test_limit_age_and_corrupt_file(self):
        for i, url in enumerate((A, B, C)):
            self.music.save(url, b"a")
            old = covers.time.time() - (covers.AGE + 1 if not i else 5 - i)
            os.utime(self.music.path(url), (old, old))
        with patch.object(covers, "LIMIT", 1):
            covers.prune(self.folder)
        self.assertEqual(list(self.folder.glob("*.cover")), [self.music.path(C)])
        self.music.path(C).write_bytes(b"broken")
        self.assertIsNone(self.music.read(C))
