import json
from pathlib import Path
import tempfile
import unittest

from deploy import webhook


class ConfigTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "settings.json"
        self.original = {"ip": "127.0.0.1", "port": 5005, "extra": {"label": "Küche"}}
        self.path.write_text(json.dumps(self.original))

    def test_preview_repeat_and_disable(self):
        raw = self.path.read_bytes()
        webhook.configure(self.path, "plan")
        self.assertEqual(self.path.read_bytes(), raw)
        webhook.configure(self.path, "apply")
        self.assertEqual(json.loads(self.path.read_bytes()), dict(self.original, webhook=webhook.URL))
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        inode = self.path.stat().st_ino
        webhook.configure(self.path, "apply")
        self.assertEqual(self.path.stat().st_ino, inode)
        webhook.configure(self.path, "disable")
        self.assertEqual(json.loads(self.path.read_bytes()), self.original)

    def test_custom_values_preserved(self):
        for fields in ({"webhook": "custom"}, {"port": 8081}, {"webhookType": "custom"},
                       {"https": True}, {"webhookHeaderName": "custom"}):
            raw = json.dumps(dict(self.original, **fields))
            self.path.write_text(raw)
            with self.assertRaises(ValueError):
                webhook.configure(self.path, "apply")
            self.assertEqual(self.path.read_text(), raw)

    def test_duplicate_keys_and_symlink(self):
        self.path.write_text('{"ip":"x","ip":"127.0.0.1"}')
        link = self.path.with_name("link")
        link.symlink_to(self.path)
        for path in (link, self.path):
            with self.assertRaises(ValueError):
                webhook.configure(path, "apply")

    def test_preview_distinguishes_planned_and_configured(self):
        from contextlib import redirect_stdout
        from io import StringIO
        for enabled, label in ((False, "Vorgesehenes Ziel"), (True, "Konfiguriertes Ziel")):
            if enabled:
                webhook.configure(self.path, "apply")
            with redirect_stdout(StringIO()) as output:
                webhook.configure(self.path, "plan")
            lines = output.getvalue().splitlines()
            self.assertEqual(len(lines), 2)
            self.assertTrue(lines[1].startswith(label))
            self.assertNotIn(str(enabled), lines[0])
