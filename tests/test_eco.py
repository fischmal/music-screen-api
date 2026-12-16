"""Exercise the boot profiles without touching the actual system."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from deploy import eco


class EcoTests(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory()))
        unit = base / "system/sonos-cpu-limit.service"
        self.enterContext(patch.multiple(
            eco, POLICY=base, UNIT=unit, WANT=base / "wants" / unit.name,
            BT=base / "bluetooth.service.d/90-sonos-eco.conf",
            DESKTOP=base / "autostart", STATE=base / "private/state.json"))
        self.run = self.enterContext(patch.object(eco.subprocess, "run"))
        (base / "scaling_min_freq").write_text("600000")
        (base / "scaling_available_frequencies").write_text("600000 800000 1000000 1400000")
        self.original = "wf-panel-pi &\n/usr/bin/lwrespawn pcmanfm --desktop &\nother &\n"
        eco.DESKTOP.write_text(self.original)

    def test_cpu_only_and_undo(self):
        changes = eco.plan("eco-plus", False, False)
        self.assertFalse(eco.STATE.exists())
        self.run.assert_not_called()
        eco.apply(changes)
        self.assertEqual(eco.WANT.resolve(), eco.UNIT)
        self.assertIn("echo 800000", eco.UNIT.read_text())
        self.assertIn("Before=display-manager.service sonos-http-api.service", eco.UNIT.read_text())
        self.assertFalse(eco.BT.exists())
        self.assertEqual(eco.DESKTOP.read_text(), self.original)
        eco.restore()
        self.assertFalse(eco.UNIT.exists())
        self.assertFalse(eco.WANT.is_symlink())
        self.assertFalse(eco.STATE.exists())

    def test_optional_changes_restore_mode_and_content(self):
        eco.DESKTOP.chmod(0o755)
        changes = eco.plan("eco", True, False)
        changes[eco.DESKTOP] = eco.lean(self.original)
        eco.apply(changes)
        self.assertIn("echo 1000000", eco.UNIT.read_text())
        self.assertIn("ConditionPathExists=!", eco.BT.read_text())
        self.assertEqual(eco.DESKTOP.read_text().count("# sonos-eco"), 2)
        self.assertIn("\nother &", eco.DESKTOP.read_text())
        eco.restore()
        self.assertEqual(eco.DESKTOP.read_text(), self.original)
        self.assertEqual(eco.DESKTOP.stat().st_mode & 0o777, 0o755)
        self.assertFalse(eco.BT.exists())

    def test_no_overwrite(self):
        changes = eco.plan("eco", True, False)
        eco.apply(changes)
        with self.assertRaises(ValueError):
            eco.apply(changes)
        eco.BT.write_text("changed")
        with self.assertRaises(ValueError):
            eco.restore()
        self.assertTrue(eco.WANT.is_symlink())
        self.assertEqual(eco.BT.read_text(), "changed")

    def test_rollback_on_verification_error(self):
        self.run.side_effect = [OSError("verify failed"), None]
        with self.assertRaises(OSError):
            eco.apply(eco.plan("eco-plus", True, False))
        self.assertFalse(eco.UNIT.exists())
        self.assertFalse(eco.BT.exists())
        self.assertFalse(eco.STATE.exists())

    def test_foreign_unit_untouched(self):
        eco.UNIT.parent.mkdir()
        eco.UNIT.write_text("custom")
        with self.assertRaises(ValueError):
            eco.apply(eco.plan("eco", False, False))
        self.assertEqual(eco.UNIT.read_text(), "custom")

    def test_reject_unsupported_clock(self):
        (eco.POLICY / "scaling_available_frequencies").write_text("600000 1400000")
        with self.assertRaises(ValueError):
            eco.plan("eco", False, False)

    def test_avoid_other_commands(self):
        script = "if true; then wf-panel-pi & fi\nssh host &\n  squeekboard &\n"
        self.assertEqual(eco.lean(script), script)
        self.assertTrue(eco.lean("squeekboard &").startswith("# sonos-eco"))

    def test_led_roundtrip_preserves_profile(self):
        led = eco.POLICY / "brightness"
        led.write_text("255\n")
        with patch.object(eco, "PWR", led):
            eco.apply(eco.plan("eco-plus", True, False))
            original = eco.UNIT.read_bytes()
            state = eco.STATE.read_bytes()
            eco.power_led("off")
            eco.power_led("off")
            self.assertEqual(led.read_text(), "0\n")
            self.assertEqual(eco.UNIT.read_text().count(eco.LED_COMMAND), 1)
            self.assertIn("echo 800000", eco.UNIT.read_text())
            self.assertTrue(eco.BT.exists())
            eco.power_led("default")
            self.assertEqual(eco.UNIT.read_bytes(), original)
            self.assertEqual(eco.STATE.read_bytes(), state)
            eco.power_led("off")
            eco.restore()
            self.assertFalse(eco.UNIT.exists())

    def test_led_rejects_missing_device_and_foreign_change(self):
        eco.apply(eco.plan("eco", False, False))
        with patch.object(eco, "PWR", eco.POLICY / "missing"):
            with self.assertRaises(ValueError):
                eco.power_led("off")
        eco.UNIT.write_text("custom")
        with self.assertRaises(ValueError):
            eco.power_led("default")
        self.assertEqual(eco.UNIT.read_text(), "custom")

    def test_led_verification_rollback(self):
        eco.apply(eco.plan("eco", False, False))
        with patch.object(eco, "PWR", eco.POLICY / "scaling_min_freq"):
            self.run.side_effect = [OSError("verification failed"), None, None]
            with self.assertRaises(OSError):
                eco.power_led("off")
        self.assertEqual(eco.UNIT.read_text(), eco.unit(1000000))
        eco.restore()
