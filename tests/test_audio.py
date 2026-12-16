import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from deploy import audio


class AudioTests(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.runtime, self.config = base / "run", base / "config"
        self.ctl = self.enterContext(patch.object(audio, "ctl"))
        self.ctl.side_effect = lambda *a: "loaded" if "LoadState" in a else "inactive"
        self.enterContext(patch("builtins.print"))

    def change(self, mode):
        audio.profile(mode, self.runtime, self.config)

    def test_preview(self):
        self.change("plan")
        self.assertFalse(self.config.exists() or self.runtime.exists())
        self.assertEqual({c.args[0] for c in self.ctl.call_args_list}, {"show"})

    def test_trial_promotion_restore(self):
        self.change("test")
        self.assertFalse(self.config.exists())
        self.ctl.assert_any_call("stop", *audio.UNITS)
        self.assertEqual(len(audio.UNITS), 6)
        self.assertIn("pipewire-pulse.socket", audio.UNITS)
        self.assertIn("pipewire.socket", audio.UNITS)
        for path in audio.files(self.runtime):
            self.assertEqual(path.read_text(), audio.RULE)
        self.change("apply")
        self.change("apply")
        self.assertTrue(all(p.exists() for p in audio.files(self.config)))
        with self.assertRaises(ValueError):
            self.change("test")
        self.change("restore")
        self.assertFalse(any(self.config.parent.rglob("*.conf")))

    def test_manual_edit_blocks_restore(self):
        self.change("apply")
        paths = audio.files(self.config)
        paths[-1].write_text("custom")
        with self.assertRaises(ValueError):
            self.change("restore")
        self.assertTrue(paths[0].exists())

    def test_stop_failure_removes_new_rules(self):
        def fail(*args):
            if args[0] == "stop":
                raise OSError()
            return "loaded"
        self.ctl.side_effect = fail
        with self.assertRaises(OSError):
            self.change("test")
        self.assertFalse(any(self.runtime.rglob("*.conf")))

    def test_missing_unit(self):
        self.ctl.side_effect = None
        self.ctl.return_value = "not-found"
        with self.assertRaises(ValueError):
            self.change("apply")
        self.assertFalse(self.config.exists())
