"""Install or remove the optional WLAN reconnect service."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys

NAME = "sonos-wlan-check.service"
MARK = "sonos-wlan-check"
SOURCE = Path(__file__).with_name("wlan-check.sh")
SCRIPT = Path("/usr/local/sbin/sonos-wlan-check")
UNIT = Path("/etc/systemd/system") / NAME
TOOLS = ("nmcli", "iw", "ip", "ping", "awk")


def unit():
    return f"""# {MARK}
[Unit]
Description=Sonos WLAN reconnect
After=NetworkManager.service

[Service]
ExecStart={SCRIPT}
Restart=always
RestartSec=30
KillMode=mixed
NoNewPrivileges=yes

[Install]
WantedBy=multi-user.target
"""


def require(ok, message):
    if not ok:
        raise ValueError(message)


def own(path):
    """Missing files are fine, foreign files stay untouched."""
    require(not path.is_symlink(), f"Symbolischer Link unerwartet: {path}")
    if path.exists():
        require(path.is_file() and MARK in path.read_text(), f"Fremde Datei bleibt erhalten: {path}")


def replace(path, text, mode):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".neu")
    temporary.write_text(text)
    temporary.chmod(mode)
    temporary.replace(path)


def systemctl(*args):
    subprocess.run(["systemctl", *args], check=True)


def apply():
    missing = [tool for tool in TOOLS if not shutil.which(tool)]
    require(not missing, "Befehle fehlen: " + ", ".join(missing))
    for path in (SCRIPT, UNIT):
        own(path)
    replace(SCRIPT, SOURCE.read_text(), 0o755)
    replace(UNIT, unit(), 0o644)
    systemctl("daemon-reload")
    systemctl("enable", NAME)
    systemctl("restart", NAME)


def restore():
    for path in (SCRIPT, UNIT):
        own(path)
    if UNIT.exists():
        systemctl("disable", "--now", NAME)
    UNIT.unlink(missing_ok=True)
    SCRIPT.unlink(missing_ok=True)
    systemctl("daemon-reload")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--apply", action="store_true")
    action.add_argument("--restore", action="store_true")
    args = parser.parse_args()
    if args.apply or args.restore:
        require(os.geteuid() == 0, "Mit sudo /usr/bin/python3 -I starten")
    if args.apply:
        apply()
        print("WLAN-Überwachung eingerichtet und gestartet.")
    elif args.restore:
        restore()
        print("WLAN-Überwachung entfernt.")
    else:
        print("Skript installiert:", SCRIPT.exists(), "Dienst installiert:", UNIT.exists())
        print("Vorschau ohne Änderungen. Mit --apply einrichten, mit --restore entfernen.")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        sys.exit(f"WLAN: {error}")
