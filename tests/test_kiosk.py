import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from deploy import kiosk


class KioskTests(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.multiple(kiosk, RC=base / "rc.xml",
                                        STATE=base / "state.json",
                                        KEYBOARD=base / "squeekboard.desktop"))

    def test_preview_apply_restore(self):
        source = "<labwc_config><!-- keep --><core/></labwc_config>"
        kiosk.RC.write_text(source)
        changes = kiosk.plan(True)
        self.assertEqual(kiosk.read(kiosk.RC), source)
        self.assertFalse(kiosk.STATE.exists())
        kiosk.update(changes)
        self.assertIn("<!-- keep -->", kiosk.read(kiosk.RC))
        self.assertIn(kiosk.RULE, kiosk.read(kiosk.RC))
        self.assertIn("Hidden=true", kiosk.read(kiosk.KEYBOARD))
        kiosk.update(changes, restore=True)
        self.assertEqual(kiosk.read(kiosk.RC), source)
        self.assertFalse(kiosk.KEYBOARD.exists())
        self.assertFalse(kiosk.STATE.exists())

    def test_conflict(self):
        kiosk.RC.write_text("<openbox_config/>")
        changes = kiosk.plan(False)
        kiosk.update(changes)
        kiosk.RC.write_text("manual edit")
        with self.assertRaises(ValueError):
            kiosk.update(changes, restore=True)
        self.assertTrue(kiosk.STATE.exists())

    def test_existing_keyboard(self):
        kiosk.RC.write_text("<labwc_config/>")
        kiosk.KEYBOARD.write_text("custom")
        with self.assertRaises(ValueError):
            kiosk.plan(True)
        self.assertNotIn("keyboard", kiosk.plan(False))

    def test_broken_xml(self):
        with self.assertRaises(kiosk.ET.ParseError):
            kiosk.insert_rule("<labwc_config>")

    def test_pi_launchers(self):
        from deploy import eco
        launcher = "/usr/bin/lwrespawn /usr/bin/pcmanfm-pi &\n"
        rest = "/usr/bin/kanshi &\n/usr/bin/lxsession-xdg-autostart\n"
        self.assertEqual(eco.lean(launcher + rest), "# sonos-eco " + launcher + rest)
