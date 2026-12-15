"""Install the HyperPixel Square display as the logged-in desktop user."""
import argparse
import ast
import json
import os
from pathlib import Path
import platform
import pwd
import re
import subprocess
import sys
import tempfile
import time
from urllib.parse import quote
from urllib.request import build_opener, ProxyHandler

MODEL = Path("/proc/device-tree/model")
HOME = Path.home()
ROOT = HOME / "music-screen-api"
NODE = HOME / "node-sonos-http-api"
CONFIG = ROOT / "sonos_settings.py"
BOOT = Path("/boot/firmware/config.txt")
LIGHT = Path("/sys/class/backlight/backlight/brightness")
API = "sonos-http-api.service"
DISPLAY = "sonos-display.service"
SYSTEM = Path("/etc/systemd/system") / API
USER = HOME / ".config/systemd/user" / DISPLAY
REV = "3776f0ee2261c924c7b7204de121a38100a08ca7"
OVERLAY = "vc4-kms-dpi-hyperpixel4sq"
PACKAGES = "git nodejs npm python3-tk python3-pil.imagetk python3-aiohttp python3-requests xwayland".split()


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def run(*args, **kwargs):
    subprocess.run(args, check=True, **kwargs)


def write_new(path, data):
    if path.exists():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as file:
        file.write(data)


def configuration(room, restore):
    if CONFIG.exists():
        require(not restore, "Ziel existiert. --restore weglassen.")
        source = CONFIG.read_text()
    elif restore:
        source = restore.read_text()
    else:
        require(room and room.strip(), "Für die Ersteinrichtung --room oder --restore angeben.")
        source = (ROOT / "sonos_settings.py.example").read_text()
        source += ("\nroom_name_for_highres = " + repr(room.strip()) +
                   "\nshow_details = True\nshow_play_state = False\nshow_details_timeout = None\n")
    # Inspect literal values without executing private settings during installation.
    compile(source, str(CONFIG), "exec")
    values = {}
    for item in ast.parse(source).body:
        if isinstance(item, ast.Assign) and isinstance(item.targets[0], ast.Name):
            if isinstance(item.value, ast.Constant):
                values[item.targets[0].id] = item.value.value
    name = values.get("room_name_for_highres")
    require(isinstance(name, str) and name.strip(), "Raum in sonos_settings.py prüfen.")
    require(values.get("sonos_http_api_address") in ("localhost", "127.0.0.1")
            and str(values.get("sonos_http_api_port")) == "5005", "Lokale API auf Port 5005 erforderlich.")
    require(not (values.get("show_spotify_albumart") or values.get("show_spotify_code")),
            "Optionale Spotify-Erweiterungen bitte separat einrichten.")
    return name, source


def boot_changes(content):
    lines = [line.split("#")[0].strip().split(",")[0] for line in content.splitlines()]
    require(not any("hyperpixel" in line and line != "dtoverlay=" + OVERLAY for line in lines),
            "Abweichendes HyperPixel-Overlay. Bootdatei manuell prüfen.")
    missing = [line for line in ("dtoverlay=vc4-kms-v3d", "dtoverlay=" + OVERLAY)
               if line not in lines]
    return "\n[all]\n" + "\n".join(missing) + "\n" if missing else ""


def validate_api():
    settings = NODE / "settings.json"
    if settings.exists():
        data = json.loads(settings.read_text())
        require(isinstance(data, dict) and data.get("ip") == "127.0.0.1"
                and str(data.get("port", 5005)) == "5005" and not data.get("https"),
                "Vorhandene API-Konfiguration prüfen. Lokales HTTP auf 127.0.0.1:5005 erwartet.")


def install_api(user):
    fresh = not NODE.exists()
    if fresh:
        with tempfile.TemporaryDirectory(dir=HOME) as folder:
            checkout = Path(folder) / "api"
            run("git", "clone", "https://github.com/jishi/node-sonos-http-api.git", checkout)
            run("git", "checkout", "--detach", REV, cwd=checkout)
            run("npm", "ci", "--omit=dev", "--no-audit", "--no-fund", cwd=checkout)
            checkout.rename(NODE)
    validate_api()
    write_new(NODE / "settings.json", '{"ip":"127.0.0.1","port":5005}\n')
    marker = NODE / "node_modules/.package-lock.json"
    if not fresh and not marker.exists():
        require(not (NODE / "node_modules").exists(),
                "Bestehende node_modules ohne npm-Marker prüfen. Kein automatisches Löschen.")
        run("npm", "ci", "--omit=dev", "--no-audit", "--no-fund", cwd=NODE)
    if not SYSTEM.exists():
        require(not SYSTEM.is_symlink(), "Defekter Dienstlink.")
        unit = f"""[Unit]
Description=Sonos HTTP API
After=network.target

[Service]
User={user}
WorkingDirectory={NODE}
ExecStart=/usr/bin/node {NODE}/server.js
Restart=on-failure
RestartSec=10
NoNewPrivileges=yes
UMask=0077

[Install]
WantedBy=multi-user.target
"""
        run("sudo", "tee", SYSTEM, input=unit, text=True, stdout=subprocess.DEVNULL)
        run("sudo", "chmod", "644", SYSTEM)
    run("sudo", "systemctl", "daemon-reload")
    run("sudo", "systemctl", "enable", "--now", API)


def check_room(room):
    url = "http://127.0.0.1:5005/" + quote(room, safe="") + "/state"
    client = build_opener(ProxyHandler({}))
    for _ in range(20):
        try:
            with client.open(url, timeout=2) as response:
                state = json.load(response)
            if isinstance(state, dict) and state.get("playbackState"):
                print("Sonos-Raum erreichbar.")
                return
        except (OSError, ValueError):
            pass
        time.sleep(2)
    raise RuntimeError("Raum nicht erreichbar. Netzwerk und Sonos-API prüfen, dann erneut ausführen.")


def verify():
    run("systemctl", "is-active", API)
    run("systemctl", "--user", "is-active", DISPLAY)
    require(os.access(LIGHT, os.W_OK), "Backlight fehlt oder Schreibrecht fehlt.")
    require(any("720x720" in p.read_text().splitlines()
                for p in Path("/sys/class/drm").glob("card*-DPI-*/modes")), "720x720 fehlt.")
    run("vcgencmd", "get_throttled")
    run("systemctl", "--user", "show", DISPLAY, "-p", "NRestarts")
    print("Dienste, Displaymodus und Backlight geprüft. Bild und Standby am Gerät testen.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    for flag in ("check", "apply", "verify"):
        mode.add_argument("--" + flag, action="store_true")
    options = parser.add_mutually_exclusive_group()
    options.add_argument("--room")
    options.add_argument("--restore", type=Path)
    args = parser.parse_args()
    user = pwd.getpwuid(os.getuid()).pw_name
    require(os.getuid() != 0 and re.fullmatch(r"[a-z_][a-z0-9_-]*", user)
            and HOME == Path("/home") / user, "Als Desktop-Benutzer unter /home starten.")
    require(Path(__file__).resolve().parents[1] == ROOT, "Checkout unter ~/music-screen-api erwartet.")
    model = MODEL.read_text().strip("\0\n")
    release = platform.freedesktop_os_release()
    print(model, release["PRETTY_NAME"])
    require("Raspberry Pi 3 Model A Plus" in model and release.get("VERSION_CODENAME") == "trixie",
            "Für Raspberry Pi 3 A+ mit Trixie Desktop vorgesehen.")
    changes = boot_changes(BOOT.read_text())
    validate_api()
    if NODE.exists():
        require((NODE / "server.js").is_file() and (NODE / "package-lock.json").is_file(),
                "Vorhandenes API-Verzeichnis prüfen.")
    for path in (CONFIG, NODE, SYSTEM, USER):
        print(path, "vorhanden" if path.exists() else "fehlt")
    print("Boot-Ergänzungen:", changes or "keine")
    if not args.apply and not args.verify:
        if CONFIG.exists() or args.room or args.restore:
            configuration(args.room, args.restore)
        print("Prüfmodus, keine Änderungen. Pakete:", *PACKAGES)
        return
    room, source = configuration(args.room, args.restore)
    if args.verify:
        require(CONFIG.exists(), "Lokale Konfiguration fehlt.")
        check_room(room)
        verify()
        return
    if changes:
        require((BOOT.parent / "overlays" / (OVERLAY + ".dtbo")).exists(), "Overlay fehlt.")
    os.umask(0o077)
    require(not CONFIG.is_symlink() or CONFIG.is_file(), "Konfigurationslink prüfen.")
    run("systemctl", "--user", "show-environment", stdout=subprocess.DEVNULL)
    run("sudo", "apt-get", "update")
    run("sudo", "apt-get", "install", "-y", *PACKAGES)
    run("/usr/bin/python3", "-c", "import tkinter, PIL.ImageTk, aiohttp, requests")
    write_new(CONFIG, source)
    install_api(user)
    if changes:
        backup = str(BOOT) + ".sonos-" + str(time.time_ns())
        run("sudo", "cp", BOOT, backup)
        print("Sicherung:", backup)
        run("sudo", "tee", "-a", BOOT, input=changes, text=True, stdout=subprocess.DEVNULL)
        print("Jetzt sudo reboot ausführen, danach --apply ohne weitere Optionen wiederholen.")
        return
    require(os.access(LIGHT, os.W_OK), "Backlight fehlt. Neustart und Gruppe video prüfen.")
    write_new(USER, (ROOT / "deploy/sonos-display.service").read_text())
    run("systemctl", "--user", "daemon-reload")
    run("systemctl", "--user", "enable", "--now", DISPLAY)
    check_room(room)
    verify()


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, OSError, ValueError, SyntaxError, subprocess.CalledProcessError) as error:
        sys.exit(f"Installation abgebrochen: {error}")
