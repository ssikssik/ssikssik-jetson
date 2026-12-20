#!/bin/sh
set -eu
state=/var/lib/ssikssik-ax210
[ ! -e "$state/accepted" ] || exit 0
for attempt in $(seq 1 40); do
  sleep 2
  [ -f "$state/used" ] || continue
  [ -s /run/ssikssik-ax210-end ] || continue
  [ "$(cat /sys/class/net/wlP1p1s0/carrier 2>/dev/null || :)" = 1 ] || continue
  [ -d /sys/module/iwlwifi ] || continue
  systemctl is-active --quiet jetlink-server.service || continue
  [ -e /run/systemd/timesync/synchronized ] || continue
  read -r up rest < /proc/uptime
  [ "${up%%.*}" -ge 35 ] || continue
  elapsed=$(($(date +%s) - $(cat "$state/used")))
  [ "$elapsed" -ge 30 ] && [ "$elapsed" -le 105 ] || break
  start=$(cat /run/ssikssik-ax210-start)
  end=$(cat /run/ssikssik-ax210-end)
  awk -v a="$start" -v b="$end" 'BEGIN {exit !(a > 0 && b-a >= 5.9 && b-a < 10)}' || break
  logs=$(journalctl -k -b -q -o short-monotonic --no-pager)
  if printf '%s\n' "$logs" | grep -Eq 'rcu:.*stall|Kernel panic|watchdog: BUG'; then break; fi
  printf '%s\n' "$logs" | awk -v t="$end" '/iwlwifi 0001:01:00.0: Detected Intel.*AX210/ {
    sub(/^\[ */, ""); if ($1+0 >= t-0.05) ok=1
  } END { exit !ok }' || continue
  printf 'Verified AX210 delay %s to %s seconds, reboot check after %s seconds\n' "$start" "$end" "$elapsed"
  mv "$state/used" "$state/accepted"
  exit 0
done
echo 'Not confirmed. Default Wi-Fi timing on next boot.'
