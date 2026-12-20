#!/bin/sh
# Runs only for the matching PCI device, not for child net devices.
set -eu
state=/var/lib/ssikssik-ax210
read -r up rest < /proc/uptime
[ "${up%%.*}" -lt 16 ] || exit 0
[ "$(uname -r)" = 6.8.12-1021-tegra ] || exit 0
[ ! -e /sys/module/iwlwifi ] || exit 0
reason=$(cat /sys/devices/platform/bus@0/c360000.pmc/reset_reason)
case "$reason" in *WDT*|'') exit 0 ;; esac
if [ ! -f "$state/accepted" ]; then
  # Consume before entering the suspect probe, even if that probe hangs.
  [ -f "$state/armed" ] || exit 0
  mv "$state/armed" "$state/used"
  sync "$state/used" "$state"
fi
printf '%s\n' "$up" > /run/ssikssik-ax210-start
sleep 6
read -r end rest < /proc/uptime
printf '%s\n' "$end" > /run/ssikssik-ax210-end
