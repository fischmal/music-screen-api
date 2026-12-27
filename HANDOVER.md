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

Im Dezember blieben die ersten 180 s mit kurzem Kabel an beiden Versorgungen ohne gemeldete Unterspannung. Mit langem Kabel am Anker waren es 14,56 s. Ob der Pi heute noch am kurzen Kabel an der Busch-Jaeger-Steckdose hing, ist nicht bestätigt. Alle Dauern sind ungefähr Vielfache von 2,08 s. Vermutlich fragt der Kernel nur in diesem Abstand ab, kürzere Einbrüche können fehlen.

**Einordnung**

- *Wahrscheinlich lief der Pi nach dem WLAN-Verlust weiter.* Ohne Echtzeituhr begann seine Uhr beim Start bei etwa 11:05:41 und sprang nach dem Zeitabgleich um rund vier Minuten vor. Das passt zu einem kurz vor dem Trennen gespeicherten Zeitpunkt. Voraussetzung ist, dass es nur eine Stromtrennung gab. Das dunkle Display passt dann zum Standby ohne erreichbare Lautsprecher.
- *Ein gescheiterter Wechsel im Mesh ist plausibel, aber nicht belegt.* Dafür sprechen die beiden Abmeldungen und die Treibermeldung, die zu einer Wechselaufforderung des Access Points passt.
- *Zeitfolge beim ersten Start.* Der erste Einbruch beginnt nach 16,55 s, der CPU-Dienst startet nach 20,96 s, der Anzeigedienst nach 33,51 s. Der Anzeigecode kann diesen ersten Einbruch nicht ausgelöst haben. Welche Last ihn verursachte, bleibt offen.
- *Ob die Unterspannung den WLAN-Verlust ausgelöst hat, ist offen.* Für die Zeit um 06:12 Uhr gibt es keine Spannungsdaten.

### Antworten aus dem früheren Chat vom 14. bis 19.12.

**1. Was wurde zusätzlich zum [Eco-Profil](deploy/ECO.md) eingerichtet?**

| Bereich | Belegt | Grenze der Aussage |
|---|---|---|
| Bootkonfiguration | Für Trixie sind in `/boot/firmware/config.txt` die Overlays `vc4-kms-v3d` und `vc4-kms-dpi-hyperpixel4sq` dokumentiert. Das CPU-Limit von 800 MHz setzt der systemd-Dienst. | Keine bestätigte Anpassung von `arm_freq`, `over_voltage`, `force_turbo` oder `boot_delay` gegen Unterspannung. Vor dem Dienststart ist das Eco-Limit nicht belegt. |
| WLAN | Bereits am 14.12. waren 5 GHz und `Power save: on` gemeldet. Das Eco-Profil lässt WLAN und SSH unverändert. | Die Messung stammt von vor der Neuinstallation. Am 27.12. wurde nach dem Neustart erneut `on` abgelesen. Für 06:12 Uhr fehlt eine Ablesung. |
| Beleuchtung | Der frühere Messwert für `brightness/max_brightness` war `1/1`. [Backlight-Steuerung](hyperpixel_backlight.py) schaltet zwischen 0 und dem gemeldeten Maximum. Die PWR-LED ist separat abgeschaltet. | Kein bestätigtes Dimmen im Betrieb und keine gezielte Verzögerung des Backlights zur Lastverteilung. |
| Startreihenfolge | [#7](https://github.com/fischmal/music-screen-api/pull/7) wartet bei fehlendem Desktop bis zu 15-mal je zwei Sekunden. Ein bereiter Desktop wird sofort verwendet. [#8](https://github.com/fischmal/music-screen-api/pull/8) wiederholt den Statusabruf bei verzögertem API-Start. | Die Wiederholungen dienen der Verfügbarkeit. Eine feste Staffelung von API, Display und WLAN zur Vermeidung von Lastspitzen ist nicht belegt. |

**2. Gab es weitere Einbrüche mit kurzem Kabel?** Ja. Beim Start vom 16.12. am Busch-Jaeger trat nach der ersten Ablesung bei 339 s ein einzelnes Ereignis von 4,16 s auf. Die Ablesungen nach 42 h und 73 h 48 min zeigen dasselbe Ereignis. Für das kurze Kabel am Anker liegen nur 401 s Beobachtung vor. Siehe [Stromversorgung](#stromversorgung).

**3. Gab es schon WLAN-Abbrüche oder Mesh-Wechsel?** Im älteren Chat ist kein vergleichbarer Ausfall dokumentiert. Die am 14.12. gemeldeten −38 dBm sind eine Momentaufnahme. Frühere HTTP-Zeitüberschreitungen, fehlerhafte Cover und eine beim Start vorübergehend unerreichbare lokale API belegen keinen WLAN-Verlust. Der 27.12. ist der erste hier dokumentierte Fall. Ein Mesh-Wechsel bleibt eine Hypothese.

**Einordnung von v1.1.0.** Der [Vergleich mit v1.0.0](https://github.com/fischmal/music-screen-api/compare/v1.0.0...v1.1.0) zeigt Änderungen an Sendererkennung, Bildern, Metadaten und Ereignisverarbeitung. Unbekannte Sender können zusätzliche Netzabfragen auslösen. Eco-Skript, Backlight-Steuerung und Dienstdatei blieben gleich. Für 06:12 Uhr fehlt ein Beleg, dass eine Senderabfrage lief oder den Ausfall ausgelöst hat.

### Vereinbarter Rahmen für die weitere Diagnose

**Vorhandene Hardware unverändert lassen.** Wegen Kosten und Aufwand sind weder ein Wechsel von Kabel oder Netzteil noch der Umbau auf eine USB-C-Steckdose vorgesehen. Der früher vorgeschlagene Anker-Vergleich entfällt. Eine um 0,3 A höhere Nennstromstärke allein belegt keine stabile Spannung am Pi unter Last.

Nach Angabe des Betreibers lief die Anlage über drei Jahre ohne beobachtete weitreichende Folgen. Am 14.12. wurden auf der früheren Installation in 24 Stunden 1.673 Unterspannungsmeldungen und rund 221 Minuten Unterspannung erfasst, auch nachts bei ausgeschalteter Anzeige. Für die gesamten drei Jahre liegt keine durchgehende Messreihe vor. Das Risiko von [Instabilität und Speicherschäden](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html#power-supply-warnings) bleibt bestehen. Spannungswarnungen weiter erfassen.

### Ablesung am 27.12. um 12:29 Uhr MEZ

- Seit 49 min in Betrieb, dieselben drei Spannungseinbrüche aus der ersten Minute, danach keine weiteren. WLAN 5 GHz, −37 dBm, Stromsparen an.
- Das dauerhafte Journal arbeitet. Der vorherige Start ist nach dem Neustart um 11:40 Uhr weiter lesbar.
- WLAN-Stromsparen danach **vorübergehend** mit `iw` abgeschaltet und als `off` abgelesen. Gilt höchstens bis zum nächsten Neustart, eine Neuverbindung kann es ebenfalls zurücksetzen.
- Die PWR-LED leuchtete nach dem Neustart (`brightness` 255, Trigger `none`), obwohl der CPU-Dienst ohne gemeldeten Fehler durchlief. Ursache offen. Manuell mit 0 wieder abgeschaltet. Nach dem nächsten Neustart prüfen.

**Gerätetest der [WLAN-Wiederverbindung](deploy/WLAN.md) am 27.12. bestanden** (Branch `feat/wlan-wiederverbindung`, fd00222). Dienst seit 12:45 Uhr aktiv. Nach absichtlicher Trennung mit `nmcli` meldete er um 12:52:44 Uhr den Ausfall, baute um 12:56:45 Uhr neu auf und war um 12:58:02 Uhr wieder erreichbar. Danach −34 dBm, WLAN-Stromsparen blieb `off`. Belegt ist nur die Erholung nach einer Trennung per Software. Ob der Dienst bei einem Ausfall wie um 06:12 Uhr hilft, zeigt erst der nächste Fall. Ob das Display dabei selbstständig zurückkehrte, ist nicht gemeldet. Der Dienst bleibt eingerichtet.

### Fortsetzung mit Claude

**Ziel** ist, die WLAN-Erreichbarkeit und die selbstständige Rückkehr der Anzeige zu prüfen. Die folgenden Schritte sind Vorschläge. Bisher wurde für die Ausfalldiagnose nur die dauerhafte Journalführung als umgesetzt gemeldet.

1. **Ausgangslage festhalten.** Vor Änderungen die [Kontrolle auf dem Pi](#kontrolle-auf-dem-pi) ausführen. Zusätzlich mit `sudo journalctl --list-boots`, `sudo iw dev wlan0 get power_save` und `iw dev wlan0 link` Journalabdeckung, Stromsparmodus und Verbindung prüfen. Aktuelle Versorgung und Wiedergabezustand bei Start 2 nur nach Bestätigung nachtragen. Zugangspunkt lokal als Router oder Repeater vermerken.
2. **Jeweils eine Änderung testen.** Als erster möglicher Softwareversuch kommt WLAN-Stromsparen infrage. Nur bei bestätigtem `on` zunächst vorübergehend mit `sudo iw dev wlan0 set power_save off` testen und erneut ablesen. Rückweg mit `sudo iw dev wlan0 set power_save on`. Nach Neuverbindung oder Neustart den tatsächlichen Wert prüfen. Eine dauerhafte NetworkManager-Regel ist offen. Mehrverbrauch ist möglich. CPU-Profil, Startreihenfolge und Anzeige währenddessen unverändert lassen.
3. **Beim nächsten Ausfall** Uhrzeit, Erreichbarkeit per SSH, Router- und Repeaterereignisse sowie eine etwaige selbstständige Rückkehr festhalten. Nach einem Neustart mit `sudo journalctl --list-boots` den betroffenen Start identifizieren. Für den unmittelbar vorherigen Start `sudo journalctl -b -1 -u NetworkManager` und `sudo journalctl -b -1 -k` im Zeitfenster des Ausfalls vergleichen. Die neue Journalregel kann die Lücke vom 27.12. um 06:12 Uhr nicht nachträglich schließen.
4. **Ergebnis dokumentieren.** Pro Beobachtungszeitraum Datum, Commit, Laufzeit, tatsächlichen WLAN-Modus, Abmeldungen und Wiederanmeldung, Spannungsereignisse in den ersten 180 s und danach sowie Dienststatus festhalten. Bootzeiten und Ereignisse aus dem laufenden Betrieb getrennt bewerten. Für einen Zusammenhang ist eine zeitliche Übereinstimmung im selben Systemstart erforderlich. Rohprotokolle und Netzkennungen lokal behalten.

## Frühere Ablesungen

**Ablesung am 19.12. um 15:56 Uhr MEZ.** Nach 73 h 48 min Systemlaufzeit zeigt dmesg weiterhin nur das unten beschriebene Ereignis von 4,16 s. Keine weitere Unterspannung protokolliert. Temperatur 45,1 °C, 214 MiB verfügbar, 54 MiB Swap belegt.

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
| Busch-Jaeger, kurz, derselbe Start am 16.12. | 0 | 0 s | 1 × 4,16 s bei 691,93–696,09 s | 73 h 48 min | 0x50000 |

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

Leere Trefferliste nur bei erfolgreichem Zugriff bewerten. Kernelring und Journal können ältere Einträge verlieren. Bei Neustart, Unterspannung oder ungeklärtem Dienstausfall Zeitpunkt und Auslöser dokumentieren. Eine neue durchgehende Messperiode separat beginnen.

Manuell Spotify normal und schnell wechseln, einen langen Interpreten prüfen, egoFM und Fritz aufrufen, pausieren und fortsetzen. Auf vollständige Logos, passendes Cover, dunkles Display in Ruhe und selbstständiges Aufwachen achten. Kurze Startwarnungen zu Desktop und API waren bisher mit anschließender Erholung vereinbar.

## Sicherung und Übergabe

**Sicherung am 26.12.2026 um 21:50 Uhr MEZ** nach dem Wechsel auf v1.1.0. SHA256, gzip und Wiederherstellungsprobe von 37 Pflichtdateien sowie das Release-Profil mit Webhook, 800 MHz und LED-Regel bestanden. Archiv `trixie-2026-12-26_21-50-55-t0weaa60`. Der enthaltene Commit wurde nicht gesondert gemeldet. Der erste Versuch brach ab, weil der Sicherungshost den Pi unter dem verwendeten Namen nicht kannte. Nach Hinterlegen des Hostschlüssels lief die Sicherung durch.

Seit dem 27.12. ist `/etc/systemd/journald.conf.d/99-behalten.conf` hinzugekommen. Sie steht nicht in der Dateiliste von `deploy/backup.py` und wird nicht gesichert. Bei einer Neueinrichtung den Inhalt neu anlegen (`[Journal]`, `Storage=persistent`, `SystemMaxUse=50M`). Eine neue Sicherung ist erst nach Änderungen am Pi nötig. Ein Entpacktest belegt noch keine vollständige Neuinstallation. Weitere Schritte in der [Roadmap](ROADMAP.md).

Für den nächsten Eintrag genügen Datum, Commit auf dem Pi, Laufzeit, Profil, Beobachtung, offene Abweichung und Folgeschritt. Den letzten bestätigten Stand bis zu einer neuen Messung beibehalten.
