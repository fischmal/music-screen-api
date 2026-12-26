# Changelog · Sonos-Display

## v1.1.0 · Radiosender aus Home Assistant

- **Radiosender aus Home Assistant.** Beim Start über Radio Browser in Home Assistant erhält Sonos nur die Stream-Adresse. Das Display ermittelt Name und Logo jetzt selbst über Radio Browser und ersatzweise den Sendernamen aus dem Stream. Ergebnisse liegen in `~/.cache/music-screen-api/stations.json`. Sonos-Favoriten bleiben unverändert. Adressen im Heimnetz werden nicht abgefragt.
- **Radiotitel.** Dateinamen des Streams wie `egofm.mp3?…` erscheinen nicht mehr als Titel. Technische Zusätze wie „MP3 128k“ entfallen im Sendernamen.

### Betrieb und Update

Das Display fragt Home Assistant nicht ab. Radio Browser wird nur bei Sendern ohne Namen genutzt und darf ausfallen. Logos hängen von der Qualität bei Radio Browser ab, SVG und ICO werden nicht angezeigt. Nach Veröffentlichung bei sauberem Arbeitsbaum im Projektordner ausführen.

```bash
git fetch origin tag v1.1.0 &&
git switch --detach v1.1.0 &&
python3 deploy/install.py --check &&
systemctl --user restart sonos-display.service &&
python3 deploy/install.py --verify
```

Für den Rückweg `git switch --detach v1.0.0` wählen und den Anzeigedienst erneut starten.

## v1.0.0 · Sonos-Display für Raspberry Pi OS Trixie

Das Display zeigt Musikcover, Senderlogos und Titel auf dem HyperPixel an. Lokale Sonos-Webhooks lösen die Anzeige aus. Kontrollabfragen erkennen verpasste Wechsel. Bei längeren API-Ausfällen geht das Display in Standby und kehrt nach der Erholung selbstständig zurück.

### Seit v1.0.0-rc.1

- Bei bekanntem Radiosender weicht ein technischer Platzhalter wie `ZPSTREAM` dem Sendernamen. Echte Titel bleiben sichtbar. Der Wechsel zwischen Sendern und der Start von egoFM wurden auf dem Pi bestätigt.
- Die optionale [Archivprüfung](deploy/BACKUP.md) mit `--require-release-profile` prüft zusätzlich Webhook, lokale API, 800-MHz-Limit und LED-Regel.
- Bei einer Spannungsnormalisierung ohne protokollierten Beginn versucht die Diagnose eine zweite Quelle. Bleiben beide unvollständig, entfällt die Messung.

### Betrieb und Update

Bei beschädigten Radio-Bildern kann weiterhin eine Warnung erscheinen. Ein bereits geladenes Senderlogo bleibt dabei sichtbar. Der Dienst muss dafür nicht neu gestartet werden.

Auf dem Stand [2088431](https://github.com/fischmal/music-screen-api/commit/20884310cf0865776e12c32e2634c5b952aae520) ist der Anwendungscode bereits aktuell. Für ältere Trixie-Installationen zuerst lokale Einstellungen sichern und den bisherigen Commit mit `git rev-parse HEAD` festhalten. Nach Veröffentlichung bei sauberem Arbeitsbaum im Projektordner ausführen.

```bash
git fetch origin tag v1.0.0 &&
git switch --detach v1.0.0 &&
python3 deploy/install.py --check &&
systemctl --user restart sonos-display.service &&
python3 deploy/install.py --verify
```

Danach Senderwechsel, Pause und Aufwachen prüfen. Für den Rückweg den zuvor gesicherten Commit mit `git switch --detach <Commit>` wählen und den Anzeigedienst erneut starten. Für weitere Updates auf dem Hauptzweig mit `git switch master` zurückkehren. [Einrichtung und Betrieb](deploy/README.md)

## v1.0.0-rc.1 · Erster Release-Kandidat

Das Sonos-Display startet auf dem Raspberry Pi 3 A+ mit dem Desktop und zeigt auf dem quadratischen HyperPixel Cover, Interpret und Album an. Für den laufenden Betrieb genügen der Pi mit lokaler Sonos-API und das erreichbare Sonos-System. Home Assistant und der Sicherungshost dürfen ausgeschaltet bleiben.

### Änderungen im Fork

- **Musik und Radio** (#1–3, #12, #19–20, #24). Spotify-Cover werden zwischengespeichert und für den nächsten Titel vorgeladen. Die Anzeige verwirft beschädigte Bilder und verspätete Ergebnisse. Senderlogos stammen aus den Sonos-Favoriten und bleiben bei wechselnden Radiotiteln erhalten.
- **Anzeige und Standby** (#4–8, #17). Interpret und Album sind größer und klar getrennt. Beim Start wartet der Dienst auf den Desktop. Fällt die lokale API länger aus, geht das Display in Standby und nimmt den Betrieb nach der Erholung automatisch wieder auf.
- **Lokale Steuerung** (#16, #21–23). Webhooks melden Änderungen direkt. Regelmäßige Kontrollabfragen erkennen verpasste Wechsel. Die Referenzinstallation bindet API und Webhook an die Loopback-Adresse. Externe Clients können diese Dienste damit nicht direkt erreichen.
- **Einrichtung und Diagnose** (#9–11, #13–15, #18, #22, #24–25). Für Trixie gibt es Installationsprüfungen, SSH-Backup mit Wiederherstellungsprobe, optionale Energie- und Desktop-Profile sowie Messungen für Coverwechsel und Unterspannung. Fehlt der Bootbeginn im Journal, prüft der Kabeltest auch den Kernelringpuffer.

[Alle Änderungen und PRs](https://github.com/fischmal/music-screen-api/blob/76483f0a9f4515b3a5dff1e6c4e823906c93b41e/ROADMAP.md) · [Betriebsstand aus #26](https://github.com/fischmal/music-screen-api/blob/76483f0a9f4515b3a5dff1e6c4e823906c93b41e/HANDOVER.md)

### Update und Rückkehr

Wer bereits #25 oder #26 einsetzt, kann die Anzeige weiterlaufen lassen. Seit #25 hat sich nur die Dokumentation geändert. Während des Alltagstests den Pi weiterlaufen lassen und vor einem Wechsel die Messwerte sichern.

Für eine bestehende Trixie-Installation mit systemd zuerst den bisherigen Commit mit `git rev-parse HEAD` festhalten, lokale Änderungen prüfen und eine [Sicherung](https://github.com/fischmal/music-screen-api/blob/76483f0a9f4515b3a5dff1e6c4e823906c93b41e/deploy/BACKUP.md) anlegen. Bei sauberem Arbeitsbaum und veröffentlichtem Tag im Projektverzeichnis ausführen.

```bash
git fetch origin tag v1.0.0-rc.1 &&
git switch --detach v1.0.0-rc.1 &&
python3 deploy/install.py --check &&
systemctl --user restart sonos-display.service &&
python3 deploy/install.py --verify
```

Danach Musik, Radio, Pause und Wiederaufnahme prüfen. Bei Problemen mit `git switch --detach <vorheriger-Commit>` zum gesicherten Stand wechseln und den Anzeigedienst erneut starten. Für spätere Updates auf dem Hauptzweig mit `git switch master` zurückwechseln. Änderungen an Systemdiensten, Profilen und lokalen Einstellungen bei Bedarf separat aus der Sicherung zurückspielen. Für eine [Neuinstallation](https://github.com/fischmal/music-screen-api/blob/76483f0a9f4515b3a5dff1e6c4e823906c93b41e/deploy/README.md) gelten die vollständigen Einrichtungsschritte.

### Offene Punkte zum Zeitpunkt des Release-Kandidaten

Die Auswertung nach 24 und 48 Stunden, das Abschlussreview und die erneute Sicherungsprobe einschließlich Webhook und LED-Regel stehen aus. Die kurzen Startmessungen erlauben noch keine Aussage zur Stromversorgung im Dauerbetrieb.
