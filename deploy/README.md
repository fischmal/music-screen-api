# Sonos Display unter Raspberry Pi OS Trixie

## Automatisierte Einrichtung

Für Raspberry Pi 3 Model A+ mit HyperPixel 4.0 Square, Raspberry Pi OS
Trixie Desktop (Zielsystem 32 Bit), automatischem Desktop-Login, WLAN und SSH.
Im Imager den späteren Desktop-Benutzer anlegen. Alle Befehle in dessen
Sitzung ausführen. Das Skript ruft sudo bei Bedarf selbst auf.

### Bestehendes System

```bash
cd ~/music-screen-api &&
git pull --ff-only origin master &&
python3 deploy/install.py --check &&
python3 deploy/install.py --verify
```

Ohne Optionen gilt ebenfalls der lokale Prüfmodus. Er liest Modell, OS,
Pfade, Bootdatei und Einstellungen, installiert nichts und benötigt kein sudo.
Die Paketliste ist die Soll-Liste. --verify fragt zusätzlich den konfigurierten
Raum ab, prüft beide Dienste, den DPI-Modus und das Schreibrecht auf das
Backlight. Es zeigt den Spannungsstatus und den Neustartzähler an.
Die Prüfung schaltet die Beleuchtung nicht um. Bei laufender Installation
ist kein --apply nötig.

### Neue SD-Karte

```bash
sudo apt-get update &&
sudo apt-get install -y git &&
git clone https://github.com/fischmal/music-screen-api.git ~/music-screen-api &&
cd ~/music-screen-api &&
python3 deploy/install.py --check --room 'Küche'
```

Für die erste Installation **eine** der beiden Varianten verwenden.

* Neue Konfiguration mit eingeblendeten Details und ohne Wiedergabestatistik

```bash
python3 deploy/install.py --apply --room 'Küche'
```

* Wiederherstellung aus einer vertrauenswürdigen, bereits entpackten Kopie.
  Nur die private Python-Datei ins Home-Verzeichnis übertragen. Sie wird beim
  Start der Anzeige als Code ausgeführt. Alte Bootdateien, Autostarts und
  node_modules bleiben im Backup.

```bash
python3 deploy/install.py --apply --restore ~/sonos_settings.py
```

Falls eine Boot-Ergänzung gemeldet wird, den ausgegebenen Sicherungspfad
notieren, dann `sudo reboot` ausführen. Nach erneuter Anmeldung fortsetzen.

```bash
cd ~/music-screen-api &&
python3 deploy/install.py --apply &&
python3 deploy/install.py --verify
```

Das Skript verwendet APT und installiert bei einer neuen API den Git-Stand
3776f0ee2261c924c7b7204de121a38100a08ca7 mit npm ci als Desktop-Benutzer.
Der HTTP-Dienst hört lokal auf 127.0.0.1 Port 5005. Der Installer erwartet
diesen Endpunkt ohne Authentifizierung und wörtliche Einstellungen für Raum,
Host und Port. Optionale Spotify-API-Erweiterungen sind ausgenommen.
Spotify-Wiedergabe über Sonos funktioniert ohne diese Erweiterungen.

Wiederholtes --apply aktualisiert Paketlisten und kann APT-Pakete aktualisieren.
Es aktiviert und startet fehlende bzw. gestoppte Dienste. Bereits laufende
Dienste werden nicht neu gestartet. Vorhandene Units, Einstellungen, der
API-Checkout und installierte node_modules werden nicht ersetzt. Bestehende
Units müssen zur Installation passen. Bei abweichenden Bootprofilen, anderen
DPI-Displays oder eigenen include-Dateien die Bootdatei vorab manuell prüfen.
Die Erkennung der Overlay-Zeilen wertet keine Firmware-Bedingungen aus.

Bei Fehlern die letzte Meldung prüfen. Bereits ausgeführte Schritte bleiben
erhalten. Für eine Rücknahme nur neu eingerichtete Dienste mit
`systemctl --user disable --now sonos-display.service` bzw.
`sudo systemctl disable --now sonos-http-api.service` deaktivieren.
Die gesicherte config.txt bei Bedarf nach Prüfung späterer Änderungen
zurückkopieren und neu starten. Paketinstallationen werden nicht zurückgesetzt.

## Manuelle Einrichtung


Vorausgesetzt sind der automatische Desktop-Login mit labwc, Tk über
XWayland auf Display :0, ein Checkout in ~/music-screen-api mit lokaler
sonos_settings.py und eine separat laufende Sonos-HTTP-API.
Alle folgenden Befehle als Desktop-Benutzer ohne sudo ausführen.
Bei einem anderen Display die Environment-Zeile in der installierten Unit anpassen.

## Aktivieren und aktualisieren

Vor dem ersten Start manuell laufende Kopien beenden. Den temporären
Benutzerdienst sonos-display-test.service stoppt systemd beim Wechsel automatisch.
Keinen parallelen Eintrag im Desktop-Autostart anlegen.

```bash
cd ~/music-screen-api &&
git pull --ff-only origin master &&
python3 -m unittest discover -s tests &&
install -Dm644 deploy/sonos-display.service ~/.config/systemd/user/sonos-display.service &&
systemctl --user daemon-reload &&
systemctl --user enable sonos-display.service &&
systemctl --user restart sonos-display.service
```

Der Dienst startet mit dem Benutzermanager. Ist XWayland noch nicht bereit,
startet systemd nach zehn Sekunden erneut. Die Anmeldung per SSH allein
stellt keinen Desktop bereit. Keine Aktivierung von Linger erforderlich.

## Prüfen

```bash
systemctl --user status sonos-display.service --no-pager -l
systemctl --user show sonos-display.service -p NRestarts -p MainPID
tail -30 ~/music-screen-api.log
cat /sys/class/backlight/backlight/brightness
```

Bei Wiedergabe muss das Bild sichtbar sein, bei Pause soll brightness auf 0
wechseln. Nach dem Aufwachen Titel und Sender wechseln. Nach einem Neustart
zuerst ohne SSH testen. Bei wiederholten Fehlern den Dienst stoppen und
DISPLAY, Desktop-Login sowie Zugriffsrechte der Gruppe video prüfen.
Der GPIO-Ersatzpfad wird nur ohne den HyperPixel-Treiber verwendet.
Ein normaler Dienststopp schaltet die Beleuchtung für den Desktop ein.

## Zurück zum manuellen Start

```bash
systemctl --user disable --now sonos-display.service
cd ~/music-screen-api && DISPLAY=:0 python3 go_sonos_highres.py
```

Das deaktiviert nur den Autostart. Für die vorige Softwareversion kann der
vorherige Commit in einem separaten Git-Worktree mit einer privaten Kopie
von sonos_settings.py getestet werden. Die Sonos-HTTP-API bleibt unberührt.

## Start und Unterspannung prüfen

```bash
cd ~/music-screen-api
bash deploy/diagnose.sh
```

Als Desktop-Benutzer aufrufen. Nur die Journalabfrage verwendet sudo.
Die Auswahl aus dem aktuellen Boot zeigt Sekunden seit dem Systemstart.
Vor einem Neustart sichern. Fehlertexte vor dem Teilen auf private Angaben prüfen.
Ein leerer Filtertreffer belegt keine fehlerfreie Stromversorgung.

Bei fehlendem Desktop versucht die Anzeige nach dem ersten Versuch noch
bis zu 15 Mal im Abstand von zwei Sekunden, Tk zu öffnen. Ein erreichbarer
Desktop startet sofort. Andere Fehler und ein dauerhaft fehlender Desktop
gehen an systemd. NRestarts zählt automatische Dienstneustarts, keine
internen Tk-Versuche. Zeitliche Nähe zu Unterspannung beweist keine Ursache.

## Optionaler Energiesparmodus

[CPU-Limit beim Booten, optionale Dienste und Rücknahme](ECO.md)

## Optionale WLAN-Wiederverbindung

[Prüfdienst, Test und Rücknahme](WLAN.md)

## Standby bei Ausfall der Sonos-API

Bei bis zu fünf aufeinanderfolgenden fehlgeschlagenen Statusabfragen
bleibt das letzte Bild sichtbar. Beim sechsten Fehler schaltet die Anzeige
die Hintergrundbeleuchtung ab. Die Wartezeiten von 1, 2, 4, 8 und 8 Sekunden
ergeben mindestens 23 Sekunden ab dem ersten Fehler. Zeit für Anfragen und
die Abfrageschleife kommt hinzu. Das ist kein fester Timer.

Die Anwendung fragt weiter ab. Ein gültiger Status setzt den Zähler zurück.
Bei PLAYING erscheint auch derselbe Titel wieder, bei Pause oder Stopp
bleibt die Anzeige dunkel. Im Protokoll steht beim Abschalten einmal
„Display standby after 6 failed Sonos polls“. Die Wiedergabe am Lautsprecher
wird dabei nicht gesteuert.

## Optionale lokale Webhooks

Für die lokale node-sonos-http-api unter ~/node-sonos-http-api mit HTTP
auf 127.0.0.1:5005. Ein Update allein ändert die Einstellungen nicht.
Der Helfer setzt in der privaten settings.json ausschließlich den Schlüssel
webhook auf http://127.0.0.1:8080/ und formatiert JSON neu (Dateimodus 0600).
Abweichende Ziele werden nicht überschrieben. Vorher sichern. Als
Desktop-Benutzer starten. Die erste Zeile nach dem Verzeichniswechsel
zeigt die aktuelle Konfiguration. Die API beim Einschalten zuletzt starten.

```bash
cd ~/music-screen-api &&
python3 deploy/webhook.py &&
systemctl --user restart sonos-display.service &&
python3 deploy/webhook.py --apply &&
sudo systemctl restart sonos-http-api.service
```

Nach dem Start im überwachten Raum die Wiedergabe wechseln und prüfen:

```bash
curl -fsS http://127.0.0.1:8080/status | jq '{room,status,webhook_active,webhook_count,poll_count,poll_interval_s,webhook_miss_count}'
```

webhook_count zählt gültige transport-state-Ereignisse für den eingestellten
Raum, poll_count zählt Abfrageversuche seit dem Start der Anzeige.
Konfiguriert und aktiv sind unterschiedliche Zustände. Bis zum ersten
gültigen Ereignis und nach einem Raumwechsel wird sekündlich abgefragt.
Danach bleibt der Webhook-Modus auch bei langen Pausen aktiv. Das Feld
webhook_active zeigt den Betriebsmodus und bestätigt keine dauerhafte Verbindung.

| Zustand | poll_interval_s |
| --- | ---: |
| Noch kein passender Webhook oder Rückfall | 1 |
| Wiedergabe mit Webhook | 10 |
| Pause oder Stopp mit Webhook | 30 |
| API-Fehler mit gestaffelten Wiederholungen | null |

Die Zeit läuft ab der letzten Abfrage oder passenden Meldung. Webhooks
werden sofort verarbeitet. Bei ausbleibendem Webhook kann ein Start aus
dem Standby bis zur nächsten Kontrolle rund 30 Sekunden, eine Pause oder
ein Titelwechsel rund 10 Sekunden zuzüglich Verarbeitung dauern. Ein
durch die Kontrolle erkannter Status- oder Titelwechsel wird sofort
übernommen. webhook_miss_count zählt diese Abweichungen, keine nachweislich
verlorenen Netzwerkpakete. Bis zur nächsten gültigen Meldung läuft dann
wieder das sekündliche Polling. Fortschritt, Lautstärke, Cover-URL und
Warteschlange allein lösen keinen Rückfall aus. Bei API-Fehlern gilt die
bisherige Wiederholungslogik ab der ersten fehlgeschlagenen Abfrage.

Für einen Vergleich die Differenz der Zähler über dieselbe Zeit bei
vergleichbarer Wiedergabe bestimmen. Die Zähler messen keine Leistung in Watt.

Rücknahme für genau dieses lokale Ziel (auch wenn es vorher schon gesetzt war):

```bash
cd ~/music-screen-api &&
python3 deploy/webhook.py --disable &&
sudo systemctl restart sonos-http-api.service &&
systemctl --user restart sonos-display.service
```
