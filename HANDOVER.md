# Übergabe für den nächsten Chat

Stand 27.12.2026 · [#30](https://github.com/fischmal/music-screen-api/pull/30) · Pi auf 087e9e2 (v1.1.0)

## Ausfall am 27.12.2026

**Beobachtung.** Morgens war das Display dunkel und der Pi weder per SSH noch im Netzwerk erreichbar. Behoben durch Trennen und Wiederanlegen der Stromversorgung um etwa 11:09 Uhr MEZ. Ursache offen. Der Anzeigecode auf dem Pi ist v1.1.0 (letzter gemeldeter Stand, heute nicht erneut abgefragt).

**Belegt**

- Der Router meldet um 06:12:06 Uhr die Abmeldung des Pi vom 5-GHz-WLAN, um 06:17:00 Uhr meldet ihn auch der Repeater ab.
- Das Journal lag nur im Arbeitsspeicher. Meldungen vor dem Neustart sind verloren. Seit 27.12. um etwa 11:26 Uhr speichert der Pi dauerhaft, begrenzt auf 50 MB (`/etc/systemd/journald.conf.d/99-behalten.conf`).
- WLAN-Stromsparen war nach dem Neustart aktiv (`Power save: on`). Nach 201 s meldete der Treiber `brcmf_p2p_send_action_frame: Unknown Frame: category 0xa, action 0x8`.
- Alle Stromsparmaßnahmen sind aktiv. CPU-Dienst erfolgreich mit 800 MHz, Bluetooth-Dienst inaktiv, `pcmanfm-pi` und `wf-panel-pi` auskommentiert und nicht gestartet, sechs Audioeinheiten inaktiv, PWR-LED aus. 45,1 °C, 220 MiB verfügbar, beide Dienste ohne automatischen Neustart.
- Beide heutigen Starts zeigen Unterspannung, jeweils nur in der ersten Minute:

| Start am 27.12. | Beginn bis Ende in Sekunden seit Start | Summe |
|---|---|---:|
| 1, nach Stromtrennung, laut Marcel vielleicht bei laufender Musik | 16,55–18,63 · 22,80–39,44 · 41,51–58,15 | 35,35 s |
| 2, Neustart, Pause vorgesehen, aber nicht ausdrücklich bestätigt | 17,43–29,91 · 31,99–36,15 · 42,39–54,87 | 29,12 s |

Zum Vergleich hatte das kurze Kabel im Dezember an beiden Netzteilen null Ereignisse, das lange am Anker 14,56 s. Ob der Pi heute noch am kurzen Kabel an der Busch-Jaeger-Steckdose hing, ist nicht bestätigt. Alle Dauern sind ungefähr Vielfache von 2,08 s. Vermutlich fragt der Kernel nur in diesem Abstand ab, kürzere Einbrüche können fehlen.

**Einordnung**

- *Wahrscheinlich lief der Pi nach dem WLAN-Verlust weiter.* Ohne Echtzeituhr begann seine Uhr beim Start bei etwa 11:05:41 und sprang nach dem Zeitabgleich um rund vier Minuten vor. Das passt zu einem kurz vor dem Trennen gespeicherten Zeitpunkt. Voraussetzung ist, dass es nur eine Stromtrennung gab. Das dunkle Display passt dann zum Standby ohne erreichbare Lautsprecher.
- *Ein gescheiterter Wechsel im Mesh ist plausibel, aber nicht belegt.* Dafür sprechen die beiden Abmeldungen und die Treibermeldung, die zu einer Wechselaufforderung des Access Points passt.
- *Fehlende Stromsparmaßnahmen, Anzeigecode und Musik erklären den ersten Einbruch nicht.* Er beginnt nach 16,55 s, der CPU-Dienst startet nach 20,96 s, der Anzeigedienst nach 33,51 s. Bei späteren Einbrüchen kann Last beitragen.
- *Ob die Unterspannung den WLAN-Verlust ausgelöst hat, ist offen.* Für die Zeit um 06:12 Uhr gibt es keine Spannungsdaten.

**Nächster Schritt.** Jeweils nur eine Änderung vornehmen.

1. Klären, ob Kabel und Netzteil seit der Dezembermessung unverändert sind und ob Start 2 bei pausierter Musik lief.
2. Mit `sudo poweroff` herunterfahren, dasselbe kurze Kabel an das Anker-Netzteil stecken, Musik pausiert lassen. Zwei Minuten nach dem Start `sudo dmesg | grep -i voltage` und `vcgencmd get_throttled` ablesen. Bleiben die Einbrüche, ein anderes kurzes Kabel und die Steckverbindung prüfen.
3. Danach WLAN-Stromsparen abschalten. Vorgeschlagen, eine Umsetzung ist nicht gemeldet. Es kostet etwas mehr Strom. Zuerst mit `sudo iw dev wlan0 get power_save` den Stand prüfen, dann:

   ```bash
   printf '[connection]\nwifi.powersave=2\n' | sudo tee /etc/NetworkManager/conf.d/99-wlan-stromsparen-aus.conf
   sudo iw dev wlan0 set power_save off
   ```

   Rückweg: Datei löschen und neu starten.
4. Beim nächsten Ausfall zuerst Uhrzeit und Routerereignisse notieren, nach dem Neustart `sudo journalctl -b -1 -n 200 --no-pager` sichern.

**Fragen an ChatGPT mit dem älteren Chatverlauf**

- Welche Maßnahmen gegen Unterspannung wurden besprochen oder eingerichtet, stehen aber nicht in [ECO.md](deploy/ECO.md)? Insbesondere `config.txt`, WLAN, Displayhelligkeit und Startreihenfolge.
- Traten bei früheren Starts mit kurzem Kabel weitere Einbrüche auf, die nicht in der Tabelle unter „Stromversorgung“ stehen?
- Wurden WLAN-Abbrüche oder Mesh-Wechsel schon einmal beobachtet?

## Frühere Ablesungen

**Ablesung am 19.12. um 15:56 Uhr MEZ.** Nach 73 h 48 min Systemlaufzeit zeigt dmesg weiterhin nur das unten beschriebene Ereignis von 4,16 s. Keine weitere Unterspannung protokolliert. Temperatur 45,1 °C, 214 MiB verfügbar, 54 MiB Swap belegt. Bei erneuten Ereignissen mit demselben Kabel am Anker gegenprüfen.

Der neue Code lief erst am Ende der Messperiode. Zwei Dienststarts um 15:49 und 15:50 Uhr zeigen 2088431. Beide erreichten das Display im ersten Versuch. Der letzte Start setzte die Zähler zurück. Bei Wiedergabe war der Webhook aktiv, eine Meldung und keine erkannte Abweichung bei 138 Abfragen. Das Intervall beträgt bei Wiedergabe 10 s, in Pause 30 s. Senderwechsel und egoFM ohne Platzhalter bestätigt. Nach dem Start wurde das Logo aus dem Cache angezeigt. Die Warnung über abgeschnittene Bilddaten folgte erst beim Hintergrundabruf. Bei korrekter Anzeige den Cache beibehalten.

**Zwischenstand am 18.12. um 08:12 Uhr MEZ.** Pi auf 0aa0f22, seit 151442,86 s (42 h 04 min) mit kurzem Kabel an der Busch-Jaeger-Steckdose. Der RC 7f2fd96 ergänzt gegenüber dem Pi nur Dokumentation. Kein separater 24-Stunden-Messpunkt gemeldet.

- Ein Ereignis in dmesg von Sekunde 691,927 bis 696,087 (4,16 s), außerhalb des 180-s-Startfensters. Bis zur Ablesung keine weiteren Meldungen. get_throttled 0x50000, Temperatur 42,9 °C. Damit ist das Ziel eines durchgehend unterspannungsfreien Laufs verfehlt. Ursache offen.
- Beide Dienste aktiv, jeweils NRestarts 0. Bei pausierter Wiedergabe Webhook aktiv mit 139 Ereignissen, 5581 Abfragen, 30 s Kontrollintervall und vier erkannten Abweichungen. Die Zähler belegen keine vier dauerhaft verlorenen Ereignisse. Verfügbarer RAM 199 MiB, Swap belegt 37 MiB.

**Nachtrag 08:15 Uhr.** Nach 151627 s unverändert ein Spannungsereignis, beide Dienste aktiv ohne gezählten Neustart, vier Abweichungen bei 5588 Abfragen. Cover und Radiosender wechseln laut Sichtprüfung schnell. Beim Start von egoFM erscheint kurz eine Angabe ähnlich „ZPSTREAM“. Der genaue Text ist offen. Der Filter war zu diesem Zeitpunkt noch nicht aktiv.

## Radiosender aus Home Assistant

**Gerätetest am 26.12.2026 mit 269a984.** Update ohne Fehler, beide Dienste aktiv. Deutschlandfunk, BR 3, egoFM Bayern und ein weiterer Sender aus der Suche zeigen das passende Logo, bei laufender Musik auch Titel und Interpret. Zwei Textfehler fielen auf: der Dateiname des Streams als Titel bei egoFM und „MP3 128k“ im Namen von Deutschlandfunk. Beide sind mit 3443cc2 behoben. Der Nachtest am selben Abend zeigt „Deutschlandfunk“ und „egoFM Bayern“ mit sauberen Titeln. egoFM als Sonos-Favorit erscheint unverändert. „egoFM Bayern“ heißt der Eintrag bei Radio Browser so und bleibt bewusst stehen.

Auslöser war Deutschlandfunk aus der Radiosuche. `/status` zeigte `station: Radio`, leeres `image_uri` und nur `x-rincon-mp3radio://…` als Adresse. `radio_stations.py` ermittelt daraus Name und Logo. Radio Browser findet per `byurl` nur die eingetragene Adresse, Home Assistant spielt aber die aufgelöste. Dann hilft der Name aus dem Stream (`icy-name`) mit Abgleich beider Adressen.

Erkennung ohne Eingriff in den laufenden Dienst prüfen:

```bash
python3 radio_stations.py 'x-rincon-mp3radio://st01.sslstream.dlf.de/dlf/01/128/mp3/stream.mp3?aggregator=web'
```

Unbekannte Sender erscheinen weiter als „Radio“ und werden nach einer Stunde erneut gesucht. SVG- und ICO-Logos werden nicht unterstützt. Offen ist die Trefferquote bei weiteren Sendern.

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

## Kontrolle auf dem Pi

Die Befehle lesen nur den Zustand. Vor dem Teilen private Werte entfernen.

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

**Sicherung am 26.12.2026 um 21:50 Uhr MEZ** nach dem Wechsel auf v1.1.0. SHA256, gzip und Wiederherstellungsprobe von 37 Pflichtdateien sowie das Release-Profil mit Webhook, 800 MHz und LED-Regel bestanden. Archiv `trixie-2026-12-26_21-50-55-t0weaa60`. Der enthaltene Commit wurde nicht gesondert gemeldet. Der erste Versuch brach ab, weil der Sicherungshost den Pi unter dem verwendeten Namen nicht kannte. Nach Hinterlegen des Hostschlüssels lief die Sicherung durch.

Seit dem 27.12. ist `/etc/systemd/journald.conf.d/99-behalten.conf` hinzugekommen. Sie steht nicht in der Dateiliste von `deploy/backup.py` und wird nicht gesichert. Bei einer Neueinrichtung den Inhalt neu anlegen (`[Journal]`, `Storage=persistent`, `SystemMaxUse=50M`). Eine neue Sicherung ist erst nach Änderungen am Pi nötig. Ein Entpacktest belegt noch keine vollständige Neuinstallation. Weitere Schritte in der [Roadmap](ROADMAP.md).

Für den nächsten Eintrag genügen Datum, Commit auf dem Pi, Laufzeit, Profil, Beobachtung, offene Abweichung und Folgeschritt. Den letzten bestätigten Stand bis zu einer neuen Messung beibehalten.
