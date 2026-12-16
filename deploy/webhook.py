"""Configure the local Sonos callback without touching other API settings."""
import argparse
import json
import os
from pathlib import Path
import sys
import tempfile

URL = "http://127.0.0.1:8080/"
SETTINGS = Path.home() / "node-sonos-http-api/settings.json"


def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Doppelte JSON-Schlüssel in settings.json")
    return obj


def configure(path, mode):
    if path.is_symlink() or not path.is_file() or path.stat().st_uid != os.getuid():
        raise ValueError("Eigene reguläre settings.json erforderlich")
    original = path.read_bytes()
    settings = json.loads(original, object_pairs_hook=unique)
    if (not isinstance(settings, dict) or settings.get("ip") != "127.0.0.1"
            or str(settings.get("port", 5005)) != "5005" or settings.get("https")):
        raise ValueError("Lokale HTTP-API auf 127.0.0.1:5005 erforderlich")
    if "webhook" in settings and settings["webhook"] != URL:
        raise ValueError("Abweichender Webhook bleibt unverändert")
    enabled = "webhook" in settings
    if mode == "plan":
        if enabled:
            print("Lokaler Webhook ist eingerichtet.")
            print("Konfiguriertes Ziel:", URL)
        else:
            print("Lokaler Webhook ist noch nicht eingerichtet.")
            print("Vorgesehenes Ziel bei Aktivierung:", URL)
        return
    if mode == "apply":
        if (settings.get("webhookType", "type") != "type"
                or settings.get("webhookData", "data") != "data"
                or settings.get("webhookHeaderName") or settings.get("webhookHeaderContents")):
            raise ValueError("Individuelle Webhook-Einstellungen zuerst prüfen")
        settings["webhook"] = URL
    elif mode == "disable":
        settings.pop("webhook", None)
    else:
        raise ValueError("Unbekannter Modus")
    if enabled == ("webhook" in settings):
        print("Keine Änderung erforderlich")
        return
    data = json.dumps(settings, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        temp = Path(out.name)
        try:
            out.write(data.encode())
            out.flush()
            os.fsync(out.fileno())
            out.close()
            if path.is_symlink() or path.read_bytes() != original:
                raise ValueError("settings.json wurde zwischenzeitlich geändert")
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)
    print("settings.json aktualisiert. Sonos-API neu starten.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    for mode in ("apply", "disable"):
        group.add_argument("--" + mode, action="store_const", const=mode, dest="mode")
    args = parser.parse_args()
    if os.geteuid() == 0:
        sys.exit("Als Desktop-Benutzer ohne sudo starten")
    try:
        configure(SETTINGS, args.mode or "plan")
    except (OSError, ValueError) as error:
        sys.exit(str(error))
