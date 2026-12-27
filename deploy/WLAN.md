# Optionale WLAN-Wiederverbindung

Der Dienst `sonos-wlan-check` prüft jede Minute, ob der Pi den Router erreicht. Nach fünf fehlgeschlagenen Prüfungen schaltet er das WLAN kurz aus und wieder ein und baut die zuletzt genutzte Verbindung neu auf. Bleibt das erfolglos, wiederholt er es alle zehn Prüfungen. Er startet den Pi nicht neu und ändert weder Anzeige noch Stromsparprofil.

Ein Eintrag im Journal entsteht nur bei Dienststart, Ausfall, Versuch und Rückkehr. Bei einem Ausfall stehen dort auch Signal, WLAN-Stromsparmodus und Spannungsstatus. Antwortet der Router grundsätzlich nicht auf Ping, löst nur eine fehlende Netzwerkroute einen Versuch aus.

Nicht abgedeckt sind ein eingefrorener Pi und ein WLAN-Chip, der erst nach Stromtrennung wieder reagiert. Eine Neuverbindung kann den vorübergehend geänderten WLAN-Stromsparmodus zurücksetzen. Beim Gerätetest am 27.12. blieb er erhalten.

## Einrichten auf dem Pi

```bash
cd ~/music-screen-api &&
python3 deploy/wlan.py &&
sudo /usr/bin/python3 -I deploy/wlan.py --apply
```

Die erste Python-Zeile zeigt nur den Stand. Nach Updates des Skripts `--apply` erneut ausführen, denn der Dienst verwendet eine eigene Kopie unter `/usr/local/sbin`.

## Prüfen

```bash
systemctl is-active sonos-wlan-check.service
sudo journalctl -u sonos-wlan-check.service --no-pager
```

Für einen echten Test das WLAN trennen. **Die SSH-Sitzung bricht dabei ab.** Nach etwa sechs Minuten sollte der Pi wieder erreichbar sein. Andernfalls Strom trennen, nach dem Start verbindet er sich normal.

```bash
sudo nmcli device disconnect wlan0
```

## Rückweg

```bash
cd ~/music-screen-api &&
sudo /usr/bin/python3 -I deploy/wlan.py --restore
```

Die Sicherung mit `backup.py` enthält die beiden installierten Dateien nicht. Nach einer Neueinrichtung `--apply` erneut ausführen.
