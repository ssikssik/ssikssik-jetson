#!/bin/bash
# Run inside a private root-owned staging directory, following the parking check.
set -euo pipefail
[[ $EUID == 0 && $1 == --parked && $(date +%s) -le $2 ]]
[[ $(uname -r) == 6.8.12-1021-tegra ]]
grep -q '^# R39 (release), REVISION: 2.1,' /etc/nv_tegra_release
grep -Fq 'nvidia,p3768-0000+p3767-0001-super' /proc/device-tree/compatible
pci=/sys/bus/pci/devices/0001:01:00.0
[[ $(cat "$pci/vendor") == 0x8086 && $(cat "$pci/device") == 0x2725 ]]
[[ $(basename "$(readlink -f "$pci/driver")") == iwlwifi ]]
[[ $(cat "$pci/net/wlP1p1s0/carrier") == 1 ]]
[[ -e /run/systemd/timesync/synchronized ]]
grep -Fq 'RUN{builtin}+="kmod load"' /usr/lib/udev/rules.d/80-drivers.rules
for file in early.sh confirm.sh; do /bin/sh -n "$file"; done
unit=ssikssik-ax210-check.service
rule=79-ssikssik-ax210.rules
state=/var/lib/ssikssik-ax210
lib=/usr/local/lib/ssikssik-ax210
dest=/etc/systemd/system
for item in "$state" "$lib" "$dest/$unit" "$dest/multi-user.target.wants/$unit" /etc/udev/rules.d/"$rule"; do
  [[ ! -e $item && ! -L $item ]] || { echo "기존 파일 보호 $item"; exit 1; }
done
udevadm verify "$rule"
systemd-analyze verify "$PWD/$unit"
undo() {
  trap - ERR
  set +e
  rm -f -- "/etc/udev/rules.d/$rule" "$dest/multi-user.target.wants/$unit" "$dest/$unit" "$state/armed" "$lib/early.sh" "$lib/confirm.sh"
  rmdir "$state" "$lib"
  systemctl daemon-reload
}
trap undo ERR
install -d -m 0755 "$lib" "$state"
install -m 0644 early.sh confirm.sh "$lib"
install -m 0644 "$unit" "$dest/$unit"
systemctl daemon-reload
systemctl enable "$unit"
systemctl is-enabled --quiet "$unit"
install -m 0644 "$rule" /etc/udev/rules.d/
cmp "$rule" "/etc/udev/rules.d/$rule"
test "$(date +%s)" -le "$2"
date +%s > "$state/armed"
sync "$state/armed" "$state"
echo '젯슨 와이파이 시작 순서 시험을 설치했습니다. 젯슨만 재부팅합니다.'
systemctl reboot
trap - ERR
