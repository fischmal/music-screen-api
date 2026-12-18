# Trixie-Anwendung auf einem separaten Linux-Host sichern

Auf dem Backup-Host werden Python 3.9 oder neuer, gzip und OpenSSH benötigt.
Nur deploy/backup.py wird dort gebraucht. Die Quelle ist der Benutzer admin
auf dem Pi. Der Hostschlüssel muss bereits geprüft und in known_hosts
hinterlegt sein. Für einen unter Alias gespeicherten Schlüssel zusätzlich
`--host-key-alias ALIAS` angeben. SSH verwendet eine Verbindung. Auf dem Pi
müssen die Dateien bis auf die Eco-Rücknahmedatei für admin lesbar sein.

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

Die Probe schreibt die ausgewählten Pflichtdateien in ein privates temporäres
Verzeichnis und prüft unter anderem die Konfigurationssyntax. Gesicherter
Code wird dabei nicht ausgeführt. Format 1 prüft weiterhin 17 Dateien ohne Profilnachweis. Das ältere Raspbian-Archiv hat ein anderes Format.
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

## Format 2 ab PR 18

Auf dem Backup-Host das aktualisierte deploy/backup.py verwenden. Für den
vollständig reduzierten Desktop einschließlich aller drei Profile:

```bash
python3 backup.py --backup HOST --host-key-alias ALIAS --ask-sudo --require-full-profile
python3 backup.py --verify ORDNER --require-full-profile
tar -xOf ORDNER/installation.tar.gz inventory.json | python3 -c 'import json,sys; print(json.load(sys.stdin)["profiles"])'
```

Ohne Hostalias die Option samt Wert entfernen. Auf einem vertrauenswürdigen
Backup-Host fragt --ask-sudo zuerst verdeckt nach dem sudo-Passwort des
Pi-Benutzers admin. Danach kann SSH separat das Anmeldepasswort verlangen.
Das erste Passwort wird über die SSH-Standardeingabe übertragen. Es steht
weder in der Kommandozeile noch im Archiv. Nur zum Lesen von
/var/lib/sonos-display-eco/state.json wird sudo mit /usr/bin/cat aufgerufen.
Ohne --ask-sudo wird bei Bedarf sudo -n versucht. Fehlende Berechtigung
bricht die Sicherung ab. Rechte der Originaldatei unverändert lassen.

Die Probe prüft 23 Basisdateien und bei vollständigem Profil 13 weitere
Dateien sowie das exakte Ziel des CPU-Autostartlinks, ohne ihm zu folgen.
Das Inventar beschreibt die vorgefundenen dauerhaften Konfigurationen im
Standardpfad /home/admin/.config, keine Laufzeitmessung. Temporäre Regeln
unter /run und abweichende XDG-Pfade sind nicht enthalten. Ohne
--require-full-profile dürfen ganze Profile fehlen. Unvollständige
Audio-Regelsätze oder abweichende Eco- und Kiosk-Rücknahmedaten führen
auch dann zum Abbruch. Alte Trixie-Archive ohne strenge Option prüfen.

### Profile auf einem frischen Pi wieder einrichten

Nach der Basisinstallation die Angaben in inventory.json vergleichen.
Die gesicherten Zustandsdateien dokumentieren die ursprüngliche Installation.
Keine alten Systemdateien, Autostarts oder Rücknahmedaten pauschal über das
neue System kopieren. Die Skripte sichern beim Anwenden den neuen Ausgangszustand.
Für eco-plus mit Bluetooth-Sperre, reduziertem Desktop, ausgeblendeter
Bildschirmtastatur und sechs Audio-Regeln als admin im Desktop-Konto:

```bash
cd ~/music-screen-api &&
python3 deploy/kiosk.py --apply --no-keyboard &&
python3 deploy/audio.py --apply &&
sudo /usr/bin/python3 -I deploy/eco.py --apply eco-plus --bluetooth-off --lean-desktop &&
sudo reboot
```

Bei anderen Profilen die Optionen anhand von [ECO.md](ECO.md) anpassen.
Nach Neustart mit deploy/diagnose.sh sowie den Vorschauen von audio.py und
eco.py prüfen. Cover, Standby und Aufwachen am Gerät testen.

### Referenzinstallation vor v1.0.0 prüfen

Auf dem Sicherungshost die aktuelle Version von deploy/backup.py verwenden.
HOST durch den bekannten SSH-Namen des Pi ersetzen. Bei Bedarf den bereits
geprüften Hostschlüssel mit `--host-key-alias ALIAS` auswählen. Für die
zweite Zeile den ausgegebenen Sicherungsordner einsetzen.

```bash
python3 backup.py --backup HOST --ask-sudo --require-release-profile
python3 backup.py --verify ORDNER --require-release-profile
```

Der Schalter umfasst die vollständige Profilprüfung. Zusätzlich prüft er
800 MHz, den LED-Befehl in der CPU-Unit, deploy/webhook.py und die lokale
HTTP-API mit Standard-Webhook in settings.json. Beide Git-Commits aus dem
Inventar mit den erwarteten Ständen vergleichen. Lokale Änderungen im
Inventar separat prüfen. Die Prüfung belegt weder einen unveränderten
Arbeitsbaum noch eine erfolgreiche Neuinstallation. Ältere Archive können
weiterhin mit den bisherigen Optionen geprüft werden.

Bei der Wiederherstellung nach Einrichtung des Eco-Profils und vor dem
Neustart die [LED-Regel](ECO.md) mit
`sudo /usr/bin/python3 -I deploy/eco.py --power-led off` ergänzen.
Den [lokalen Webhook](README.md) nach Einrichtung beider Dienste als
Desktop-Benutzer prüfen und bei Bedarf aktivieren. Nach dem Neustart
Wiedergabe ändern und den Webhook-Zähler kontrollieren.
