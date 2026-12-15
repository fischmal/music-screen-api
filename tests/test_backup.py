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

    def test_sender_stream(self):
        for name, data in self.payload.items():
            path = self.base / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        script = app.REMOTE.replace('os.chdir("/")', 'os.chdir(".")').replace(
            'open("/proc/device-tree/model")', 'open("/etc/os-release")')
        script = script.replace("def command(*args):", 'def command(*args):\n    return "a"*40')
        path = self.base / app.ARCHIVE
        with path.open("wb") as stream:
            subprocess.run([app.sys.executable, "-"], input=script.encode(),
                           stdout=stream, cwd=self.base, check=True)
        (self.base / "SHA256SUMS").write_text(app.digest(path) + "  " + app.ARCHIVE)
        app.inspect(self.base)
