"""User-only labwc cursor rule and optional XDG on-screen keyboard override."""
import argparse
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import xml.etree.ElementTree as ET

BASE = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
RC = BASE / "labwc/rc.xml"
KEYBOARD = BASE / "autostart/squeekboard.desktop"
STATE = BASE / "sonos-display/kiosk.json"
RULE = """<windowRules>
    <windowRule title="Sonos Music Screen">
      <action name="HideCursor" />
    </windowRule>
  </windowRules>"""
HIDDEN = "[Desktop Entry]\nType=Application\nName=Squeekboard\nHidden=true\n"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def insert_rule(text):
    root = ET.fromstring(text)
    name = root.tag.split("}")[-1]
    require(name in ("labwc_config", "openbox_config"), "Unbekanntes XML-Format")
    require("Sonos Music Screen" not in text, "Sonos-Regel bereits vorhanden")
    # Keep unrelated XML, comments and formatting intact.
    close = "</" + name + ">"
    if close in text:
        before, after = text.rsplit(close, 1)
        result = before + "  " + RULE + "\n" + close + after
    else:
        result = re.sub(r"(<" + name + r"\b[^>]*?)/>", lambda m:
                        m[1] + ">\n  " + RULE + "\n" + close, text, count=1)
    require(any(e.attrib.get("name") == "HideCursor" for e in ET.fromstring(result).iter()),
            "Fensterregel konnte nicht eingefügt werden")
    return result


def read(path):
    require(not path.is_symlink(), f"Symbolischer Link: {path}")
    return path.read_bytes().decode() if path.exists() else None


def write(path, text):
    if text is None:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        tmp = Path(out.name)
        try:
            out.write(text.encode())
            out.close()
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)


def plan(no_keyboard):
    require(read(STATE) is None, "Kiosk-Profil vorhanden. Erst --restore verwenden.")
    original = read(RC)
    source = original
    if source is None:
        # Without --merge-config a new user rc.xml shadows the system file.
        merged = False
        for proc in Path("/proc").glob("[0-9]*/cmdline"):
            try:
                if proc.stat().st_uid != os.getuid():
                    continue
                args = proc.read_bytes().split(b"\0")
                if args[0].endswith(b"labwc") and (b"--merge-config" in args or b"-m" in args):
                    merged = True
                    break
            except OSError:
                continue
        if not merged:
            for folder in (os.getenv("XDG_CONFIG_DIRS") or "/etc/xdg").split(":"):
                path = Path(folder) / "labwc/rc.xml"
                if path.is_file():
                    source = path.read_text()
                    print("Übernehme Systemvorlage", path)
                    break
    changes = {"rc": [original, insert_rule(source if source is not None else "<labwc_config/>")]}
    if no_keyboard:
        require(read(KEYBOARD) is None, f"Eigene Datei vorhanden: {KEYBOARD}")
        changes["keyboard"] = [None, HIDDEN]
    return changes


def update(changes, restore=False):
    paths = {"rc": RC, "keyboard": KEYBOARD}
    for key, pair in changes.items():
        current = read(paths[key])
        require(current in pair if restore else current == pair[0],
                f"Geänderte Datei zuerst prüfen: {paths[key]}")
    if not restore:
        require(read(STATE) is None, "Sicherung vorhanden")
        write(STATE, json.dumps(changes))
    for key, pair in changes.items():
        write(paths[key], pair[0 if restore else 1])
    if restore:
        STATE.unlink()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true")
    mode.add_argument("--restore", action="store_true")
    parser.add_argument("--no-keyboard", action="store_true")
    args = parser.parse_args()
    require(os.geteuid() != 0, "Ohne sudo als Desktop-Benutzer starten.")
    if args.restore:
        require(STATE.is_file(), "Keine Kiosk-Sicherung")
        update(json.loads(read(STATE)), restore=True)
    else:
        changes = plan(args.no_keyboard)
        print(RC, RULE)
        if args.no_keyboard:
            print(KEYBOARD, HIDDEN)
        if not args.apply:
            print("Vorschau ohne Änderungen")
            return
        update(changes)
    print("Beim nächsten Desktop-Login wirksam.")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, ET.ParseError) as error:
        sys.exit(str(error))
