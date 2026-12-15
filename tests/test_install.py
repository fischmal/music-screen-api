"""Installer checks with isolated paths and no privileged commands."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from deploy import install as app


class InstallerTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        root = self.home / "music-screen-api"
        root.mkdir()
        (root / "sonos_settings.py.example").write_bytes(
            Path("sonos_settings.py.example").read_bytes())
        self.enterContext(patch.multiple(
            app, ROOT=root, HOME=self.home, CONFIG=root / "sonos_settings.py",
            NODE=self.home / "api", SYSTEM=self.home / "system.service"))
        self.run = self.enterContext(patch.object(app, "run"))

    def test_overlay_once(self):
        original = "[pi4]\n#dtoverlay=vc4-kms-dpi-hyperpixel4sq\n[all]\ndtoverlay=vc4-kms-v3d\n"
        extra = app.boot_changes(original)
        self.assertIn("[all]", extra)
        self.assertNotIn("vc4-kms-v3d", extra)
        self.assertEqual(app.boot_changes(original + extra), "")
        with self.assertRaises(RuntimeError):
            app.boot_changes("dtoverlay=vc4-kms-dpi-hyperpixel4")

    def test_room_and_preservation(self):
        room = "Küche 'Nord'\nTest"
        name, source = app.configuration(room, None)
        self.assertEqual(room, name)
        app.write_new(app.CONFIG, source)
        app.write_new(app.CONFIG, "replacement")
        self.assertEqual(app.configuration("Other", None), (name, source))
        with self.assertRaises(RuntimeError):
            app.configuration(None, app.CONFIG)

    def test_restore_does_not_execute(self):
        saved = self.home / "restore.py"
        saved.write_text(app.configuration("Küche", None)[1] + "raise Exception()\n")
        self.assertEqual(app.configuration(None, saved), ("Küche", saved.read_text()))
        self.assertFalse(app.CONFIG.exists())
        self.run.assert_not_called()

    def test_remote_bind_rejected(self):
        app.NODE.mkdir()
        (app.NODE / "settings.json").write_text('{"ip":"0.0.0.0"}')
        with self.assertRaises(RuntimeError):
            app.install_api("admin")
        self.run.assert_not_called()

    def test_existing_install_preserved(self):
        app.SYSTEM.write_text("custom")
        (app.NODE / "node_modules").mkdir(parents=True)
        (app.NODE / "node_modules/.package-lock.json").touch()
        settings = app.NODE / "settings.json"
        settings.write_text('{"ip":"127.0.0.1","custom":true}')
        app.install_api("admin")
        self.assertIn("custom", settings.read_text())
        self.assertEqual(app.SYSTEM.read_text(), "custom")
        for call in self.run.call_args_list:
            self.assertEqual(call.args[:2], ("sudo", "systemctl"))
            self.assertNotIn("restart", call.args)

    def test_fresh_install_and_repeat(self):
        def simulate(*args, **kwargs):
            if args[:2] == ("git", "clone"):
                args[-1].mkdir()
            if args[0] == "npm":
                modules = kwargs["cwd"] / "node_modules"
                modules.mkdir()
                (modules / ".package-lock.json").touch()
            if args[:2] == ("sudo", "tee"):
                app.SYSTEM.write_text(kwargs["input"])

        self.run.side_effect = simulate
        app.install_api("admin")
        app.install_api("admin")
        commands = [c.args for c in self.run.call_args_list]
        self.assertEqual(sum(cmd[0] == "npm" for cmd in commands), 1)
        self.assertIn(("git", "checkout", "--detach", app.REV), commands)
        self.assertIn("User=admin", app.SYSTEM.read_text())
        self.assertIn("127.0.0.1", (app.NODE / "settings.json").read_text())

    def test_api_check(self):
        with patch.object(app, "build_opener") as client:
            response = client.return_value.open.return_value.__enter__.return_value
            response.read.return_value = b'{"playbackState":"STOPPED"}'
            app.check_room("Küche")
            client.return_value.open.assert_called_once_with(
                "http://127.0.0.1:5005/K%C3%BCche/state", timeout=2)

    def test_check_default_is_read_only(self):
        model = self.home / "model"
        model.write_text("Raspberry Pi 3 Model A Plus Rev 1.0")
        boot = self.home / "config.txt"
        boot.write_text("[all]\n")
        self.enterContext(patch.multiple(app, MODEL=model, BOOT=boot,
                                        USER=self.home / "user.service",
                                        __file__=str(app.ROOT / "deploy/install.py")))
        self.enterContext(patch.object(app.os, "getuid", return_value=1000))
        self.enterContext(patch.object(app.pwd, "getpwuid")).return_value.pw_name = "admin"
        self.enterContext(patch.object(app.platform, "freedesktop_os_release",
                                      return_value={"VERSION_CODENAME": "trixie", "PRETTY_NAME": "Trixie"}))
        self.enterContext(patch.object(app.sys, "argv", ["install.py"]))
        self.enterContext(patch.object(app, "HOME", Path("/home/admin")))
        with patch("builtins.print"):
            app.main()
        self.run.assert_not_called()
        self.assertFalse(app.CONFIG.exists())
        self.assertEqual(boot.read_text(), "[all]\n")
