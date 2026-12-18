"""Simulate the SSH sender and exercise real compressed archives."""
import io
import json
from pathlib import Path
import subprocess
import tarfile
import tempfile
import unittest
from unittest.mock import patch

from deploy import backup as app


class BackupTests(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(app, "POOL", self.base))
        self.mount = self.enterContext(patch.object(app.os.path, "ismount", return_value=True))
        self.settings = b'room_name_for_highres = "Test"\nraise RuntimeError()\n'
        self.payload = dict.fromkeys(app.REQUIRED, b"example")
        for key in app.REQUIRED:
            if key.endswith(".json"):
                self.payload[key] = b"{}"
            elif key.endswith(".service"):
                self.payload[key] = b"[Service]\nExecStart=/bin/true"
        self.payload[app.SETTINGS] = self.settings
        self.payload["inventory.json"] = json.dumps({
            "format": 1, "packages": ["test"],
            app.APP.rstrip("/"): {"commit": "a"*40},
            app.NODE.rstrip("/"): {"commit": "b"*40},
        }).encode()

    def save(self):
        path = self.base / app.ARCHIVE
        with tarfile.open(path, "w:gz") as archive:
            for name, data in self.payload.items():
                member = tarfile.TarInfo(name)
                if data is None:
                    member.type = tarfile.SYMTYPE
                    member.linkname = "/etc/passwd"
                else:
                    member.size = len(data)
                archive.addfile(member, io.BytesIO(data))
        (self.base / "SHA256SUMS").write_text(app.digest(path) + "  " + app.ARCHIVE)
        return path

    def test_restore_without_execution_or_overwrite(self):
        self.save()
        target = self.base / "restore.py"
        app.inspect(self.base, target)
        self.assertEqual(target.read_bytes(), self.settings)
        with self.assertRaises(FileExistsError):
            app.inspect(self.base, target)

    def test_bad_checksum(self):
        self.save().write_bytes(b"corrupt")
        with self.assertRaisesRegex(ValueError, "SHA256"):
            app.inspect(self.base)

    def test_missing_unit(self):
        del self.payload["etc/systemd/system/sonos-http-api.service"]
        self.save()
        with self.assertRaisesRegex(ValueError, "Fehlende"):
            app.inspect(self.base)

    def test_no_symlink(self):
        self.payload[app.SETTINGS] = None
        self.save()
        with self.assertRaisesRegex(ValueError, "Unzulässige"):
            app.inspect(self.base)

    def test_mount_required(self):
        self.mount.return_value = False
        with self.assertRaisesRegex(ValueError, "MergerFS"):
            app.backup("pi", None)
        self.assertFalse((self.base / "Backups").exists())

    def test_interrupted_ssh(self):
        with patch.object(subprocess, "run", side_effect=subprocess.CalledProcessError(255, "ssh")):
            with self.assertRaises(subprocess.CalledProcessError):
                app.backup("pi", None)
        self.assertEqual(len(list(self.base.rglob(".partial-*"))), 1)
        self.assertFalse(list(self.base.rglob("trixie-*")))

    def test_publish(self):
        raw = self.save().read_bytes()
        original = subprocess.run

        def call(cmd, **kwargs):
            if cmd[0] != "ssh":
                return original(cmd, **kwargs)
            self.assertIn("HostKeyAlias=alias", cmd)
            self.assertIn("StrictHostKeyChecking=yes", cmd)
            compile(kwargs["input"], "<remote>", "exec")
            kwargs["stdout"].write(raw)

        with patch.object(subprocess, "run", side_effect=call):
            app.backup("pi", "alias")
        finished, = self.base.rglob("trixie-*")
        app.inspect(finished)
        self.assertFalse(list(self.base.rglob(".partial-*")))

    def send(self, protected=False):
        self.payload.update(dict.fromkeys(app.V2, b"# module"))
        for name, data in self.payload.items():
            path = self.base / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        script = app.REMOTE.replace('os.chdir("/")', 'os.chdir(".")').replace(
            'open("/proc/device-tree/model")', 'open("/etc/os-release")')
        script = script.replace("def command(*args):", 'def command(*args):\n    return "a"*40')
        if protected:
            script = script.replace("not os.access(eco, os.R_OK)", "True")
            script = script.replace('result = subprocess.run(["sudo"', """
    assert password == b'trial-secret' + bytes([10])
    def fake_sudo(args, **kw):
        assert args == ['sudo', '-S', '-p', '', '--', '/usr/bin/cat', '/' + eco]
        assert kw['input'] == password
        return subprocess.CompletedProcess(args, 0, open(eco, 'rb').read())
    result = fake_sudo(["sudo" """.rstrip())
        path = self.base / app.ARCHIVE
        with path.open("wb") as stream:
            if protected:
                subprocess.run([app.sys.executable, "-c", script, "--ask-sudo"],
                               input=b"trial-secret\n", stdout=stream, cwd=self.base, check=True)
            else:
                subprocess.run([app.sys.executable, "-"], input=script.encode(),
                           stdout=stream, cwd=self.base, check=True)
        (self.base / "SHA256SUMS").write_text(app.digest(path) + "  " + app.ARCHIVE)
        app.inspect(self.base)

    def test_sender_stream(self):
        self.send()

    def profiles(self):
        from deploy import audio, eco, kiosk

        managed = {app.CPU: eco.unit(800000, led_off=True), app.BT: "[Unit]\nConditionPathExists=!/test",
                   app.DESKTOP: eco.lean("/usr/bin/lwrespawn /usr/bin/pcmanfm-pi &\n")}
        self.payload[app.ECO] = json.dumps({"version": 1, "files": {
            "/" + name: dict(before="original" if name == app.DESKTOP else None,
                            after=text, mode=420) for name, text in managed.items()}}).encode()
        self.payload.update({name: text.encode() for name, text in managed.items()})
        link = self.base / app.LINK
        link.parent.mkdir(parents=True)
        link.symlink_to("/" + app.CPU)
        rc = kiosk.insert_rule("<labwc_config/>")
        self.payload[app.KIOSK] = json.dumps({"rc": [None, rc],
                                             "keyboard": [None, kiosk.HIDDEN]}).encode()
        self.payload[app.RC] = rc.encode()
        self.payload[app.KEYBOARD] = kiosk.HIDDEN.encode()
        self.payload.update(dict.fromkeys(app.AUDIO, audio.RULE.encode()))

    def test_release_archive(self):
        from deploy import webhook
        self.profiles()
        self.payload[app.APP + "deploy/webhook.py"] = b"# module"
        self.payload[app.NODE + "settings.json"] = json.dumps(
            dict(ip="127.0.0.1", webhook=webhook.URL)).encode()
        self.send()
        app.inspect(self.base, require_release=True)

    def test_release_mismatch(self):
        from deploy import eco, webhook
        settings = dict(ip="127.0.0.1", webhook=webhook.URL)
        cpu = {app.CPU: eco.unit(800000, led_off=True).encode()}
        for change in (dict(ip="0.0.0.0"), dict(webhook=None), dict(port=5006),
                       dict(https=True), dict(webhookType="other")):
            with self.assertRaisesRegex(ValueError, "Webhook"):
                app.check_release({**settings, **change}, cpu)
        with self.assertRaisesRegex(ValueError, "PWR-LED"):
            app.check_release(settings, {app.CPU: eco.unit(800000).encode()})
        with self.assertRaisesRegex(ValueError, "800 MHz"):
            app.check_release(settings, {app.CPU: eco.unit(1000000, led_off=True).encode()})

    def test_all_profiles(self):
        self.profiles()
        self.send()
        app.inspect(self.base, require_full=True)
        with tarfile.open(self.base / app.ARCHIVE) as archive:
            self.assertTrue(set(app.PROFILES) <= set(archive.getnames()))
            info = json.load(archive.extractfile("inventory.json"))
            self.assertEqual(info["format"], 2)
            self.assertEqual(info["profiles"]["cpu_limit_khz"], 800000)
            self.assertEqual(info["profiles"]["audio_rules"], 6)
            self.assertTrue(info["profiles"]["lean_desktop"])

    def test_missing_eco_state(self):
        self.profiles()
        del self.payload[app.ECO]
        with self.assertRaisesRegex(ValueError, "Eco-Profil"):
            self.send()

    def test_partial_audio(self):
        self.profiles()
        del self.payload[app.AUDIO[2]]
        with self.assertRaisesRegex(ValueError, "Audioprofil"):
            self.send()

    def test_wrong_cpu_link(self):
        self.profiles()
        link = self.base / app.LINK
        link.unlink()
        link.symlink_to("/other")
        with self.assertRaisesRegex(ValueError, "Autostart-Link"):
            self.send()

    def test_kiosk_changed(self):
        self.profiles()
        self.payload[app.RC] = b"<labwc_config/>"
        with self.assertRaisesRegex(ValueError, "Kiosk-R"):
            self.send()

    def test_eco_changed(self):
        self.profiles()
        self.payload[app.BT] = b"changed"
        with self.assertRaisesRegex(ValueError, "Eco-R"):
            self.send()

    def test_missing_new_module(self):
        self.payload["inventory.json"] = json.dumps(dict(
            json.loads(self.payload["inventory.json"]), format=2)).encode()
        self.save()
        with self.assertRaisesRegex(ValueError, "music_covers"):
            app.inspect(self.base)

    def test_protected_eco(self):
        self.profiles()
        self.send(protected=True)
        with tarfile.open(self.base / app.ARCHIVE) as archive:
            self.assertEqual(archive.extractfile(app.ECO).read(), self.payload[app.ECO])
            self.assertNotIn(b"trial-secret", archive.extractfile("inventory.json").read())

    def test_strict_check_rejects_missing_audio_group(self):
        self.profiles()
        for path in app.AUDIO:
            del self.payload[path]
        self.send()
        with self.assertRaisesRegex(ValueError, "Vollständiges"):
            app.inspect(self.base, require_full=True)
