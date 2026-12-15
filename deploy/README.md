# Sonos Display unter Raspberry Pi OS Trixie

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
