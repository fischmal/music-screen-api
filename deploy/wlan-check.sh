#!/bin/sh
# sonos-wlan-check: rebuild the WLAN connection after a longer outage.
# Installed as a root-owned copy by deploy/wlan.py. Never reboots.
set -u
DEV=wlan0
INTERVAL=${SONOS_WLAN_INTERVAL:-60}   # seconds between checks
FIRST=${SONOS_WLAN_FIRST:-5}          # failed checks before the first attempt
REPEAT=${SONOS_WLAN_REPEAT:-10}       # further failed checks between attempts
PAUSE=${SONOS_WLAN_PAUSE:-10}         # seconds for the scan after switching on

fails=0
armed=0       # gateway answered at least once, so silence is meaningful
gateway=
uuid=

state() {
    signal=$(iw dev "$DEV" link 2>/dev/null | grep -E 'freq|signal|Not connected' | tr -s '\t\n ' ' ')
    saving=$(iw dev "$DEV" get power_save 2>/dev/null)
    power=$(vcgencmd get_throttled 2>/dev/null)
    echo "Zustand: ${signal:-WLAN unbekannt}; ${saving:-Stromsparen unbekannt}; ${power:-Spannung unbekannt}"
}

# An outage of the gateway or a missing route counts as failure.
# A gateway that never answered ping does not, except without any route.
reachable() {
    now=$(ip -4 route show default dev "$DEV" 2>/dev/null | awk '{print $3; exit}')
    [ -n "$now" ] || return 1
    if [ "$now" != "$gateway" ]; then
        gateway=$now
        armed=0
    fi
    if ping -n -q -c 2 -W 3 -I "$DEV" "$gateway" >/dev/null 2>&1; then
        armed=1
        return 0
    fi
    [ "$armed" -eq 0 ]
}

reconnect() {
    echo "Kein Netz seit $fails Prüfungen, WLAN wird neu aufgebaut"
    state
    # Never stop between off and on, NetworkManager would remember "off".
    stop=0
    trap 'stop=1' TERM INT
    nmcli radio wifi off
    sleep 3
    nmcli radio wifi on
    trap 'exit 0' TERM INT
    [ "$stop" -eq 0 ] || exit 0
    sleep "$PAUSE"
    if [ -n "$uuid" ]; then
        nmcli --wait 45 connection up uuid "$uuid" >/dev/null 2>&1 ||
            echo "Verbindung noch nicht aufgebaut, nächster Versuch in $REPEAT Prüfungen"
    fi
}

trap 'exit 0' TERM INT
echo "Überwachung gestartet"
while :; do
    if reachable; then
        if [ "$fails" -gt 0 ]; then
            echo "Netz wieder erreichbar nach $fails fehlgeschlagenen Prüfungen"
            state
            uuid=
        fi
        fails=0
        [ -n "$uuid" ] || uuid=$(nmcli -g GENERAL.CON-UUID device show "$DEV" 2>/dev/null)
    else
        fails=$((fails + 1))
        if [ "$fails" -eq 1 ]; then
            echo "Netz nicht erreichbar"
            state
        fi
        if [ "$fails" -ge "$FIRST" ] && [ $(((fails - FIRST) % REPEAT)) -eq 0 ]; then
            reconnect
        fi
    fi
    sleep "$INTERVAL" &
    wait $!
done
