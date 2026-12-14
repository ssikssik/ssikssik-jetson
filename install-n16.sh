#!/usr/bin/env bash
set -euo pipefail
umask 022

# Frozen metadata read by the n16.4 USB receiver. The shell skips this block.
: <<'N16_4_BRIDGE'
version=0.10.4-ssikssik-n16.5
sha256=ea72ded63bacb266cb8d4880cdb390f7c7017b919280c0af7d4bc55cadcdc220
N16_4_BRIDGE

# Active release for manual, USB, SSH and post-bridge updates.
readonly version=0.10.4-ssikssik-0.6
readonly sha256=6df7d401e27145b9ae7270103788ccfb4158ea9cd438f0ab1ecf873772c55eb4
archive="jetlink-server-$version-linux-aarch64.tar.gz"
url="https://github.com/ssikssik/ssikssik-jetson/releases/download/v$version"
root=/opt/jetlink
unit=jetlink-server.service
unit_dir=/etc/systemd/system
env_file=/etc/jetlink/server.env
rule=/etc/udev/rules.d/99-jetlink-usb-wakeup.rules
dropin="$unit_dir/$unit.d/10-ssikssik-cache.conf"
cache=/mnt/data/jetlink

die() { printf '%s\n' "$*" >&2; exit 1; }

offline=
if [[ $# == 3 && $2 == --offline ]]; then
  offline=$(cd -- "$3" && pwd -P)
  set -- "$1"
fi
[[ ${1:-} == --parked && $# == 1 ]] || die '정차 상태에서 --parked 옵션을 사용하세요. 설치 중 젯링크가 잠시 중단됩니다.'
[[ $EUID == 0 ]] || die 'sudo로 실행하세요.'
[[ $(uname -m) == aarch64 ]] || die 'Jetson ARM64에서 실행하세요.'
grep -q '^# R39 (release), REVISION: 2\.1,' /etc/nv_tegra_release ||
  die 'JetPack 7.2.1 / Jetson Linux R39.2.1이 필요합니다.'

# Some carrier boards combine carrier and module IDs in one compatible string.
model=
compatible=
if [[ -r /proc/device-tree/model ]]; then
  model=$(tr -d '\000' </proc/device-tree/model)
  printf '설치 대상: %s\n' "$model"
fi
if [[ -r /proc/device-tree/compatible ]]; then
  compatible=$(tr '\000' '\n' </proc/device-tree/compatible)
fi
board=$(printf '%s\n%s' "$compatible" "$model" | tr '[:upper:]' '[:lower:]')
if [[ $board =~ p3767-0004([^0-9]|$) || $board =~ orin[[:space:]]+nano[^[:cntrl:]]*4[[:space:]]*gb ]]; then
  die 'Orin Nano 4GB는 지원하지 않습니다. 설치를 중단합니다.'
fi
# Vendor device trees may only report a generic Orin model.
if [[ ! $board =~ p3767-000[0135]([^0-9]|$) ]]; then
  memory_kib=$(awk '/^MemTotal:/ {print $2; exit}' /proc/meminfo)
  [[ $memory_kib =~ ^[0-9]+$ && $memory_kib -gt 4194304 ]] ||
    die '지원되는 Orin NX 또는 Orin Nano 8GB인지 확인할 수 없습니다.'
fi
if [[ -z $offline ]]; then
  command -v curl >/dev/null || die 'curl 명령이 필요합니다.'
fi
for cmd in sha256sum tar flock systemctl udevadm; do
  command -v "$cmd" >/dev/null || die "필수 명령이 없습니다. $cmd"
done

exec 9>/run/lock/ssikssik-n16-install.lock
flock -n 9 || die '다른 Jetlink 설치가 진행 중입니다.'
work=$(mktemp -d)
stage=
previous=
was_active=0
switched=0
fresh_started=0
created_env=0
created_unit=0
created_rule=0
created_dropin=0

select_release() {
  rm -f -- "$stage/current"
  ln -s -- "$1" "$stage/current"
  mv -Tf -- "$stage/current" "$root/current"
}

cleanup() {
  local status=$?
  trap - EXIT
  set +e
  if (( status != 0 )); then
    if (( switched )); then
      if [[ -n $previous ]]; then
        select_release "$previous" || printf '이전 서버 링크 복원 실패\n' >&2
        if (( was_active )); then
          systemctl restart "$unit" || printf '이전 서버 재시작 실패\n' >&2
        else
          systemctl stop "$unit"
        fi
      else
        if (( fresh_started )); then systemctl disable --now "$unit"; fi
        rm -f -- "$root/current"
      fi
    fi
    if (( created_env )); then rm -f -- "$env_file"; fi
    if (( created_rule )); then rm -f -- "$rule"; udevadm control --reload-rules; fi
    if (( created_dropin )); then rm -f -- "$dropin"; fi
    if (( created_unit )); then rm -f -- "$unit_dir/$unit"; systemctl daemon-reload; fi
  fi
  if [[ -n $stage ]]; then rm -rf -- "$stage"; fi
  rm -rf -- "$work"
  exit "$status"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM HUP

cd "$work"
for file in "$archive" "$archive.sha256"; do
  if [[ -n $offline ]]; then
    cp -- "$offline/$file" "$file"
    continue
  fi
  curl --proto '=https' --proto-redir '=https' -fLSs --retry 3 --connect-timeout 15 -o "$file" "$url/$file"
done
read -r published_hash published_name < "$archive.sha256"
[[ $published_hash == "$sha256" && $published_name == "$archive" ]] || die '릴리스 체크섬이 스크립트의 고정 체크섬과 다릅니다.'
printf '%s  %s\n' "$sha256" "$archive" | sha256sum -c -

install -d -m 0755 "$root"
stage=$(mktemp -d "$root/.n16-install.XXXXXXXX")
tar -xzf "$archive" --no-same-owner --no-same-permissions -C "$stage"
bundle="$stage/${archive%.tar.gz}"
server="$bundle/bin/jetlink-server"
[[ $("$server" --version) == "$version" ]] || die '서버 번들의 버전이 맞지 않습니다.'
if ! backend=$("$server" backends --backend trt 2>&1) || ! grep -q '^trt: usable:' <<< "$backend"; then
  printf '%s\n' "$backend" >&2
  die 'TensorRT 백엔드를 사용할 수 없습니다. 설치 가이드의 JetPack 런타임 구성을 확인하세요.'
fi

if [[ -L $root/current ]]; then
  previous=$(readlink "$root/current")
  [[ -x $root/current/bin/jetlink-server && -f $env_file ]] ||
    die '기존 Jetlink 설치가 불완전합니다.'
  [[ $(systemctl show "$unit" -p LoadState --value) == loaded ]] ||
    die '기존 Jetlink 서비스를 찾을 수 없습니다.'
  if systemctl is-active --quiet "$unit"; then was_active=1; fi
elif [[ -e $root/current || -e $env_file || $(systemctl show "$unit" -p LoadState --value) != not-found ]]; then
  die '일부 Jetlink 설정이 이미 있습니다. 기존 구성을 확인한 뒤 실행하세요.'
fi
if [[ -e $root/$version || -L $root/$version ]]; then
  [[ ! -L $root/$version && -d $root/$version ]] &&
    cmp -s "$server" "$root/$version/bin/jetlink-server" &&
    cmp -s "$bundle/bin/ssikssik_wifi.py" "$root/$version/bin/ssikssik_wifi.py" ||
    die '같은 버전 디렉터리의 파일이 번들과 다릅니다. 기존 파일을 보존했습니다.'
else
  mv -T -- "$bundle" "$root/$version"
fi

if [[ -z $previous ]]; then
  install -d -m 0755 "$cache" /etc/jetlink "$unit_dir/$unit.d"
  created_env=1
  printf 'JETLINK_CACHE_DIR=%s\nJETLINK_SLEEP_AFTER=300\nJETLINK_STATUS_PORT=0\n' "$cache" > "$env_file"
  created_unit=1
  install -m 0644 "$root/$version/share/jetlink/systemd/$unit" "$unit_dir/$unit"
  if [[ ! -e $rule && ! -L $rule ]]; then
    created_rule=1
    install -m 0644 "$root/$version/share/jetlink/udev/${rule##*/}" "$rule"
    udevadm control --reload-rules
    udevadm trigger --subsystem-match=usb --attr-match=bDeviceClass=09 --action=add
  fi
  [[ ! -e $dropin && ! -L $dropin ]] || die '기존 캐시 서비스 설정이 있습니다.'
  created_dropin=1
  {
    printf '[Unit]\nRequiresMountsFor=%s\n' "$cache"
    cat <<'UNIT'
[Service]
ExecStartPre=/bin/sh -c 'n=0; until [ -e /dev/nvhost-ctrl-gpu ] || [ -e /dev/nvgpu/igpu0/ctrl ] || [ -e /dev/nvidia0 ] || [ $$n -ge 300 ]; do sleep 0.1; n=$$((n + 1)); done'
UNIT
  } > "$dropin"
  systemctl daemon-reload
fi

switched=1
select_release "$version"
if [[ -z $previous ]]; then
  fresh_started=1
  systemctl enable --now "$unit"
else
  systemctl restart "$unit"
fi
for ((attempt=0; attempt<15; attempt++)); do
  pid=$(systemctl show "$unit" -p MainPID --value)
  if [[ $pid =~ ^[1-9][0-9]*$ && $(readlink -f "/proc/$pid/exe") == "$root/$version/bin/jetlink-server" ]]; then
    sleep 3
    if systemctl is-active --quiet "$unit" && [[ $(systemctl show "$unit" -p MainPID --value) == "$pid" ]]; then
      printf 'ssikssik Jetlink 서버 설치 완료 (%s)\n' "$version"
      exit 0
    fi
  fi
  sleep 1
done
die '새 Jetlink 서버가 안정적으로 실행되지 않아 설치를 되돌립니다.'
