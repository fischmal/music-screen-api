"""Pull a Trixie Sonos installation via SSH. Run on the backup host."""
import argparse
import ast
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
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
REMOTE = r'''
import io, json, os, subprocess, sys, tarfile, time

os.chdir("/")
def command(*args):
    return subprocess.check_output(args, timeout=60, text=True).strip()

app = "home/admin/music-screen-api"
node = "home/admin/node-sonos-http-api"
unit = "etc/systemd/system/sonos-http-api.service"
display = "home/admin/.config/systemd/user/sonos-display.service"
info = {
    "format": 1,
    "system": command("uname", "-a"),
    "os": open("/etc/os-release").read(),
    "model": open("/proc/device-tree/model").read().strip("\x00"),
    "python": command("python3", "--version"),
    "node": command("node", "--version"),
    "npm": command("npm", "--version"),
    "packages": command("dpkg-query", "-W").splitlines(),
    "power": command("vcgencmd", "get_throttled"),
}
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


def inspect(folder, destination=None):
    path = folder / ARCHIVE
    expected = (folder / "SHA256SUMS").read_text().strip()
    require(expected == digest(path) + "  " + ARCHIVE, "SHA256 stimmt nicht")
    subprocess.run(["gzip", "-t", path], check=True)
    found = set()
    with tempfile.TemporaryDirectory() as work, tarfile.open(path, "r|gz") as archive:
        for member in archive:
            if member.name not in REQUIRED:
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
            if member.name.endswith(".json"):
                obj = json.loads(target.read_bytes())
                if member.name == "inventory.json":
                    require(obj.get("format") == 1 and obj.get("packages"), "Inventar fehlt")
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
        missing = set(REQUIRED) - found
        require(not missing, "Fehlende Dateien: " + ", ".join(sorted(missing)))
        if destination:
            with destination.open("xb") as out:
                out.write((Path(work) / SETTINGS).read_bytes())
    print("SHA256, gzip und Wiederherstellung von", len(found), "Pflichtdateien OK")


def backup(host, alias):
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
            subprocess.run(ssh + ["admin@" + host, "PYTHONDONTWRITEBYTECODE=1 GIT_OPTIONAL_LOCKS=0 python3 -"],
                           input=REMOTE.encode(), stdout=out, check=True)
        (work / "SHA256SUMS").write_text(digest(work / ARCHIVE) + "  " + ARCHIVE + "\n")
        inspect(work)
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
    parser.add_argument("--host-key-alias")
    parser.add_argument("--export-settings", type=Path, metavar="NEUE_DATEI")
    args = parser.parse_args()
    os.umask(0o077)
    if args.verify:
        inspect(args.verify, args.export_settings)
    else:
        require(not args.export_settings, "Export nur mit --verify")
        backup(args.backup, args.host_key_alias)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, tarfile.TarError, subprocess.CalledProcessError) as error:
        sys.exit("Fehler: " + str(error))
