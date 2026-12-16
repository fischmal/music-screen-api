# Optionales CPU-Limit für den Pi 3 A+ mit Trixie

Die Anzeige läuft weiterhin eigenständig. Der Installer aktiviert kein Profil.
Alle Änderungen gelten ab dem nächsten Boot. Die beiden Profile unterscheiden
sich ausschließlich im CPU-Maximum. eco setzt 1000 MHz, eco-plus 800 MHz.
Die Untergrenze und der Governor bleiben erhalten. Es gibt keinen dauerhaft
laufenden Zusatzprozess. Den Verbrauch in Watt separat messen.

## Erstes Vergleichspaar

Bei gleicher Stromquelle, gleichem Kabel und vergleichbarer Wiedergabe zuerst
den Ausgangszustand dokumentieren. Eine manuelle sysfs-Einstellung seit dem
letzten Start sagt nichts über das Limit während dieses Starts aus.

```bash
cd ~/music-screen-api
bash deploy/diagnose.sh
python3 deploy/eco.py --plan eco-plus
```

Die Vorschau benötigt kein sudo. Für die Aktivierung werden eine Unit und
ein Autostart-Link unter /etc/systemd/system angelegt. Die Unit läuft vor
dem Displaymanager und der lokalen Sonos-API, sobald systemd die Dienste
beim Booten gemeinsam startet. Frühe Firmware- und Kernelphasen sind nicht
abgedeckt. Bei Fehlern darf der Desktop trotzdem starten.

```bash
cd ~/music-screen-api &&
sudo /usr/bin/python3 -I deploy/eco.py --apply eco-plus &&
sudo reboot
```

Nach dem Neustart erneut per SSH verbinden.

```bash
cd ~/music-screen-api
python3 deploy/eco.py
bash deploy/diagnose.sh
```

Erwartet werden scaling_max_freq 800000 und Result=success. Die Zeile
mit 800000 im Bootprotokoll zeigt den überprüften Wert. Zeit und Dauer der
Spannungswarnungen sowie die Reaktionszeit von Radio und Spotify vergleichen.
Auch ein fehlerfreier Boot belegt keine dauerhafte Spannungsstabilität.

## Rücknahme oder Profilwechsel

```bash
cd ~/music-screen-api &&
sudo /usr/bin/python3 -I deploy/eco.py --restore &&
sudo reboot
```

Das entfernt die eigenen Startdateien und stellt eine gegebenenfalls geänderte
labwc-Datei wieder her. Leere Elternverzeichnisse können bleiben. Ein neuer
Boot übernimmt wieder das ursprüngliche Systemverhalten. Bei einem Profilwechsel
nach --restore und vor dem Reboot das neue Profil mit --apply einrichten.
Die Sicherung liegt lokal unter /var/lib/sonos-display-eco/state.json.
Bis zur Rücknahme aufbewahren. Sie ist nicht Teil des Anwendungsbackups.
Bei abweichenden Dateien zuerst die Sicherung mit dem aktuellen Stand
vergleichen. Keine fremden Änderungen automatisch überschreiben.

## Zusätzliche Optionen für einen dedizierten Pi

```bash
python3 deploy/eco.py --plan eco-plus --bluetooth-off --lean-desktop
```

Mit --apply anstelle von --plan werden die angezeigten Änderungen übernommen.
Beide Optionen sind einzeln wählbar und gelten **systemweit**.

* --bluetooth-off überspringt bluetooth.service per systemd-Bedingung.
  Das ist keine Garantie für Stromabschaltung des Funkchips. Bei Bluetooth-
  Tastatur oder -Maus diesen Schalter weglassen.
* --lean-desktop kommentiert nur erkannte eigenständige Startzeilen von
  wf-panel-pi, pcmanfm --desktop und squeekboard in /etc/xdg/labwc/autostart
  aus. Das kann Panel, Desktop-Symbole und Bildschirmtastatur entfernen.
  Benutzerdateien und andere Startmechanismen bleiben bestehen. Ohne Treffer
  erfolgt keine Änderung. Vor dem Anwenden die Vorschau und SSH-Zugang prüfen.
  Bei einer Wiederherstellung aus dem Anwendungsbackup beachten, dass die
  dort enthaltene labwc-Datei bereits angepasst sein kann.

WLAN, SSH, Audio, RPC, Paketupdates, Grafiktreiber und die Sonos-Dienste
bleiben unverändert. Bei Unterspannung die Versorgung einschließlich Kabel
prüfen. Ein Taktlimit ersetzt keine geeignete Stromversorgung.

## Mauszeiger und Bildschirmtastatur

Als Desktop-Benutzer ohne sudo ausführen. Die erste Zeile zeigt die Vorschau.
Für die Bildschirmtastatur optional jeweils --no-keyboard ergänzen.

```bash
python3 deploy/kiosk.py
python3 deploy/kiosk.py --apply
```

Beim nächsten Desktop-Login soll labwc mit HideCursor den Zeiger beim
Öffnen von „Sonos Music Screen“ ausblenden. Vorher und bei Mausbewegungen
kann er sichtbar sein. Die Regel benötigt eine labwc-Version mit HideCursor.
Ohne zusammengeführte Konfiguration übernimmt eine neue Benutzerdatei
die aktuelle Systemvorlage. Spätere Änderungen der Vorlage ggf. nachziehen.
Das optionale Hidden=true gilt nur für den Benutzer. Zum Zurücksetzen
vor dem nächsten Neustart `python3 deploy/kiosk.py --restore` aufrufen.
Die Sicherung liegt unter $XDG_CONFIG_HOME/sonos-display/kiosk.json
(standardmäßig ~/.config/sonos-display/kiosk.json).

Das separate systemweite --lean-desktop erkennt auch pcmanfm-pi.
Bei aktivem Eco-Profil zuerst mit deploy/eco.py --restore zurücksetzen
und danach das gewünschte Profil erneut anwenden. Ein Neustart am Ende genügt.

## Optionales Profil ohne lokales PipeWire

Nur für einen dedizierten Desktop-Benutzer, der weder lokales Audio noch
PipeWire-Kamera oder Bildschirmfreigabe benötigt. Alle Sitzungen dieses
Benutzers sind betroffen. Laufende Streams werden beim Test unterbrochen.
In PuTTY als Desktop-Benutzer ohne sudo ausführen.

```bash
cd ~/music-screen-api
python3 deploy/audio.py
python3 deploy/audio.py --test
```

Der Test stoppt filter-chain, wireplumber, pipewire und pipewire-pulse
sowie beide PipeWire-Sockets. Eigene systemd-Drop-ins unter
$XDG_RUNTIME_DIR/systemd/user verhindern erneute Starts bis zum Neustart
oder Ende der Benutzerlaufzeit. Bestehende Aktivierungen bleiben erhalten.
Zur Kontrolle die Vorschau wiederholen. Alle sechs Einheiten sollten
inactive sein. Sonos-Wiedergabe, Coverwechsel, Standby und Aufwachen prüfen.

Bei erfolgreichem Test übernimmt `python3 deploy/audio.py --apply` das
Profil dauerhaft unter ~/.config/systemd/user (bzw. XDG_CONFIG_HOME).
Danach neu starten und erneut prüfen. Temporäre Regeln verfallen dabei.
Für die Rücknahme beider Varianten:

```bash
cd ~/music-screen-api
python3 deploy/audio.py --restore && sudo reboot
```

Die Rücknahme entfernt nur unveränderte eigene Regeln. Der Neustart
stellt den normalen Autostart wieder her. CPU-Profil, Bluetooth, Kiosk,
Kernel-Audio und die Sonos-Dienste bleiben unverändert. Weniger Prozesse
allein belegen keine Stromersparnis.

## Rote PWR-LED separat schalten

Für ein bereits eingerichtetes Eco-Profil auf dem Pi 3 A+ mit Trixie.
Zuerst den Status lesen, anschließend optional die LED ausschalten.

```bash
cd ~/music-screen-api
python3 deploy/eco.py
sudo /usr/bin/python3 -I deploy/eco.py --power-led off
python3 deploy/eco.py
```

Der Befehl setzt die Helligkeit sofort auf 0 und ergänzt den vorhandenen
CPU-Dienst um einen optionalen Schritt. Bis zum Start des Dienstes kann
die LED beim Booten leuchten. Bei fehlender LED bleibt das CPU-Limit
wirksam. Die ACT-LED, das Backlight und Kernelmeldungen bleiben unverändert.
Die rote LED entfällt als sichtbare Betriebsanzeige. Die Stromversorgung
weiter mit deploy/diagnose.sh kontrollieren.

Nur die LED-Regel entfernen und nach dem Neustart die Systemvorgabe nutzen:

```bash
cd ~/music-screen-api &&
sudo /usr/bin/python3 -I deploy/eco.py --power-led default &&
sudo reboot
```

Kein --restore für diese Einzeländerung erforderlich. Die Sicherung ab
Format 2 erfasst die LED-Zeile in sonos-cpu-limit.service und im zugehörigen
Eco-Zustand. Bei Neueinrichtung nach dem Eco-Profil erneut --power-led off
ausführen, falls die gesicherte Unit /sys/class/leds/PWR/brightness enthält.
