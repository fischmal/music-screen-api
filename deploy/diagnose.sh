#!/usr/bin/env bash
# Run as the desktop user. Only the system journal needs elevated access.
set -eu
uptime
vcgencmd get_throttled
vcgencmd measure_temp
printf 'CPU limit (kHz): '
cat /sys/devices/system/cpu/cpufreq/policy0/scaling_max_freq
if [ -f /etc/systemd/system/sonos-cpu-limit.service ]; then
  systemctl show sonos-cpu-limit.service -p ActiveState -p Result -p ExecMainStatus
fi
systemctl --user show sonos-display.service -p ActiveState -p NRestarts -p ExecMainStartTimestamp
systemctl show sonos-http-api.service -p ActiveState -p NRestarts -p ExecMainStartTimestamp
printf '\nBoot timeline (seconds since boot)\n'
sudo journalctl -b --no-pager -o short-monotonic \
  --grep='Sonos CPU limit|sonos-cpu-limit|^800000$|^1000000$|undervoltage|under-voltage|voltage normalised|out of memory|killed process|sonos-display\.service|Sonos Music Screen|Waiting for desktop|Display ready on attempt|Desktop unavailable|Cannot access display|http server listening|Connection failed.*node-sonos|Sonos API unavailable|Sonos state available|Traceback|Error:' \
  --case-sensitive=no \
  _TRANSPORT=kernel + _SYSTEMD_UNIT=sonos-cpu-limit.service + UNIT=sonos-cpu-limit.service + _SYSTEMD_UNIT=sonos-http-api.service + \
  _UID="$(id -u)" _SYSTEMD_USER_UNIT=sonos-display.service + \
  _UID="$(id -u)" _COMM=systemd || {
  echo 'No matching events or journal unavailable. Check journal access.' >&2
  exit 1
}
