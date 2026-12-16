"""Optional PipeWire pause for the dedicated Sonos desktop user."""
import argparse
import os
from pathlib import Path
import subprocess
import sys

UNITS = ("pipewire-pulse.socket", "pipewire.socket", "filter-chain.service",
         "pipewire-pulse.service", "wireplumber.service", "pipewire.service")
RULE = f"# music-screen-api audio profile\n[Unit]\nConditionUser=!{os.getuid()}\n"


def ctl(*args):
    return subprocess.check_output(
        ["systemctl", "--user", *args], text=True, timeout=30).strip()


def files(base):
    return [base / "systemd/user" / (unit + ".d") / "90-sonos-no-audio.conf"
            for unit in UNITS]


def owned(path):
    if path.is_symlink() or (path.exists() and path.read_bytes() != RULE.encode()):
        raise ValueError(f"Fremde oder geänderte Datei zuerst prüfen: {path}")
    return path.exists()


def profile(mode, runtime, config):
    temporary, permanent = files(runtime), files(config)
    existing = [p for p in temporary + permanent if owned(p)]
    if mode == "restore":
        for path in existing:
            path.unlink()
        ctl("daemon-reload")
        print("Eigene Regeln entfernt. Für normalen Autostart neu starten.")
        return
    if mode == "test" and any(p in existing for p in permanent):
        raise ValueError("Dauerprofil vorhanden. Erst zurücksetzen.")
    for unit in UNITS:
        state = ctl("show", "-p", "LoadState", "--value", unit)
        if state != "loaded":
            raise ValueError(f"{unit}: {state}. Keine Änderungen.")
        print(unit, ctl("show", "-p", "ActiveState", "--value", unit))
    print("Temporäre Regeln:", sum(p in existing for p in temporary),
          "Dauerhafte Regeln:", sum(p in existing for p in permanent))
    if mode == "plan":
        print("Vorschau ohne Änderungen. Test und Aktivierung stoppen lokales Audio.")
        return
    created = []
    try:
        for path in temporary if mode == "test" else permanent:
            if path in existing:
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("x") as out:
                created.append(path)
                out.write(RULE)
        ctl("daemon-reload")
        ctl("stop", *UNITS)
        for unit in UNITS:
            if ctl("show", "-p", "ActiveState", "--value", unit) != "inactive":
                raise ValueError(f"{unit} ist nicht inaktiv")
    except (OSError, ValueError, subprocess.SubprocessError):
        for path in created:
            path.unlink(missing_ok=True)
        ctl("daemon-reload")
        raise
    print("Lokales Audio pausiert.", "Bis zum Neustart." if mode == "test"
          else "Dauerprofil aktiv. Temporäre Regeln verfallen beim Neustart.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    for mode in ("test", "apply", "restore"):
        group.add_argument("--" + mode, action="store_const", const=mode, dest="mode")
    args = parser.parse_args()
    if os.geteuid() == 0 or not os.getenv("XDG_RUNTIME_DIR"):
        sys.exit("Als Desktop-Benutzer in eigener Sitzung ohne sudo ausführen.")
    profile(args.mode or "plan", Path(os.environ["XDG_RUNTIME_DIR"]),
            Path(os.getenv("XDG_CONFIG_HOME") or Path.home() / ".config"))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        sys.exit(f"{error} Bei teilweise gestoppten Diensten neu starten.")
