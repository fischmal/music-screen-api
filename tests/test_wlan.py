"""Run the reconnect loop against fake network tools."""
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch

from deploy import wlan

FAKES = {
    "ip": '[ -e "$F/route" ] && echo "default via 192.0.2.1 proto dhcp"; true',
    "ping": '[ -e "$F/answer" ]',
    "iw": 'echo "Power save: on"',
    "vcgencmd": 'echo throttled=0x0',
    "nmcli": 'echo "$*" >> "$F/calls"; case "$*" in *CON-UUID*) echo test-uuid;; '
             '*"connection up"*) [ -e "$F/broken" ] || touch "$F/route" "$F/answer";; esac',
}


class LoopTests(unittest.TestCase):
    def setUp(self):
        self.dir = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for name, body in FAKES.items():
            tool = self.dir / name
            tool.write_text("#!/bin/sh\n" + body + "\n")
            tool.chmod(0o755)
        self.log = self.dir / "log"

    def start(self, *flags):
        for flag in flags:
            (self.dir / flag).touch()
        env = dict(os.environ, F=str(self.dir), PATH=f"{self.dir}:{os.environ['PATH']}",
                   SONOS_WLAN_INTERVAL="0.1", SONOS_WLAN_FIRST="3",
                   SONOS_WLAN_REPEAT="4", SONOS_WLAN_PAUSE="0")
        with self.log.open("w") as out:
            process = subprocess.Popen(["sh", str(wlan.SOURCE)], env=env, stdout=out, stderr=out)
        self.process = process
        self.addCleanup(process.wait, 10)
        self.addCleanup(process.terminate)

    def wait(self, text, path=None, count=1):
        path = path or self.log
        end = time.monotonic() + 20
        while time.monotonic() < end:
            if path.exists() and path.read_text().count(text) >= count:
                return
            time.sleep(0.05)
        self.fail(f"{text!r} fehlt in {path.read_text() if path.exists() else '-'}")

    def calls(self):
        path = self.dir / "calls"
        return path.read_text() if path.exists() else ""

    def test_healthy_network_stays_untouched_and_quiet(self):
        self.start("route", "answer")
        time.sleep(1)
        self.assertNotIn("radio", self.calls())
        self.assertEqual(self.log.read_text().splitlines(), ["Überwachung gestartet"])

    def test_silent_gateway_reconnects_known_profile(self):
        self.start("route", "answer")
        self.wait("CON-UUID", self.dir / "calls")
        (self.dir / "answer").unlink()
        self.wait("Netz wieder erreichbar")
        calls = self.calls()
        self.assertLess(calls.index("radio wifi off"), calls.index("radio wifi on"))
        self.assertIn("connection up uuid test-uuid", calls)

    def test_missing_route_reconnects(self):
        self.start("route", "answer")
        self.wait("CON-UUID", self.dir / "calls")
        (self.dir / "route").unlink()
        self.wait("Netz wieder erreichbar")

    def test_gateway_without_ping_reply_never_triggers(self):
        self.start("route")
        time.sleep(1.5)
        self.assertNotIn("radio", self.calls())

    def test_short_outage_is_left_alone(self):
        self.start("route", "answer")
        self.wait("CON-UUID", self.dir / "calls")
        (self.dir / "answer").unlink()
        self.wait("Netz nicht erreichbar")
        (self.dir / "answer").touch()
        self.wait("Netz wieder erreichbar")
        self.assertNotIn("radio", self.calls())

    def test_stop_during_reconnect_leaves_wlan_on(self):
        self.start("route", "answer", "broken")
        self.wait("CON-UUID", self.dir / "calls")
        (self.dir / "route").unlink()
        self.wait("radio wifi off", self.dir / "calls")
        self.process.terminate()
        self.process.wait(10)
        self.assertEqual(self.calls().count("radio wifi off"), self.calls().count("radio wifi on"))

    def test_failed_attempt_is_repeated(self):
        self.start("route", "answer", "broken")
        self.wait("CON-UUID", self.dir / "calls")
        (self.dir / "route").unlink()
        self.wait("radio wifi on", self.dir / "calls", 2)


class InstallTests(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.multiple(wlan, SCRIPT=base / "sbin/check", UNIT=base / "system" / wlan.NAME))
        self.run = self.enterContext(patch.object(wlan.subprocess, "run"))
        self.enterContext(patch.object(wlan.shutil, "which", return_value="/usr/bin/x"))

    def test_apply_repeat_and_restore(self):
        wlan.apply()
        wlan.apply()
        self.assertEqual(wlan.SCRIPT.stat().st_mode & 0o777, 0o755)
        self.assertIn(f"ExecStart={wlan.SCRIPT}\n", wlan.UNIT.read_text())
        wlan.restore()
        self.assertFalse(wlan.SCRIPT.exists() or wlan.UNIT.exists())
        wlan.restore()

    def test_foreign_file_stays(self):
        wlan.UNIT.parent.mkdir()
        wlan.UNIT.write_text("other")
        for action in (wlan.apply, wlan.restore):
            with self.assertRaises(ValueError):
                action()
        self.assertEqual(wlan.UNIT.read_text(), "other")
        self.assertFalse(wlan.SCRIPT.exists())

    def test_missing_tool_changes_nothing(self):
        with patch.object(wlan.shutil, "which", return_value=None), self.assertRaises(ValueError):
            wlan.apply()
        self.assertFalse(wlan.SCRIPT.exists())


if __name__ == "__main__":
    unittest.main()
