"""Pull a Trixie Sonos installation via SSH. Run on the backup host."""
import argparse
import ast
from datetime import datetime
import getpass
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tarfile
import tempfile

POOL = Path("/srv/mergerfs/pool")
APP = "home/admin/music-screen-api/"
NODE = "home/admin/node-sonos-http-api/"
SETTINGS = APP + "sonos_settings.py"
REQUIRED = (
    SETTINGS, APP + "go_sonos_highres.py", APP + "display_controller.py",
    APP + "deploy/install.py", APP + "radio_logos.py", APP + "text_layout.py",
    APP + "sonos_user_data.py", APP + "hyperpixel_backlight.py",
    NODE + "settings.json", NODE + "server.js", NODE + "package.json",
    NODE + "package-lock.json", "boot/firmware/config.txt", "boot/firmware/cmdline.txt",
    "etc/systemd/system/sonos-http-api.service",
    "home/admin/.config/systemd/user/sonos-display.service", "inventory.json",
)
ARCHIVE = "installation.tar.gz"
SYSTEM = "etc/systemd/system/"
CPU = SYSTEM + "sonos-cpu-limit.service"
LINK = SYSTEM + "multi-user.target.wants/sonos-cpu-limit.service"
BT = SYSTEM + "bluetooth.service.d/90-sonos-eco.conf"
ECO = "var/lib/sonos-display-eco/state.json"
DESKTOP = "etc/xdg/labwc/autostart"
USER = "home/admin/.config/"
KIOSK = USER + "sonos-display/kiosk.json"
RC = USER + "labwc/rc.xml"
KEYBOARD = USER + "autostart/squeekboard.desktop"
AUDIO = [USER + "systemd/user/" + unit + ".d/90-sonos-no-audio.conf" for unit in (
    "pipewire-pulse.socket", "pipewire.socket", "filter-chain.service",
    "pipewire-pulse.service", "wireplumber.service", "pipewire.service")]
PROFILES = [CPU, LINK, BT, ECO, DESKTOP, KIOSK, RC, KEYBOARD] + AUDIO
V2 = {APP + name for name in ("music_covers.py", "performance.py", "webhook_handler.py",
                              "deploy/eco.py", "deploy/kiosk.py", "deploy/audio.py")}
# Send the same allowlist as used by the verifier. Only the fixed Eco file needs sudo.
REMOTE = "paths = " + repr(PROFILES) + "\n" + r'''
import io, json, os, subprocess, sys, tarfile, time

os.chdir("/")
def command(*args):
    return subprocess.check_output(args, timeout=60, text=True).strip()

app = "home/admin/music-screen-api"
node = "home/admin/node-sonos-http-api"
unit = "etc/systemd/system/sonos-http-api.service"
display = "home/admin/.config/systemd/user/sonos-display.service"
info = {
    "format": 2,
    "system": command("uname", "-a"),
    "os": open("/etc/os-release").read(),
    "model": open("/proc/device-tree/model").read().strip("\x00"),
    "python": command("python3", "--version"),
    "node": command("node", "--version"),
    "npm": command("npm", "--version"),
    "packages": command("dpkg-query", "-W").splitlines(),
    "power": command("vcgencmd", "get_throttled"),
}
cpu, link, bt, eco, desktop, kiosk, rc, keyboard, *audio = paths
present = []
for p in paths:
    try:
        os.lstat(p)
    except FileNotFoundError:
        continue
    if p != link and (os.path.islink(p) or not os.path.isfile(p)):
        sys.exit("Ungültige Profildatei: " + p)
    present.append(p)
protected = None
if eco in present and not os.access(eco, os.R_OK):
    if os.path.islink(eco) or not os.path.isfile(eco):
        sys.exit("Ungültige Eco-Datei")
    ask = "--ask-sudo" in sys.argv
    password = sys.stdin.buffer.readline() if ask else b""
    result = subprocess.run(["sudo", "-S" if ask else "-n", "-p", "", "--",
                             "/usr/bin/cat", "/" + eco], input=password,
                            stdout=subprocess.PIPE, timeout=30)
    del password
    if result.returncode:
        sys.exit("Eco-Sicherung nicht lesbar. --ask-sudo und Pi-Passwort prüfen.")
    protected = result.stdout
info["profiles"] = dict(files=present,
                        cpu_limit_khz=(800000 if "echo 800000 " in open(cpu).read()
                                       else 1000000) if cpu in present else None,
                        cpu=cpu in present, bluetooth_off=bt in present,
                        kiosk=kiosk in present, audio_rules=len(set(audio) & set(present)),
                        lean_desktop=desktop in present and
                            "# sonos-eco " in open(desktop).read(),
                        keyboard_off=keyboard in present and
                            "Hidden=true" in open(keyboard).read())
for repo in (app, node):
    info[repo] = {
        "commit": command("git", "-C", repo, "rev-parse", "HEAD"),
        "changes": command("git", "-C", repo, "status", "--short"),
    }
for path, flags in ((unit, []), (display, ["--user"])):
    info[path] = command("systemctl", *flags, "show", os.path.basename(path),
                         "-p", "ActiveState", "-p", "UnitFileState", "-p", "NRestarts")
def include(entry):
    if any(part in {"__pycache__", ".venv", ".pytest_cache"} for part in entry.name.split("/")):
        return None
    if entry.name.startswith(node + "/cache/") or entry.name.startswith(node + "/static/tts/"):
        return None
    return entry

with tarfile.open(fileobj=sys.stdout.buffer, mode="w|gz", compresslevel=3) as archive:
    for path in (app, node, unit, display, "boot/firmware/config.txt", "boot/firmware/cmdline.txt"):
        archive.add(path, filter=include)
    for path in (unit + ".d", display + ".d", "home/admin/.config/labwc", "etc/xdg/labwc"):
        if os.path.exists(path):
            archive.add(path, filter=include)
    for path in present:
        if path in (desktop, rc):
            continue  # included by the two labwc directories
        if path == eco and protected is not None:
            entry = archive.gettarinfo(path)
            if not entry.isfile() or entry.size != len(protected):
                sys.exit("Eco-Datei geändert")
            archive.addfile(entry, io.BytesIO(protected))
        else:
            archive.add(path, recursive=False)
    data = json.dumps(info, indent=2).encode()
    member = tarfile.TarInfo("inventory.json")
    member.size = len(data)
    member.mtime = int(time.time())
    archive.addfile(member, io.BytesIO(data))
'''


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(path):
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(chunk)
    return result.hexdigest()


def check_profiles(info, files):
    profile = info["profiles"]
    present = set(files)
    require(sorted(profile["files"]) == sorted(present), "Profilinventar weicht ab")
    audio = present.intersection(AUDIO)
    require(len(audio) in (0, 6) and len(audio) == profile["audio_rules"],
            "Unvollständiges Audioprofil")
    for name in audio:
        require(re.fullmatch(rb"# music-screen-api audio profile\n\[Unit\]\nConditionUser=![0-9]+\n",
                             files[name]), "Ungültige Audioregel: " + name)
    for name, flag in ((CPU, "cpu"), (BT, "bluetooth_off"), (KIOSK, "kiosk")):
        require(profile[flag] == (name in present), "Falscher Profilstatus: " + flag)
    lean = b"# sonos-eco " in files.get(DESKTOP, b"")
    hidden = b"Hidden=true" in files.get(KEYBOARD, b"")
    require(lean == profile["lean_desktop"] and hidden == profile["keyboard_off"],
            "Desktop-Inventar weicht ab")
    if lean or present.intersection({CPU, LINK, ECO, BT}):
        require({CPU, LINK, ECO} <= present, "Eco-Profil unvollständig")
        limit = profile["cpu_limit_khz"]
        require(limit in (800000, 1000000) and f"echo {limit} ".encode() in files[CPU],
                "CPU-Limit stimmt nicht")
        state = json.loads(files[ECO])
        managed = {CPU} | ({BT} & present) | ({DESKTOP} if lean else set())
        require(state["version"] == 1 and set(state["files"]) == {"/" + n for n in managed},
                "Eco-Zustand passt nicht zum Profil")
        for name in managed:
            item = state["files"]["/" + name]
            require(item["after"] == files[name].decode() and isinstance(item["mode"], int)
                    and (isinstance(item["before"], str) if name == DESKTOP else item["before"] is None),
                    "Eco-Rücknahme prüfen: " + name)
    if KIOSK in present or b'Sonos Music Screen' in files.get(RC, b''):
        require({KIOSK, RC} <= present, "Kiosk-Profil unvollständig")
        state = json.loads(files[KIOSK])
        require(set(state) in ({"rc"}, {"rc", "keyboard"}), "Kiosk-Zustand ungültig")
        for key, name in (("rc", RC), ("keyboard", KEYBOARD)):
            if key in state:
                before, after = state[key]
                require(name in present and after == files[name].decode()
                        and (before is None or isinstance(before, str)),
                        "Kiosk-Rücknahme prüfen: " + name)


def check_release(settings, profiles):
    require(isinstance(settings, dict) and settings.get("ip") == "127.0.0.1"
            and str(settings.get("port", 5005)) == "5005" and not settings.get("https")
            and settings.get("webhook") == "http://127.0.0.1:8080/"
            and settings.get("webhookType", "type") == "type"
            and settings.get("webhookData", "data") == "data"
            and not settings.get("webhookHeaderName") and not settings.get("webhookHeaderContents"),
            "Lokale API oder Webhook weicht ab")
    require(b"echo 800000 " in profiles[CPU], "800 MHz erwartet")
    led = b"ExecStart=-/bin/sh -ec 'echo 0 > /sys/class/leds/PWR/brightness'"
    require(led in profiles[CPU].splitlines(), "PWR-LED-Regel fehlt")


def inspect(folder, destination=None, require_full=False, require_release=False):
    path = folder / ARCHIVE
    expected = (folder / "SHA256SUMS").read_text().strip()
    require(expected == digest(path) + "  " + ARCHIVE, "SHA256 stimmt nicht")
    subprocess.run(["gzip", "-t", path], check=True)
    found = set()
    profiles = {}
    with tempfile.TemporaryDirectory() as work, tarfile.open(path, "r:gz") as archive:
        members = archive.getmembers()
        inv = [m for m in members if m.name == "inventory.json"]
        require(len(inv) == 1 and inv[0].isfile() and inv[0].size <= 16 * 1024**2,
                "Inventar fehlt oder ungültig")
        info = json.load(archive.extractfile(inv[0]))
        version = info["format"]
        require(version in (1, 2), "Unbekanntes Format")
        required = set(REQUIRED)
        if version == 2:
            required.update(V2)
        if require_release:
            required.add(APP + "deploy/webhook.py")
        for member in members:
            if version == 2 and member.name == LINK:
                require(member.issym() and member.linkname == "/" + CPU and LINK not in profiles,
                        "Ungültiger CPU-Autostart-Link")
                profiles[LINK] = member.linkname
                continue
            if member.name not in required and not (version == 2 and member.name in PROFILES):
                continue
            require(member.isfile() and member.name not in found and member.size <= 16 * 1024**2,
                    "Unzulässige Pflichtdatei: " + member.name)
            found.add(member.name)
            data = archive.extractfile(member).read()
            require(data.strip(), "Leere Pflichtdatei: " + member.name)
            # Restore only fixed, known paths. Never follow archive symlinks or run saved code.
            target = Path(work) / member.name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            if member.name in PROFILES:
                profiles[member.name] = target.read_bytes()
            if member.name.endswith(".json"):
                obj = json.loads(target.read_bytes())
                if member.name == "inventory.json":
                    require(obj.get("packages"), "Inventar fehlt")
                    for repo in (APP, NODE):
                        require(re.fullmatch("[0-9a-f]{40,64}", obj[repo.rstrip("/")]["commit"]),
                                "Git-Stand fehlt")
            if member.name == SETTINGS:
                try:
                    tree = ast.parse(target.read_bytes())
                except SyntaxError:
                    raise ValueError("Syntaxfehler in sonos_settings.py") from None
                require(any(isinstance(i, ast.Assign) and isinstance(i.targets[0], ast.Name)
                            and i.targets[0].id == "room_name_for_highres"
                            and isinstance(i.value, ast.Constant) and isinstance(i.value.value, str)
                            and i.value.value.strip() for i in tree.body), "Raum fehlt")
            if member.name.endswith(".service"):
                require(b"[Service]" in data and b"ExecStart=" in data, "Unit unvollständig")
        missing = required - found
        require(not missing, "Fehlende Dateien: " + ", ".join(sorted(missing)))
        if version == 2:
            check_profiles(info, profiles)
            print("Profilprüfung OK:", {k: v for k, v in info["profiles"].items() if k != "files"})
        else:
            print("Format 1: Altbestand ohne Profilprüfung")
        if require_full or require_release:
            require(set(profiles) == set(PROFILES) and info["profiles"]["lean_desktop"]
                    and info["profiles"]["keyboard_off"] and "keyboard" in json.loads(profiles[KIOSK]),
                    "Vollständiges Eco-, Kiosk- und Audioprofil erwartet")
        if require_release:
            check_release(json.loads((Path(work) / NODE / "settings.json").read_bytes()), profiles)
            print("Release-Profil OK – lokaler Webhook, LED-Regel und CPU-Limit 800 MHz")
            for repo in (APP, NODE):
                print(repo.rstrip("/").split("/")[-1], info[repo.rstrip("/")]["commit"])
        if destination:
            with destination.open("xb") as out:
                out.write((Path(work) / SETTINGS).read_bytes())
    print("SHA256, gzip und Wiederherstellung von", len(found), "Pflichtdateien OK")


def backup(host, alias, ask_sudo=False, require_full=False, require_release=False):
    require(os.path.ismount(POOL), "MergerFS-Pool ist nicht eingehängt")
    require(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9.-]*", host), "Ungültiger Host")
    ssh = ["ssh", "-T", "-o", "ConnectTimeout=10", "-o", "ServerAliveInterval=15",
           "-o", "StrictHostKeyChecking=yes"]
    if alias:
        require(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9.-]*", alias), "Ungültiger Alias")
        ssh += ["-o", "HostKeyAlias=" + alias]
    base = POOL / "Backups/sonos-display"
    base.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    work = Path(tempfile.mkdtemp(prefix=".partial-" + stamp + "-", dir=base))
    try:
        print("Übertragung von admin@" + host, flush=True)
        with (work / ARCHIVE).open("xb") as out:
            command = "PYTHONDONTWRITEBYTECODE=1 GIT_OPTIONAL_LOCKS=0 python3 "
            data = REMOTE.encode()
            if ask_sudo:
                require(sys.stdin.isatty(), "Für --ask-sudo ein Terminal verwenden")
                command += "-c " + shlex.quote(REMOTE) + " --ask-sudo"
                data = (getpass.getpass("sudo-Passwort auf dem Pi (admin): ") + "\n").encode()
            else:
                command += "-"
            subprocess.run(ssh + ["admin@" + host, command], input=data, stdout=out, check=True)
        (work / "SHA256SUMS").write_text(digest(work / ARCHIVE) + "  " + ARCHIVE + "\n")
        inspect(work, require_full=require_full, require_release=require_release)
        final = base / ("trixie-" + work.name[len(".partial-"):])
        require(not final.exists(), "Ziel existiert bereits")
        work.rename(final)
        print("Backup erfolgreich:", final)
    except BaseException:
        print("Unvollständige Sicherung:", work, file=sys.stderr)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--backup", metavar="HOST")
    action.add_argument("--verify", type=Path, metavar="ORDNER")
    parser.add_argument("--require-full-profile", action="store_true", help="Alle Profile voraussetzen")
    parser.add_argument("--require-release-profile", action="store_true",
                        help="Volles Profil mit 800 MHz, PWR-LED aus und lokalem Webhook prüfen")
    parser.add_argument("--ask-sudo", action="store_true", help="Pi-Passwort für Eco-Datei")
    parser.add_argument("--host-key-alias")
    parser.add_argument("--export-settings", type=Path, metavar="NEUE_DATEI")
    args = parser.parse_args()
    os.umask(0o077)
    if args.verify:
        inspect(args.verify, args.export_settings, args.require_full_profile, args.require_release_profile)
    else:
        require(not args.export_settings, "Export nur mit --verify")
        backup(args.backup, args.host_key_alias, args.ask_sudo, args.require_full_profile, args.require_release_profile)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, tarfile.TarError, subprocess.CalledProcessError) as error:
        sys.exit("Fehler: " + str(error))
