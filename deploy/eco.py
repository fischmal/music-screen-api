"""Reversible boot profiles for a dedicated Pi 3 A+ Sonos display."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import platform
import re
import stat
import subprocess
import sys
import tempfile

POLICY = Path("/sys/devices/system/cpu/cpufreq/policy0")
SYSTEM = Path("/etc/systemd/system")
UNIT = SYSTEM / "sonos-cpu-limit.service"
WANT = SYSTEM / "multi-user.target.wants" / UNIT.name
BT = SYSTEM / "bluetooth.service.d/90-sonos-eco.conf"
DESKTOP = Path("/etc/xdg/labwc/autostart")
STATE = Path("/var/lib/sonos-display-eco/state.json")
PROFILES = {"eco": 1000000, "eco-plus": 800000}
# Only independent background commands. Leave compound shell expressions alone.
OPTIONAL = re.compile(
    r"^(?:/usr/bin/)?(?:lwrespawn\s+)?(?:/usr/bin/)?"
    r"(?:wf-panel-pi|squeekboard|pcmanfm-pi|pcmanfm\s+--desktop(?:\s+--profile\s+\w+)?)\s*&\s*$"
)


def require(ok, message):
    if not ok:
        raise ValueError(message)


PWR = Path("/sys/class/leds/PWR/brightness")
LED_COMMAND = f"ExecStart=-/bin/sh -ec 'echo 0 > {PWR}'"


def unit(limit, led_off=False):
    require(limit in PROFILES.values(), "Unbekanntes Taktlimit")
    led_step = LED_COMMAND + "\n" if led_off else ""
    return f"""[Unit]
Description=Sonos CPU limit {limit // 1000} MHz
Before=display-manager.service sonos-http-api.service

[Service]
Type=oneshot
ExecStart=/bin/sh -ec 'echo {limit} > {POLICY}/scaling_max_freq'
ExecStart=/usr/bin/grep -x {limit} {POLICY}/scaling_max_freq
{led_step}RemainAfterExit=yes
NoNewPrivileges=yes
TimeoutStartSec=5

[Install]
WantedBy=multi-user.target
"""


def lean(original):
    lines = original.splitlines(keepends=True)
    return "".join("# sonos-eco " + line if OPTIONAL.fullmatch(line.rstrip()) else line
                   for line in lines)


def read(path):
    require(not path.is_symlink(), f"Symbolischer Link unerwartet: {path}")
    if not path.exists():
        return None
    require(path.is_file(), f"Keine Datei: {path}")
    return path.read_bytes().decode()


def replace(path, text, mode=0o644):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        tmp = Path(out.name)
        try:
            out.write(text.encode())
            os.fchmod(out.fileno(), mode)
            out.flush()
            os.fsync(out.fileno())
            out.close()
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)


def plan(profile, bluetooth, desktop):
    limit = PROFILES[profile]
    available = (POLICY / "scaling_available_frequencies").read_text().split()
    require(str(limit) in available and limit >= int((POLICY / "scaling_min_freq").read_text()),
            "CPU-Limit außerhalb des verfügbaren Bereichs")
    changes = {UNIT: unit(limit)}
    if bluetooth:
        changes[BT] = f"[Unit]\nConditionPathExists=!{BT}\n"
    if desktop:
        original = read(DESKTOP)
        require(original and lean(original) != original,
                "Keine passenden labwc-Startzeilen. Ohne --lean-desktop wiederholen.")
        require(DESKTOP.stat().st_uid == 0 and DESKTOP.stat().st_gid == 0, "Unerwarteter Eigentümer des Autostarts")
        changes[DESKTOP] = lean(original)
    return changes


def check_link(allow_missing):
    if WANT.is_symlink():
        require(WANT.readlink() == UNIT, "Abweichender Autostart-Link")
    else:
        require(allow_missing and not WANT.exists(), "Autostart-Link fehlt oder ist belegt")


def reload_units():
    subprocess.run(["systemctl", "daemon-reload"], check=True)


def restore():
    saved = json.loads(read(STATE) or "{}")
    require(saved.get("version") == 1, "Keine gültige Eco-Sicherung")
    entries = saved["files"]
    require(str(UNIT) in entries and set(entries) <= {str(UNIT), str(BT), str(DESKTOP)},
            "Unbekannte Dateien in der Sicherung")
    check_link(True)
    for name, entry in entries.items():
        require(read(Path(name)) in (entry["before"], entry["after"]),
                f"Seit Aktivierung geändert, bitte vergleichen: {name}")
    if WANT.is_symlink():
        WANT.unlink()
    for name, entry in entries.items():
        path = Path(name)
        if entry["before"] is None:
            path.unlink(missing_ok=True)
        else:
            replace(path, entry["before"], entry["mode"])
    reload_units()
    STATE.unlink()


def apply(changes):
    require(not STATE.exists() and not STATE.is_symlink(), "Erst --restore ausführen")
    require(not WANT.exists() and not WANT.is_symlink(), "Autostart-Link belegt")
    entries = {}
    for path, after in changes.items():
        before = read(path)
        if path == DESKTOP:
            require(before and lean(before) == after, "Autostart hat sich geändert")
        else:
            require(before is None, f"Bestehende Datei bleibt erhalten: {path}")
        entries[str(path)] = dict(before=before, after=after,
                                  mode=stat.S_IMODE(path.stat().st_mode) if before else 0o644)
    replace(STATE, json.dumps(dict(version=1, files=entries)), 0o600)
    try:
        for path, text in changes.items():
            replace(path, text, entries[str(path)]["mode"])
        subprocess.run(["systemd-analyze", "verify", str(UNIT)], check=True)
        WANT.parent.mkdir(parents=True, exist_ok=True)
        WANT.symlink_to(UNIT)
        reload_units()
    except BaseException:
        restore()
        raise


def power_led(mode):
    """Update only a known Eco unit, keeping original rollback data intact."""
    saved = json.loads(read(STATE) or "{}")
    require(saved.get("version") == 1, "Zuerst ein Eco-Profil einrichten")
    entry = saved["files"][str(UNIT)]
    original = read(UNIT)
    check_link(False)
    require(original == entry["after"], "Eco-Dienst wurde extern geändert")
    limit = next((hz for hz in PROFILES.values()
                  if original in (unit(hz), unit(hz, True))), None)
    require(limit is not None, "Unbekannte Eco-Dienstversion")
    off = mode == "off"
    require(not off or PWR.is_file(), "PWR-LED nicht gefunden")
    updated = unit(limit, off)
    if updated != original:
        try:
            replace(UNIT, updated)
            subprocess.run(["systemd-analyze", "verify", str(UNIT)], check=True)
            reload_units()
            entry["after"] = updated
            replace(STATE, json.dumps(saved), 0o600)
        except BaseException:
            replace(UNIT, original)
            reload_units()
            raise
    if off:
        PWR.write_text("0\n")
        print("PWR-LED ausgeschaltet und für den nächsten Start eingerichtet.")
    else:
        print("LED-Regel entfernt. Nach Neustart gilt wieder die Systemvorgabe.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--apply", choices=PROFILES)
    action.add_argument("--plan", choices=PROFILES)
    action.add_argument("--restore", action="store_true")
    action.add_argument("--power-led", choices=("off", "default"))
    parser.add_argument("--bluetooth-off", action="store_true")
    parser.add_argument("--lean-desktop", action="store_true")
    args = parser.parse_args()
    if args.apply or args.restore or args.power_led:
        require(os.geteuid() == 0, "Mit sudo /usr/bin/python3 -I starten")
        lock = os.open("/run/sonos-eco.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    if args.restore:
        restore()
        print("Ursprüngliche Konfiguration wiederhergestellt. Bitte neu starten.")
        return
    model = Path("/proc/device-tree/model").read_text().rstrip("\0\n")
    require("Raspberry Pi 3 Model A Plus" in model and
            platform.freedesktop_os_release().get("VERSION_CODENAME") == "trixie",
            "Für Pi 3 A+ mit Trixie vorgesehen")
    print(model)
    if args.power_led:
        power_led(args.power_led)
        return
    print("PWR-LED beim Start:", "ausschalten" if LED_COMMAND in (read(UNIT) or "") else "Systemvorgabe")
    if PWR.is_file():
        print("PWR-Helligkeitswert:", PWR.read_text().strip())
    for item in ("scaling_governor", "scaling_min_freq", "scaling_max_freq", "cpuinfo_max_freq"):
        print(item, (POLICY / item).read_text().strip())
    print("Eco-Sicherung vorhanden:", STATE.exists())
    print("CPU-Dienst installiert:", UNIT.exists(), "Bluetooth-Sperre:", BT.exists())
    if not (args.plan or args.apply):
        return
    changes = plan(args.plan or args.apply, args.bluetooth_off, args.lean_desktop)
    for path, data in changes.items():
        print(path)
        if path == DESKTOP:
            print(*(line for line in data.splitlines() if line.startswith("# sonos-eco ")), sep="\n")
        else:
            print(data)
    if args.apply:
        apply(changes)
        print("Für den nächsten Start eingerichtet. Kein automatischer Neustart.")
    else:
        print("Vorschau ohne Änderungen.")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError, subprocess.CalledProcessError) as error:
        sys.exit(f"Eco: {error}")
