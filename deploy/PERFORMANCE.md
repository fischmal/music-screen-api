# Coverwechsel auf dem Pi messen

In der privaten sonos_settings.py `performance_logging = True` setzen.
Die Messung verwendet INFO und läuft ohne zusätzlichen Dienst auf dem Pi.
Ohne Einstellung oder mit False bleibt sie aus. Nach jeder Änderung
`systemctl --user restart sonos-display.service` ausführen.
Bei aktiviertem Standardprotokoll die letzten Messungen so lesen

```bash
grep 'PERF ' ~/music-screen-api.log | tail -25
```

Jede Zeile enthält einen Vorgang mit einer laufenden ID. Die IDs beginnen
bei jedem Dienststart neu. Die PERF-Zeilen enthalten keine Titel oder URLs.
Das normale Anwendungslog kann weiterhin Metadaten enthalten.

* poll misst ab Beginn der Statusabfrage bis zur Rückkehr aus der Anzeige.
  api_ms enthält Abruf und Verarbeitung der Antwort. Unveränderte Abfragen
  erzeugen keine Messzeile. API-Fehler ohne Anzeige stehen im normalen Log.
* webhook beginnt bei der Verarbeitung des empfangenen Raumstatus.
  metadata_ms misst die Verarbeitung. cleanup_ms umfasst die Titelbereinigung.
* cover=network bedeutet Abrufversuch, ram bedeutet Treffer im Covercache.
  download_ms misst die Wartezeit inklusive Übertragung. timeout=yes kennzeichnet
  ein abgelaufenes Zeitlimit beim Bildabruf. decode_ms misst das Entpacken.
  fallback=yes zeigt ein Ersatzbild an, auch bei TV oder Line-In.
* display_ms enthält die gesamte Aktualisierung. resize_ms misst die
  Pillow-Skalierung und ui_ms den Rest einschließlich Tk-Bildübergabe und Text.
  Beide sind bereits in display_ms enthalten. Werte sind Millisekunden.
* radio_lookup läuft unabhängig im Hintergrund. parent verweist auf den
  auslösenden Vorgang. source zeigt die gewählte Quelle. download_ms summiert
  Bildabrufe, die Favoritenabfrage ist nur in total_ms enthalten.
  radio_pending bezeichnet ein noch fehlendes Bild, radio_ready ein verfügbares.
  Ein späteres Bild kann über radio_update oder den nächsten Poll erscheinen.

total_ms ist die verstrichene lokale Zeit. Wartezeiten vor der Erkennung
eines Titelwechsels und die physische Reaktionszeit des Panels fehlen.
Zeiten paralleler Vorgänge nicht addieren. Für den Vergleich mehrere einzelne
Titelwechsel mit derselben Quelle und unveränderter CPU-Einstellung messen.
Nach dem Test wieder deaktivieren, um zusätzliche Logeinträge zu vermeiden.

## Spotify über Sonos

Für track mit Sonos-Spotify-URL über HTTP auf Port 1400 arbeitet der Bildabruf
im Hintergrund. Die optionalen direkten Spotify-API-Erweiterungen müssen dafür
ausgeschaltet bleiben. Bei fehlendem Bild erscheint der aktuelle Text mit
dem Ersatzbild. Beim nächsten Durchlauf nach dem Download wird das Bild
aktualisiert. Titelwechsel verwerfen veraltete Ergebnisse.

Nach 15 Sekunden stabiler Wiedergabe kann eine absolute nextTrack-URL
desselben Lautsprechers vorgeladen werden. Ein leeres nextTrack.type ist
zulässig. Ohne passende URL entfällt das Vorladen. Die Einstellung
`music_prefetch = False` in sonos_settings.py deaktiviert es nach einem
Dienstneustart. Der normale asynchrone Abruf und der Cache bleiben aktiv.
Pause, Stopp, Radio und eine geänderte Warteschlange brechen entfallene
Anfragen ab. Bei vorzeitigem Titelwechsel läuft ein passender Abruf weiter.

Der lokale Cache unter ~/.cache/music-screen-api/music nutzt SHA256 der
vollständigen URL als Dateinamen. Geänderte URLs können daher neue Downloads
auslösen. Maximal 2 MiB pro Bild und 100 MiB insgesamt. Einträge ab 30 Tagen
werden beim Lesen verworfen. Beim Speichern werden alte Einträge entfernt,
bei Überschreitung der Grenze zuerst die ältesten. Ein Cache-Schreibfehler
verhindert die Anzeige nicht.

Bei aktivierter Leistungsmessung zeigen trigger=music_lookup und
trigger=prefetch die separaten Abrufe. result=ready bedeutet erfolgreich
geladen. cover=prefetch zeigt die Nutzung eines vorbereiteten oder gerade
fertig gewordenen Vorabrufs. cover=disk und cover=ram sind lokale Treffer.
cover=music_pending bezeichnet das vorläufige Bild. Dessen total_ms misst
nur die erste Anzeige. Für den Vergleich zum früheren synchronen Abruf
auch den Zeitstempel des abschließenden Updates mit fallback=no beachten.

## Speichergrenzen für externe Cover

Für Musik, Radio und Spotify-Codes gelten maximal 2 MiB pro Bild und
4096 Pixel je Seite. Die Anwendung prüft beim Einlesen auch Antworten
ohne Content-Length. Aus dem Cache gelesene Bilddaten durchlaufen
dieselbe Größenprüfung vor dem Dekodieren. Unterstützt sind JPEG, PNG,
GIF, WebP und BMP, sofern die Pillow-Installation das Format unterstützt.

Die Anzeige fordert bei JPEG vor dem Dekodieren eine reduzierte Auflösung
für 720 × 720 an. Nach dem Laden bleiben maximal 1440 Pixel je Seite im
Bildobjekt. Der Dateicache enthält die validierten Originaldaten. Ein
4096 × 4096 großes RGBA-Bild kann beim Laden vorübergehend 64 MiB allein
für die Pixel benötigen. Die Grenzwerte sind kein Gesamtlimit für den
Speicher des Prozesses. Abgelehnte Bilder nutzen den vorhandenen
Ersatzbild- oder Senderlogo-Pfad. Caches müssen nicht geleert werden.

## Gleichzeitige Aktualisierungen

Abfragen, lokale Webhooks und Ergebnisse aus dem Covercache teilen sich
pro Display eine Sperre für die Darstellung. Statusmeldungen können während
eines Downloads eintreffen. Bei geändertem Titel, Cover oder Wiedergabestatus
bricht die nächste Aktualisierung überholte Vorbereitungen ab. Verspätete
Resultate werden vor der Anzeige nochmals mit dem aktuellen Stand verglichen.
Eine identische Statusmeldung unterbricht einen laufenden Abruf nicht.
Das Aktivieren eines Webhooks ist dafür nicht erforderlich.
