# Roadmap des Sonos-Displays

Stand 16.12.2026 · [Betriebsstand und Messungen](HANDOVER.md) · [Arbeitsweise](AGENTS.md)

## Nächste Schritte in Reihenfolge

1. **Läuft · Stabilität im Alltag.** Kurzes Kabel an der Busch-Jaeger-Steckdose belassen. Nach 24 und 48 Stunden die [Kontrolle am Pi](HANDOVER.md) durchführen. Ziel sind durchgehende Laufzeit, keine gemeldete Unterspannung, keine ungeklärten Neustarts sowie zuverlässige Cover, Pause und Wiederaufnahme. Abweichungen zuerst untersuchen.
2. **Offen · Abschlussreview.** Seit dem ersten Claude-Review wurden B1–B5 in #16–20 und weitere Punkte in #24 bearbeitet. [Review-Auftrag](deploy/PR24.md) um #25 und die Alltagsergebnisse ergänzen. Besonders die Wiederholung bei langen Webhook-Intervallen, abgebrochene Downloads und unvollständige Kernelprotokolle prüfen. Ergebnisse mit Beleg und Entscheidung dokumentieren.
3. **Offen · Sicherung aktualisieren.** [Backup-Verfahren](deploy/BACKUP.md) auf dem separaten Sicherungshost anwenden. Profil, lokale Einstellungen, Dienste, Webhook und LED-Regel mit dem Zielsystem abgleichen. Prüfsummen, Wiederherstellungsprobe, enthaltenen Commit und verbleibende manuelle Schritte festhalten.
4. **In Vorbereitung · Erster Fork-Release.** Der [Changelog mit Release Notes](CHANGELOG.md) beschreibt `v1.0.0-rc.1` einschließlich Update und Rückweg. Den Kandidaten als Vorabversion kennzeichnen. Nach Alltagstest, Abschlussreview und Sicherungsprobe über die stabile Version `v1.0.0` entscheiden.

## Ideen ohne Umsetzungsauftrag

- Bei Bedarf den tatsächlichen Verbrauch mit gleicher Messmethode in Standby und Wiedergabe erfassen. CPU-Takt und Unterspannungszähler reichen dafür nicht.
- Ein möglicher Nachfolger wäre ein flacher ESP32-P4 mit quadratischem 720×720-IPS-Display, lokaler Sonos-Anbindung und LVGL. Vor einer Entscheidung Coverlatenz, Speicher, WLAN, Wartbarkeit und Standby erproben. Farb-E-Ink bleibt wegen der langsamen Bildwechsel eine Alternative für selten wechselnde Inhalte. Keine Beschaffung oder Portierung geplant.

## Bisherige Arbeit im Fork

Die Links führen zu den jeweiligen Änderungen. Den Praxistest am Gerät separat in der Übergabe nachführen.

### Cover, Radio, Autostart und Lesbarkeit

- [#1](https://github.com/fischmal/music-screen-api/pull/1) Cover bei eingeblendetem Text nur einmal skalieren
- [#2](https://github.com/fischmal/music-screen-api/pull/2) Cover vollständig prüfen und bei Titelwechseln wiederverwenden
- [#3](https://github.com/fischmal/music-screen-api/pull/3) Radio: vollständige Senderlogos aus Sonos-Favoriten laden und lokal speichern
- [#4](https://github.com/fischmal/music-screen-api/pull/4) HyperPixel über den Kernel steuern und Display per systemd automatisch starten
- [#5](https://github.com/fischmal/music-screen-api/pull/5) Künstler und Album auf dem HyperPixel größer und lesbarer anzeigen
- [#6](https://github.com/fischmal/music-screen-api/pull/6) Interpret und Album visuell trennen und unteren Rand vergrößern

### Startverhalten, Installation, Backup und Geschwindigkeit

- [#7](https://github.com/fischmal/music-screen-api/pull/7) Beim Start auf den Desktop warten und Unterspannung im Bootprotokoll prüfen
- [#8](https://github.com/fischmal/music-screen-api/pull/8) Sonos-Status bei verzögertem API-Start schneller erneut abrufen
- [#9](https://github.com/fischmal/music-screen-api/pull/9) Sonos-Display auf Raspberry Pi OS Trixie automatisiert einrichten und prüfen
- [#10](https://github.com/fischmal/music-screen-api/pull/10) Trixie-Backup über SSH mit automatischer Wiederherstellungsprobe
- [#11](https://github.com/fischmal/music-screen-api/pull/11) Coverwechsel optional direkt auf dem Raspberry Pi messen
- [#12](https://github.com/fischmal/music-screen-api/pull/12) Spotify-Cover lokal zwischenspeichern und den nächsten Titel vorladen

### Energiesparprofil und Desktop

- [#13](https://github.com/fischmal/music-screen-api/pull/13) Optionalen Energiesparmodus für den Pi 3 A+ beim Systemstart einrichten
- [#14](https://github.com/fischmal/music-screen-api/pull/14) Mauszeiger beim Öffnen des Sonos-Fensters ausblenden und Autostarts ergänzen
- [#15](https://github.com/fischmal/music-screen-api/pull/15) Lokale Audiodienste optional pausieren und vorab ohne Neustart testen

### Erstes Review und Robustheit

- [#16](https://github.com/fischmal/music-screen-api/pull/16) Sonos-Steuerung auf den Pi beschränken und Raumnamen prüfen (B2)
- [#17](https://github.com/fischmal/music-screen-api/pull/17) Display bei anhaltendem Sonos-API-Ausfall in Standby versetzen (B1)
- [#18](https://github.com/fischmal/music-screen-api/pull/18) Trixie-Backup um Eco-, Kiosk- und Audio-Profile erweitern (B3)
- [#19](https://github.com/fischmal/music-screen-api/pull/19) Speicherbedarf von Musikcovern und Senderlogos begrenzen (B4)
- [#20](https://github.com/fischmal/music-screen-api/pull/20) Gleichzeitige Anzeigeupdates koordinieren und verspätete Cover verwerfen (B5)

### Webhooks, LED, Coverfehler und Kabeltest

- [#21](https://github.com/fischmal/music-screen-api/pull/21) Lokale Sonos-Webhooks einrichten und tatsächliche Abfragen zählen
- [#22](https://github.com/fischmal/music-screen-api/pull/22) Rote PWR-LED im bestehenden Eco-Profil ausschalten und Webhook-Status klar anzeigen
- [#23](https://github.com/fischmal/music-screen-api/pull/23) Webhook-Modus bei langen Pausen beibehalten und verpasste Wechsel erkennen
- [#24](https://github.com/fischmal/music-screen-api/pull/24) Cover erneut laden, Standby bei Fehlern erhalten und USB-Kabel vergleichen
- [#25](https://github.com/fischmal/music-screen-api/pull/25) Kabeltest bei fehlendem Journalstart mit dmesg fortsetzen
