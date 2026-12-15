# Trixie-Anwendung auf einem separaten Linux-Host sichern

Auf dem Backup-Host werden Python 3.9 oder neuer, gzip und OpenSSH benötigt.
Nur deploy/backup.py wird dort gebraucht. Die Quelle ist der Benutzer admin
auf dem Pi. Der Hostschlüssel muss bereits geprüft und in known_hosts
hinterlegt sein. Für einen unter Alias gespeicherten Schlüssel zusätzlich
`--host-key-alias ALIAS` angeben. SSH verwendet eine Verbindung. Auf dem Pi
müssen die Dateien für admin lesbar sein. Dort ist kein sudo erforderlich.

```bash
python3 backup.py --backup HOST
```

Der Mountpunkt /srv/mergerfs/pool muss eingehängt sein. Den tatsächlichen
Datenträger vorab mit `findmnt /srv/mergerfs/pool` prüfen. Unter
Backups/sonos-display entsteht zunächst ein privates .partial-Verzeichnis.
Bei Fehlern bleibt es zur Diagnose bestehen. Erst nach SHA256-, gzip- und
Restore-Probe erhält es den Namen trixie-Zeitstempel-Zufallssuffix.
Es gibt keine automatische Löschung. Vorherige Sicherungen bleiben erhalten.
Der Zielordner enthält installation.tar.gz und SHA256SUMS. Die Prüfsumme
dient der Erkennung späterer Änderungen und ist keine Signatur.

Enthalten sind die beiden Projekte inklusive Git, Einstellungen und
node_modules, die zwei systemd-Units samt vorhandenen lokalen Drop-ins,
config.txt und cmdline.txt unter boot/firmware, vorhandene labwc-Verzeichnisse
und inventory.json mit Versionsständen, Paketliste und Dienststatus.
Während der Übertragung keine Updates ausführen. Die laufende Anwendung
wird weder angehalten noch neu gestartet. Die Dateien werden nacheinander
gelesen. Kein atomarer Snapshot, kein SD-Abbild und keine WLAN-Sicherung.
Archive enthalten private Konfiguration und sind unverschlüsselt.
Zugriffe auf Freigaben entsprechend einschränken.

## Nachprüfung und Wiederherstellung

ORDNER durch den ausgegebenen vollständigen Sicherungspfad ersetzen.

```bash
python3 backup.py --verify ORDNER
tar -xOf ORDNER/installation.tar.gz inventory.json | less
```

Die Probe schreibt 17 ausgewählte Pflichtdateien in ein privates temporäres
Verzeichnis und prüft unter anderem die Konfigurationssyntax. Gesicherter
Code wird dabei nicht ausgeführt. Nur für das neue Trixie-Format.
Für einen neuen Pi zunächst eine vertrauenswürdige Sicherung auswählen,
dann auf dem Backup-Host mit einem noch freien Dateinamen arbeiten.

```bash
umask 077
python3 backup.py --verify ORDNER --export-settings ./restored-settings.py
```

Die Datei über SSH ins Home-Verzeichnis des neuen Pi übertragen, nach
Prüfung des Hostschlüssels und unter einem freien Dateinamen. Auf dem Pi
im frischen Checkout gemäß [Installationsanleitung](README.md) starten.

```bash
cd ~/music-screen-api
python3 deploy/install.py --apply --restore ~/restored-settings.py
```

Dies stellt die Anzeigeeinstellungen wieder her. Individuelle Anpassungen
an Node, systemd oder Bootdateien separat vergleichen und gezielt übernehmen.
Die Sicherung der gesamten Projekte dient auch der manuellen Wiederherstellung.
