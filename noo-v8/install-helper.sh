#!/bin/bash
# Opt-in, parked only. Installed separately from the stock JetLink service.
set -euo pipefail
umask 022
root=/opt/ssikssik-noo-v8
unit=ssikssik-noo-v8
units=/etc/systemd/system
die() { printf '%s\n' "$*" >&2; exit 1; }
[[ $EUID == 0 && ${1:-} == --parked ]] || die 'P단 정차와 시동 꺼짐을 확인하고 sudo로 --parked 옵션을 지정하세요.'
exec 8>/run/ssikssik-noo-v8.lock
flock -n 8 || die "이미 설치 중입니다."
if [[ $# == 2 && $2 == --disable ]]; then
  systemctl disable "$unit.service"
  systemctl stop "$unit.socket" "$unit.service"
  exit 0
fi
[[ $(/opt/jetlink/current/bin/jetlink-server --version) =~ ^0\.10\.4-ssikssik-0\.[78]$ ]] ||
  die '이전 서버 0.7 또는 0.8 전용입니다. 0.9부터 통합 모델을 사용하세요.'
args=()
if [[ $# == 3 && $2 == --cache && -d $3 ]]; then
  args=(--cache "$(cd -- "$3" && pwd -P)")
elif [[ $# != 1 ]]; then
  die '사용법: install-helper.sh --parked [--cache DIR]'
fi
[[ $(uname -m) == aarch64 ]] && grep -q '^# R39 (release), REVISION: 2\.1,' /etc/nv_tegra_release || die 'Jetson Linux R39.2.1 전용입니다.'
[[ $(dpkg-query -W -f='${Version}' libnvinfer10) == 10.16.2.10-* ]] || die '기본 TensorRT 10.16.2.10이 필요합니다.'
/usr/bin/uclampset -m 640 /usr/bin/true
[[ ! -L $root ]] || die '설치 폴더가 심볼릭 링크입니다.'
if [[ -e $root ]]; then
  [[ -d $root && $(stat -c %u:%a "$root") == 0:755 ]] || die '기존 경로의 소유자 또는 권한을 확인하세요.'
fi
for file in "$unit.socket" "$unit.service"; do
  [[ ! -L "$units/$file" ]] || die '서비스 경로가 심볼릭 링크입니다.'
  if systemctl is-active --quiet "$file"; then die '재설치하려면 먼저 보조 서비스만 --parked --disable 로 중지하세요.'; fi
done
cd -- "$(dirname -- "$0")"
source ./idle-gpu.sh
idle_gpu
install -d -o root -g root -m 755 "$root"
exec 9>"$root/.install.lock"
flock -n 9 || die '이미 설치 중입니다.'
rm -f -- "$root/verified-version"
install -m 644 prepare.py python310.py artifacts.json noo_worker.py "$root/"
install -m 755 run.sh "$root/"
/usr/bin/python3 -I "$root/prepare.py" --all "${args[@]}"
idle_gpu
"$root/run.sh" --probe
for file in "$unit.socket" "$unit.service"; do install -m 644 "$file" "$units/$file"; done
systemctl daemon-reload
trap 'systemctl stop "$unit.socket" "$unit.service" || true' ERR
systemctl start "$unit.service"
timeout 40s /usr/bin/python3 -I - <<'PY'
import socket
with socket.socket(socket.AF_UNIX) as sock:
  sock.settimeout(35)
  sock.connect('/run/ssikssik-noo-v8/infer.sock')
  sock.sendall(b'SSNOOV81')
  if sock.recv(64, socket.MSG_WAITALL) != b'74830595ed4276e9b897b3a38bb214f93fa58e684e1d1ccd3ee47241813e8be9':
    raise SystemExit('서비스의 모델 식별자가 다릅니다.')
PY
systemctl enable "$unit.service"
trap - ERR
echo 'NOO v8 보조 서비스의 GPU 추론과 연결을 확인했습니다. 기본 V3 서버와 콤마 선택은 변경하지 않았습니다.'
