"""Exercise the two backends and service lifecycle without a desktop."""
import asyncio
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

import hyperpixel_backlight as light

with patch.dict(sys.modules, {
    "sonos_settings": SimpleNamespace(
        room_name_for_highres="Test", show_details=True, show_artist_and_album=True,
        sonos_http_api_address="localhost", sonos_http_api_port=5005,
    ),
    "display_controller": SimpleNamespace(DisplayController=object, SonosDisplaySetupError=RuntimeError),
    "sonos_user_data": SimpleNamespace(SonosData=object),
    "webhook_handler": SimpleNamespace(SonosWebhook=object),
    "async_demaster": SimpleNamespace(),
}):
    import go_sonos_highres as app


class BacklightTests(unittest.TestCase):
    def setUp(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.driver = folder / "backlight"
        self.enterContext(patch.object(light, "BACKLIGHT_DIR", self.driver))
        self.gpio = Mock()
        self.enterContext(patch.dict(sys.modules, {
            "RPi": SimpleNamespace(GPIO=self.gpio), "RPi.GPIO": self.gpio
        }))

    def native(self):
        self.driver.mkdir()
        (self.driver / "max_brightness").write_text("1")
        (self.driver / "brightness").write_text("1")

    def test_native_standby_wake_and_cleanup(self):
        self.native()
        screen = light.Backlight()
        self.assertEqual(screen.brightness.read_text().strip(), "0")
        screen.set_power(True)
        self.assertEqual(screen.brightness.read_text().strip(), "1")
        screen.set_power(False)
        screen.cleanup()
        self.assertEqual(screen.brightness.read_text().strip(), "1")
        self.gpio.setup.assert_not_called()

    def test_no_repeated_writes(self):
        self.native()
        screen = light.Backlight()
        with patch.object(Path, "write_text") as write:
            screen.set_power(False)
            write.assert_not_called()

    def test_native_error_does_not_claim_gpio(self):
        self.native()
        with patch.object(Path, "write_text", side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                light.Backlight()
        self.gpio.setup.assert_not_called()

    def test_legacy_releases_only_its_pin(self):
        screen = light.Backlight()
        self.gpio.output.assert_called_once_with(19, False)
        screen.cleanup()
        self.gpio.output.assert_called_with(19, True)
        self.gpio.cleanup.assert_called_once_with(19)

    def test_no_gpio_module(self):
        with patch.dict(sys.modules, {"RPi": None, "RPi.GPIO": None}):
            with self.assertLogs(light.__name__, level="WARNING"):
                screen = light.Backlight()
            screen.set_power(True)
            screen.cleanup()


class RuntimeTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        loop = asyncio.get_running_loop()
        self.signals = self.enterContext(patch.object(loop, "add_signal_handler"))
        self.enterContext(patch.object(app, "setup_logging"))
        self.enterContext(patch.object(app, "log_git_hash"))
        self.controller = self.enterContext(patch.object(app, "DisplayController"))
        self.enterContext(patch.object(app, "SonosData"))
        self.webhook = Mock(listen=AsyncMock(), stop=AsyncMock())
        self.enterContext(patch.object(app, "SonosWebhook", return_value=self.webhook))

    async def test_unrelated_error_propagates_immediately(self):
        self.controller.side_effect = ValueError("Invalid setting")
        with self.assertRaisesRegex(ValueError, "Invalid setting"):
            await app.main()

    async def test_failed_listener_releases_display(self):
        self.webhook.listen.side_effect = OSError("Port in use")
        with self.assertRaisesRegex(OSError, "Port in use"):
            await app.main()
        self.webhook.stop.assert_awaited_once()
        self.controller.return_value.cleanup.assert_called_once_with(wake=False)

    async def test_stop_during_startup(self):
        ready = asyncio.Event()

        async def wait():
            ready.set()
            await asyncio.Event().wait()

        self.webhook.listen.side_effect = wait
        task = asyncio.create_task(app.main())
        await asyncio.wait_for(ready.wait(), 2)
        handlers = dict(call.args for call in self.signals.call_args_list)
        handlers[app.signal.SIGTERM]()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.webhook.stop.assert_awaited_once()
        self.controller.return_value.cleanup.assert_called_once_with(wake=True)

    async def test_late_desktop(self):
        screen = object()
        self.controller.side_effect = [app.SonosDisplaySetupError("starting"), screen]
        with patch.object(asyncio, "sleep", new_callable=AsyncMock) as sleep, self.assertLogs(app.__name__):
            self.assertIs(await app.open_display(), screen)
            sleep.assert_awaited_once_with(2)

    async def test_desktop_retry_limit(self):
        self.controller.side_effect = app.SonosDisplaySetupError("offline")
        with patch.object(asyncio, "sleep", new_callable=AsyncMock) as sleep, self.assertLogs(app.__name__):
            with self.assertRaises(app.SonosDisplaySetupError):
                await app.main()
            self.assertEqual(sleep.await_count, 15)
            self.assertEqual(self.controller.call_count, 16)

    async def test_stop_while_waiting_for_desktop(self):
        self.controller.side_effect = app.SonosDisplaySetupError("starting")
        with patch.object(asyncio, "sleep", side_effect=asyncio.CancelledError), self.assertLogs(app.__name__):
            with self.assertRaises(asyncio.CancelledError):
                await app.main()
        self.controller.assert_called_once()
        self.webhook.listen.assert_not_awaited()
