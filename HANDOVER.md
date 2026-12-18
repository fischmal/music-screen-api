# Übergabe für den nächsten Chat

Stand 18.12.2026 · letzter fachlicher Merge [#25](https://github.com/fischmal/music-screen-api/pull/25) · [0aa0f22](https://github.com/fischmal/music-screen-api/commit/0aa0f22937f07c105a4d69453d294b235801c79e)

**Zwischenstand am 18.12. um 08:12 Uhr MEZ.** Pi auf 0aa0f22, seit 151442,86 s (42 h 04 min) mit kurzem Kabel an der Busch-Jaeger-Steckdose. Der RC 7f2fd96 ergänzt gegenüber dem Pi nur Dokumentation. Kein separater 24-Stunden-Messpunkt gemeldet.

- Ein Ereignis in dmesg von Sekunde 691,927 bis 696,087 (4,16 s), außerhalb des 180-s-Startfensters. Bis zur Ablesung keine weiteren Meldungen. get_throttled 0x50000, Temperatur 42,9 °C. Damit ist das Ziel eines durchgehend unterspannungsfreien Laufs verfehlt. Ursache offen.
- Beide Dienste aktiv, jeweils NRestarts 0. Bei pausierter Wiedergabe Webhook aktiv mit 139 Ereignissen, 5581 Abfragen, 30 s Kontrollintervall und vier erkannten Abweichungen. Die Zähler belegen keine vier dauerhaft verlorenen Ereignisse. Verfügbarer RAM 199 MiB, Swap belegt 37 MiB.
- Nach 172800 Sekunden erneut prüfen. Neue Ereignisse anhand der Zeitstempel zählen, da die historischen Bits gesetzt bleiben können. Sichtprüfung von Titelwechsel, Radio und Standby ergänzen. Nach Sicherung der Messwerte bei weiteren Spannungsereignissen mit demselben Kabel am Anker gegenprüfen. Die Archivprobe steht aus.

**Nachtrag 08:15 Uhr.** Nach 151627 s unverändert ein Spannungsereignis, beide Dienste aktiv ohne gezählten Neustart, vier Abweichungen bei 5588 Abfragen. Cover und Radiosender wechseln laut Sichtprüfung schnell. Beim Start von egoFM erscheint kurz eine Angabe ähnlich „ZPSTREAM“. Der genaue Text ist offen. Der Filter in #28 ist auf dem Pi noch nicht aktiv. Nach dem Update egoFM mehrfach starten und prüfen, ob zuerst der Sender und anschließend echte Titeldaten erscheinen. Bei erneutem Auftreten den genauen Text festhalten.

## Referenzinstallation

- Raspberry Pi 3 Model A+, Raspberry Pi OS Trixie 32 Bit, 32-GB-microSD, HyperPixel 4.0 Square 720 × 720, Wayland mit labwc und XWayland. Zuletzt Python 3.13 und Node.js 20. Die Sonos-Wiedergabe erfolgt auf dem Lautsprecher.
- Lokale Sonos-API als `sonos-http-api.service`, Anzeige als `sonos-display.service` in der grafischen Benutzersitzung. SSH darf geschlossen werden. Der frühere Testdienst ist abgelöst.
- CPU 600–800 MHz mit ondemand, reduzierter Desktop, Mauszeiger ausgeblendet, Bluetooth-Dienst gesperrt, sechs dauerhafte Audioregeln, rote PWR-LED aus. LED und Displaybeleuchtung sind unabhängig. Der LED-Zustand ist kein Nachweis für Spannungsqualität.
- Anzeige mit Overlay, Interpret und Album. Webhook im Pausentest aktiv, Kontrollintervall 30 s, keine erkannte Abweichung. Beim simulierten API-Ausfall ging die Anzeige nach sechs Fehlversuchen in Standby und kehrte selbstständig zurück. Diese Beobachtungen stammen aus verschiedenen Entwicklungsständen.

## Stromversorgung

Je Kombination ein gemeldeter Start bei 800 MHz Obergrenze. Auswertung mit [power_test.py](deploy/power_test.py) über dmesg, da die ersten Journaleinträge erst nach rund neun Sekunden vorlagen.

| Versorgung | Ereignisse in 180 s | Dauer | Spätere Ereignisse | Laufzeit bei Messung | get_throttled |
|---|---:|---:|---:|---:|---|
| Anker 35 W, lang | 3 | 14,56 s | 0 | 516 s | 0x50000 |
| Anker 35 W, kurz | 0 | 0 s | 0 | 401 s | 0x0 |
| Busch-Jaeger 20 EUCB2USB-84, kurz | 0 | 0 s | 0 | 339 s | 0x0 |

Das Kabel ist ein plausibler Einflussfaktor. Die Versuche messen weder Watt noch die Ursache des Spannungsabfalls. Das Skript überschreibt pro Kabelbezeichnung die letzte Messung. Vor weiteren Versuchen die JSON-Dateien unter `~/.local/state/music-screen-api/` je Versorgung separat sichern. Der automatische Vergleich verwendet immer die gespeicherte Langkabelreferenz.

## Kontrolle auf dem Pi nach 24 und 48 Stunden

Ab 17. bzw. 18.12.2026 gegen 14:10 Uhr Ortszeit, sofern derselbe Start fortbesteht. Die Befehle lesen nur den Zustand. Vor dem Teilen private Werte entfernen.

```bash
cd ~/music-screen-api || exit 1
git rev-parse --short HEAD
uptime
vcgencmd get_throttled
vcgencmd measure_temp
systemctl --user show sonos-display.service -p ActiveState -p NRestarts -p ExecMainStartTimestamp
systemctl show sonos-http-api.service -p ActiveState -p NRestarts -p ExecMainStartTimestamp
curl -fsS --max-time 5 http://127.0.0.1:8080/status |
  jq '{status,webhook_active,webhook_count,poll_count,poll_interval_s,webhook_miss_count}'
free -h
bash deploy/diagnose.sh
sudo dmesg | grep -Ei 'undervoltage|voltage normalised'
```

Leere Trefferliste nur bei erfolgreichem Zugriff bewerten. Kernelring und Journal können ältere Einträge verlieren. Bei Neustart, Unterspannung oder ungeklärtem Dienstausfall Zeitpunkt und Auslöser dokumentieren. Eine neue durchgehende Messperiode separat beginnen. Bei wiederholten Ereignissen mit demselben kurzen Kabel am Anker gegenprüfen.

Manuell Spotify normal und schnell wechseln, einen langen Interpreten prüfen, egoFM und Fritz aufrufen, pausieren und fortsetzen. Auf vollständige Logos, passendes Cover, dunkles Display in Ruhe und selbstständiges Aufwachen achten. Kurze Startwarnungen zu Desktop und API waren bisher mit anschließender Erholung vereinbar.

## Sicherung und Übergabe

Letzter gemeldeter Backup-Test nach [#18](https://github.com/fischmal/music-screen-api/pull/18) mit Profilprüfung und 36 Pflichtdateien. Spätere Änderungen einschließlich Webhook und LED auf tatsächliche Abdeckung prüfen. Ein Entpacktest belegt noch keine vollständige Neuinstallation. Weitere Schritte in der [Roadmap](ROADMAP.md).

Für den nächsten Eintrag genügen Datum, Commit auf dem Pi, Laufzeit, Profil, Beobachtung, offene Abweichung und Folgeschritt. Den letzten bestätigten Stand bis zu einer neuen Messung beibehalten.
