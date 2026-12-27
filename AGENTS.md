# Arbeitsanleitung für fischmal/music-screen-api

Gilt für den gesamten Fork. Ziel ist ein eigenständig laufendes Sonos-Display mit gut lesbaren Metadaten und zuverlässigem Standby. Die bestehende Installation hat Vorrang.

## Einstieg ohne Chatverlauf

1. Lies [Übergabe](HANDOVER.md) und [Roadmap](ROADMAP.md). Prüfe anschließend den aktuellen Stand von `master`, offene PRs, CI und lokale Änderungen. Bei Abweichungen zwischen GitHub und Pi beide Stände getrennt benennen.
2. Kläre aus der aktuellen Anfrage, welcher Schritt gewünscht ist. Bei „weiter“ den ersten offenen Punkt prüfen. Bei „#N starten“ zuerst prüfen, ob Nummer und Thema bereits vergeben sind. GitHub vergibt die Nummer.
3. Nutze [Betrieb](deploy/README.md), [Eco](deploy/ECO.md), [WLAN](deploy/WLAN.md), [Performance](deploy/PERFORMANCE.md) und [Backup](deploy/BACKUP.md) für die genauen Verfahren. Die ältere Haupt-README beschreibt auch andere Geräte und Startarten.

## Architektur und bewusste Entscheidungen

- Die lokale Node-Sonos-API läuft als Systemdienst auf Port 5005. Der Python-Benutzerdienst verarbeitet Webhooks auf Port 8080 und prüft den Zustand zusätzlich per Polling. Beide bleiben in dieser Installation an Loopback gebunden. Der Backup-Host und Home Assistant dürfen für die Anzeige ausfallen. Home Assistant kann Radiosender starten, das Display fragt es aber nicht ab.
- `go_sonos_highres.py` koordiniert Start, Anzeige und asynchrone Arbeit. `sonos_user_data.py` und `webhook_handler.py` verwalten Status und Ereignisse. Veraltete Ergebnisse dürfen einen neueren Titel nicht überschreiben. API-Ausfälle müssen sich ohne manuellen Eingriff erholen.
- `music_covers.py` und `radio_logos.py` trennen Musik und Radio. Cover anhand der Quelle zuordnen. Defekte Bilder verwerfen. Ein Wechsel der Radiometadaten allein soll keinen erneuten Logoabruf erzwingen. Cache und Speicher begrenzen.
- `radio_stations.py` erkennt Radiosender, die ohne Namen bei Sonos ankommen, etwa aus der Radiosuche in Home Assistant. Dort liegt nur die Stream-Adresse vor. Reihenfolge: Name von Sonos, lokaler Zwischenspeicher, Radio Browser, Name aus dem Stream (`icy-name`), sonst „Radio“. Sonos-Favoriten behalten Vorrang und lösen keine Abfrage aus. Die Suche läuft im Hintergrund und darf die Anzeige nicht blockieren. Radio Browser ist ein externer Dienst und darf ausfallen. Adressen im Heimnetz oder mit Zugangsdaten nie dorthin senden und Logos nur von öffentlichen Adressen laden.
- `display_controller.py`, `text_layout.py` und `hyperpixel_backlight.py` betreffen Tk, Text und Beleuchtung. Interpret aus der Entfernung lesbar halten, Gastnamen sinnvoll umbrechen und Album auch bei identischem Titel behalten. Auf dem Zielgerät sysfs als normaler Benutzer verwenden.
- `deploy/wlan-check.sh` ist ein optionaler, von der Anzeige unabhängiger Systemdienst mit Rootrechten. Er läuft als Kopie unter `/usr/local/sbin`, baut nur das WLAN neu auf und startet den Pi nie neu. Änderungen wirken erst nach `deploy/wlan.py --apply`. Einträge im Normalbetrieb vermeiden, das Journal liegt auf der SD-Karte.
- Konfiguration, Zugangsdaten, Rohprotokolle, private Netzwerkdaten und Archive lokal halten. Nur die Vorlage für Einstellungen versionieren. Bestehende Profile und Rücknahmeoptionen bei Änderungen erhalten.

## Änderungen und Abschluss

- Deutsch und direkt kommunizieren. Kleine thematische Branches vom aktuellen `master` im Fork. PR mit Zweck, Tests, offenen Risiken und bei Betriebsänderungen Rückweg vorbereiten. Merge und Veröffentlichung nur auf entsprechenden Auftrag.
- Im Projektordner `python3 -m unittest discover -s tests -v` ausführen. Für die Layoutprüfung wie in [CI](.github/workflows/cover-tests.yml) zusätzlich `SONOS_TEST_TK=1 xvfb-run -a -s "-screen 0 720x720x24" python3 -m unittest discover -s tests -v` verwenden. Übersprungene Tests nennen. Bei Fehlern Ursache prüfen und erneut testen.
- Prüfe GitHub Actions nach dem Push. Unterscheide lokalen Test, CI, Merge, Installation und Beobachtung am Gerät. Für PuTTY kopierbare Befehle mit Rechner und Verzeichniswechsel angeben. Neustarts oder Profilwechsel vom Diagnoseblock trennen.
- Für externe Reviews einen Markdown-Auftrag mit Vergleichsbasis, Prüffällen und bekannten Grenzen bereitstellen. Rückmeldungen anhand von Code und Tests prüfen. Nur tatsächlich vorliegende Ergebnisse als geprüft ausweisen.
- Im selben PR bei geänderten Prioritäten die Roadmap ergänzen und bei neuem Betriebswissen die Übergabe aktualisieren. Datum, getesteten Stand, Beleg, offene Frage und nächsten konkreten Schritt festhalten. Arbeitsregeln nur bei langfristigen Änderungen anpassen.
