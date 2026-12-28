#!/usr/bin/env bash
set -euo pipefail
umask 022

# Frozen metadata read by the n16.4 USB receiver. The shell skips this block.
: <<'N16_4_BRIDGE'
version=0.10.4-ssikssik-n16.5
sha256=ea72ded63bacb266cb8d4880cdb390f7c7017b919280c0af7d4bc55cadcdc220
N16_4_BRIDGE

# Frozen target for the n16.5 and 0.5 to 0.8 receivers. They only parse integer revisions.
readonly version=0.10.4-ssikssik-0.9
readonly sha256=6a8f56b22bdef3682cf75e66575dc4968816d9bbc8ceedf3723dc43db595ad28
# Keep latest_version on the 0.10.4-ssikssik-0.* prefix so older receivers (<=0.9.3)
# always pass TLS verification and install the 0.9.4 bridge without failing.
# 0.9.4+ receivers and fresh SSH installs read next_prefix_*.
unset letter_version letter_sha256 next_prefix_version next_prefix_sha256 trt11_version trt11_sha256
readonly next_prefix_version=0.11.2-ssikssik-0.9.8a
readonly next_prefix_sha256=6c8cc4ba9ab6e377828f1027d421979367c82a1921bc352eb25f0c204ae15f85
readonly latest_version=0.10.4-ssikssik-0.9.4
readonly latest_sha256=544b879555f88d969b09a0dcce3c7e2980bc0edd0b4f30825fea1948c827f45c
# Same version, built for the TensorRT 11 in JetPack 7.2.2.
readonly trt11_version=0.11.2-ssikssik-0.9.8a
readonly trt11_sha256=77a00b65246c7f79ca53995e05aca5ee0a1bed9c0a0eb8ee70ade3fdf932cdb4
# Opt-in S2b server, with one pinned archive per JetPack runtime.
readonly s2b_version=0.11.2-ssikssik-0.9.8a
readonly s2b_sha256=6c8cc4ba9ab6e377828f1027d421979367c82a1921bc352eb25f0c204ae15f85
readonly s2b_trt11_sha256=77a00b65246c7f79ca53995e05aca5ee0a1bed9c0a0eb8ee70ade3fdf932cdb4
# Only an explicit offline rollback can select the previous server.
readonly previous_version=0.10.4-ssikssik-0.8
readonly previous_sha256=41a05afa8ec992f2b4923762016a5ee1bb2ec0743489b4dd28b45cc499353823

root=/opt/jetlink
unit=jetlink-server.service
unit_dir=/etc/systemd/system
env_file=/etc/jetlink/server.env
rule=/etc/udev/rules.d/99-jetlink-usb-wakeup.rules
dropin="$unit_dir/$unit.d/10-ssikssik-cache.conf"
awake_script=/usr/local/sbin/jetlink-usbc-awake.py
awake_unit=jetlink-usbc-awake.service
cache=/mnt/data/jetlink

die() { printf '%s\n' "$*" >&2; exit 1; }

# Minor, optional patch, then one optional ASCII letter. Keep 0.9.2z below 0.9.3.
version_rank() {
  local LC_ALL=C letter=0
  [[ $1 =~ ^[0-9]+\.[0-9]+\.[0-9]+-ssikssik-0\.([1-9][0-9]{0,5})(\.([1-9][0-9]{0,5})([a-z]?))?$ ]] || return 1
  if [[ -n ${BASH_REMATCH[4]:-} ]]; then printf -v letter '%d' "'${BASH_REMATCH[4]}"; fi
  printf '%d\n' "$(( (BASH_REMATCH[1] * 1000000 + ${BASH_REMATCH[3]:-0}) * 128 + letter ))"
}

release_version=$latest_version
release_sha256=$latest_sha256
if [[ ${next_prefix_version+x} || ${next_prefix_sha256+x} ]]; then
  [[ -n ${next_prefix_version:-} && ${next_prefix_sha256:-} =~ ^[0-9a-f]{64}$ ]] ||
    die '신규 접두사 버전과 체크섬을 확인하세요.'
  version_rank "$next_prefix_version" >/dev/null || die '신규 접두사 버전 형식이 잘못되었습니다.'
  release_version=$next_prefix_version
  release_sha256=$next_prefix_sha256
elif [[ ${letter_version+x} || ${letter_sha256+x} ]]; then
  [[ ${letter_version:-} =~ [a-z]$ && ${letter_sha256:-} =~ ^[0-9a-f]{64}$ ]] ||
    die '문자 패치 버전과 체크섬을 확인하세요.'
  numeric_rank=$(version_rank "$latest_version") && letter_rank=$(version_rank "$letter_version") &&
    (( letter_rank > numeric_rank )) || die '문자 패치가 현재 숫자 버전보다 최신이어야 합니다.'
  release_version=$letter_version
  release_sha256=$letter_sha256
fi
url="https://github.com/ssikssik/ssikssik-jetson/releases/download/v$release_version"

power_only=0
if [[ $# == 2 && $2 == --power-order-only ]]; then
  power_only=1
  set -- "$1"
fi
s2b=0
if [[ ${2:-} == --s2b ]]; then
  [[ $# == 2 || ( $# == 4 && $3 == --offline ) ]] || die '지원하지 않는 S2b 설치 옵션입니다.'
  s2b=1
  set -- "$1" "${@:3}"
fi
target_version=$release_version
expected_hash=$release_sha256
rollback_noo=0
if [[ $# == 4 && $3 == --offline ]]; then
  case "$2" in
    --noo-v8) : ;;  # Accept the original offline 0.7 installation command.
    --rollback-noo-v8)
      rollback_noo=1
      target_version=$previous_version
      expected_hash=$previous_sha256
      ;;
    *) die '지원하지 않는 서버 설치 옵션입니다.' ;;
  esac
  set -- "$1" "$3" "$4"
fi
archive="jetlink-server-$target_version-linux-aarch64.tar.gz"
offline=
if [[ $# == 3 && $2 == --offline ]]; then
  [[ -n $3 && -d $3 ]] || die '서버 번들이 있는 디렉터리를 지정하세요.'
  offline=$(cd -- "$3" && pwd -P)
  set -- "$1"
fi
[[ ${1:-} == --parked && $# == 1 ]] || die '정차 상태에서 --parked 옵션을 사용하세요. 설치 중 젯링크가 잠시 중단됩니다.'
[[ $EUID == 0 ]] || die 'sudo로 실행하세요.'
[[ $(uname -m) == aarch64 ]] || die 'Jetson ARM64에서 실행하세요.'
l4t=$(dpkg-query -W -f='${Version}' nvidia-l4t-core 2>/dev/null || true)
if [[ $l4t == 39.2.2-* ]]; then
  (( rollback_noo == 0 )) || die 'TensorRT 10용 서버는 JetPack 7.2.2에서 복원할 수 없습니다.'
  if (( power_only == 0 )); then
    version_rank "$trt11_version" >/dev/null || die 'TensorRT 11 서버 버전 형식이 잘못되었습니다.'
    [[ $trt11_sha256 =~ ^[0-9a-f]{64}$ && $trt11_sha256 =~ [1-9a-f] ]] ||
      die 'TensorRT 11 서버 체크섬을 확인하세요.'
  fi
  release_version=$trt11_version
  target_version=$trt11_version
  expected_hash=$trt11_sha256
  archive="jetlink-server-$target_version-linux-aarch64-trt11.tar.gz"
  url="https://github.com/ssikssik/ssikssik-jetson/releases/download/v$release_version"
elif [[ $l4t != 39.2.1-* ]] &&
    ! grep -q '^# R39 (release), REVISION: 2\.1,' /etc/nv_tegra_release; then
  die 'JetPack 7.2.1 또는 7.2.2가 필요합니다.'
fi

if (( s2b )); then
  target_version=$s2b_version
  flavor=linux-aarch64
  expected_hash=$s2b_sha256
  if [[ $l4t == 39.2.2-* ]]; then
    flavor=linux-aarch64-trt11
    expected_hash=$s2b_trt11_sha256
  fi
  [[ $expected_hash =~ ^[0-9a-f]{64}$ ]] || die 'S2b 서버 체크섬을 확인하세요.'
  archive="jetlink-server-$target_version-$flavor.tar.gz"
  url="https://github.com/ssikssik/ssikssik-jetson/releases/download/v$target_version"
fi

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
if [[ -z $offline && $power_only == 0 ]]; then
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
power_order="$unit_dir/$unit.d/30-ssikssik-nvpmodel.conf"
created_power_order=0

install_power_order() {
  # Both units start at boot. Only order them: a Jetlink restart must not
  # re-run the NVIDIA oneshot against an already initialized GPU.
  local expected="$work/nvpmodel.conf"
  printf '[Unit]\nAfter=nvpmodel.service\n' > "$expected"
  if [[ -e $power_order || -L $power_order ]]; then
    [[ -f $power_order && ! -L $power_order ]] && cmp -s "$expected" "$power_order" ||
      die '기존 전력 모드 순서 설정이 다릅니다. 원본을 보존했습니다.'
  else
    install -d -m 0755 "$unit_dir/$unit.d"
    created_power_order=1
    install -m 0644 "$expected" "$power_order"
  fi
  systemctl daemon-reload
  local after
  after=$(systemctl show "$unit" -p After --value)
  [[ " $after " == *" nvpmodel.service "* ]] ||
    die 'Jetlink 시작 순서를 확인하지 못했습니다.'
}

select_release() {
  rm -f -- "$stage/current"
  ln -s -- "$1" "$stage/current"
  mv -Tf -- "$stage/current" "$root/current"
}

install_usbc_awake_guard() {
  local tmp_script="$work/jetlink-usbc-awake.py"
  local tmp_unit="$work/$awake_unit"
  cat > "$tmp_script" <<'PY'
#!/usr/bin/env python3
"""Hold Jetlink's awake lock while the USB-C port has a data partner.

On Jetson Orin NX/Nano (JetPack 7.2.1 / R39.2.1, fusb301), SC7 deep sleep
breaks USB-C OTG SuperSpeed (usb 2-2) re-enumeration, while the onboard
USB-A SuperSpeed hub (2-1) wakes cleanly from SC7 at 5000 Mb/s.

The FUSB301 reports the partner. SINK is the normal comma role, SOURCE
is the reversed role seen during boot. The latter still needs an awake
Jetson to renegotiate. With no USB-C partner, leave USB-A sleep unchanged.
"""
import fcntl
import os
from pathlib import Path
import signal
import sys
import time

FUSB_FTYPE = Path("/sys/bus/i2c/devices/1-0025/fusb301/ftype")
LOCK_PATH = Path("/run/jetlink-awake.lock")
POLL_SEC = 2.0
DETACH_GRACE_SEC = 10.0


def log(msg: str) -> None:
    print(f"{time.strftime('%Y-%m-%dT%H:%M:%S')} {msg}", flush=True)


class CableMonitor:
    def __init__(self) -> None:
        self.last_seen: float | None = None
        self.role: str | None = None

    def attached(self, path: Path, now: float) -> bool:
        try:
            value = path.read_text(encoding="ascii").strip()
        except (OSError, UnicodeError):
            value = ""
        # The role hold deliberately drops CC. Do not open a sleep window
        # during that gap, or hold indefinitely on a missing controller.
        if value in ("SINK(16)", "SOURCE(8)"):
            self.last_seen = now
            self.role = value
        elif self.last_seen is None or now - self.last_seen >= DETACH_GRACE_SEC:
            self.role = None
        return self.role is not None


class AwakeLockGuard:
    def __init__(self, lock_path: Path = LOCK_PATH) -> None:
        self.lock_path = lock_path
        self.fd: int | None = None
        self.inode: int | None = None

    def _same_inode(self) -> bool:
        if self.fd is None or self.inode is None:
            return False
        try:
            return os.stat(self.lock_path).st_ino == self.inode
        except OSError:
            return False

    def acquire(self) -> bool:
        if self.fd is not None and self._same_inode():
            return False
        self.release()
        self.lock_path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(self.lock_path, os.O_CREAT | os.O_RDWR | os.O_CLOEXEC, 0o644)
        try:
            fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
            self.inode = os.fstat(fd).st_ino
            self.fd = fd
            return True
        except OSError:
            os.close(fd)
            raise

    def release(self) -> bool:
        if self.fd is None:
            return False
        fd = self.fd
        self.fd = None
        self.inode = None
        try:
            fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)
        return True


def main() -> int:
    stop = False

    def handle_stop(signum, frame):
        nonlocal stop
        stop = True

    signal.signal(signal.SIGTERM, handle_stop)
    signal.signal(signal.SIGINT, handle_stop)

    guard = AwakeLockGuard(LOCK_PATH)
    monitor = CableMonitor()
    log(f"started (watching {FUSB_FTYPE}, lock {LOCK_PATH})")
    try:
        while not stop:
            previous = monitor.role
            attached = monitor.attached(FUSB_FTYPE, time.monotonic())
            if previous != monitor.role:
                log(f"USB-C partner: {monitor.role or 'absent'}")
            if attached:
                try:
                    if guard.acquire():
                        log("USB-C OTG attached -> held /run/jetlink-awake.lock (SC7 paused on C-to-C)")
                except OSError as exc:
                    log(f"WARNING: failed to acquire {LOCK_PATH}: {exc}")
            else:
                if guard.release():
                    log("USB-C OTG detached -> released /run/jetlink-awake.lock (SC7 enabled for USB-A)")
            time.sleep(POLL_SEC)
    finally:
        if guard.release():
            log("stopped -> released /run/jetlink-awake.lock")
    return 0


if __name__ == "__main__":
    sys.exit(main())
PY

  cat > "$tmp_unit" <<'UNIT'
[Unit]
Description=Hold Jetlink awake lock while a USB-C partner is attached (allow SC7 on USB-A)
After=local-fs.target
Before=jetlink-server.service

[Service]
Type=simple
ExecStart=/usr/bin/python3 -u /usr/local/sbin/jetlink-usbc-awake.py
Restart=on-failure
RestartSec=3

[Install]
WantedBy=multi-user.target
UNIT

  if systemctl list-unit-files jetlink-usb-resume-fix.service >/dev/null 2>&1; then
    systemctl disable --now jetlink-usb-resume-fix.service >/dev/null 2>&1 || true
  fi
  rm -f -- "$unit_dir/jetlink-usb-resume-fix.service" /usr/local/sbin/jetlink-usb-resume-fix.sh

  install -d -m 0755 /usr/local/sbin
  install -m 0755 "$tmp_script" "$awake_script"
  install -m 0644 "$tmp_unit" "$unit_dir/$awake_unit"
  systemctl daemon-reload
  systemctl enable "$awake_unit" >/dev/null 2>&1 || true
  systemctl restart "$awake_unit"
}

cleanup() {
  local status=$?
  trap - EXIT
  set +e
  if (( status != 0 )); then
    if (( created_power_order )); then
      rm -f -- "$power_order"
      systemctl daemon-reload
    fi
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
if (( power_only )); then
  [[ $(systemctl show "$unit" -p LoadState --value) == loaded ]] ||
    die '기존 Jetlink 서비스가 없습니다.'
  systemctl is-enabled --quiet nvpmodel.service ||
    die '부팅 시 nvpmodel 서비스가 활성화돼 있어야 합니다.'
  install_power_order
  printf '%s\n' '다음 부팅부터 전력 모드 설정 후 Jetlink가 시작됩니다.'
  exit 0
fi

# Check under the install lock, before downloading or unpacking anything.
active=
if [[ -f $root/current/VERSION ]]; then active=$(<"$root/current/VERSION"); fi
if (( rollback_noo )); then
  [[ $active == "$release_version" ]] || die '현재 배포 버전에서만 이전 서버로 복원할 수 있습니다.'
elif [[ $active =~ ^[0-9]+\.[0-9]+\.[0-9]+-ssikssik-0\. ]]; then
  target_revision=$(version_rank "$target_version") && revision=$(version_rank "$active") ||
    die '서버 버전 형식을 확인할 수 없습니다.'
  # A user explicitly selecting S2b can replace the superseded preview.
  if ! (( s2b )) || [[ $active != 0.11.2-ssikssik-0.9.9 || $target_version != 0.11.2-ssikssik-0.9.8a ]]; then
    (( revision <= target_revision )) || die '설치된 서버가 더 최신입니다. 기존 서버를 유지합니다.'
  fi
fi

for file in "$archive" "$archive.sha256"; do
  if [[ -n $offline ]]; then
    cp -- "$offline/$file" "$file"
    continue
  fi
  curl --proto '=https' --proto-redir '=https' -fLSs --retry 3 --connect-timeout 15 -o "$file" "$url/$file"
done
read -r published_hash published_name < "$archive.sha256"
[[ $published_hash == "$expected_hash" && $published_name == "$archive" ]] || die '릴리스 체크섬이 스크립트의 고정 체크섬과 다릅니다.'
printf '%s  %s\n' "$expected_hash" "$archive" | sha256sum -c -

install -d -m 0755 "$root"
stage=$(mktemp -d "$root/.n16-install.XXXXXXXX")
tar -xzf "$archive" --no-same-owner --no-same-permissions -C "$stage"
bundle="$stage/${archive%.tar.gz}"
server="$bundle/bin/jetlink-server"
[[ $("$server" --version) == "$target_version" ]] || die '서버 번들의 버전이 맞지 않습니다.'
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
# Both JetPack builds share one version. After a JetPack upgrade the installed
# directory is the other build: replace it, but keep `current` usable throughout.
installed="$root/$target_version"
kept="$target_version-previous"
if [[ -d $installed && ! -L $installed ]] && cmp -s "$bundle/VERSION" "$installed/VERSION" &&
    [[ -e $bundle/bin/jetpack-7.2.2 && ! -e $installed/bin/jetpack-7.2.2 ||
       ! -e $bundle/bin/jetpack-7.2.2 && -e $installed/bin/jetpack-7.2.2 ]]; then
  if [[ $(readlink -f "$root/current") == "$(readlink -f "$installed")" ]]; then
    cp -a -- "$installed" "$stage/kept"
    rm -rf -- "${root:?}/$kept"
    mv -T -- "$stage/kept" "$root/$kept"
    sync -f "$root"
    select_release "$kept"
    previous=$kept
  fi
  mv -T -- "$installed" "$stage/replaced"
fi
if [[ -e $root/$target_version || -L $root/$target_version ]]; then
  [[ ! -L $root/$target_version && -d $root/$target_version ]] &&
    cmp -s "$bundle/VERSION" "$root/$target_version/VERSION" &&
    diff -qr --no-dereference -x __pycache__ "$bundle/bin" "$root/$target_version/bin" ||
    die '같은 버전 디렉터리의 파일이 번들과 다릅니다. 기존 파일을 보존했습니다.'
else
  mv -T -- "$bundle" "$root/$target_version"
fi

if [[ -z $previous ]]; then
  install -d -m 0755 "$cache" /etc/jetlink "$unit_dir/$unit.d"
  created_env=1
  printf 'JETLINK_CACHE_DIR=%s\nJETLINK_SLEEP_AFTER=300\nJETLINK_STATUS_PORT=0\n' "$cache" > "$env_file"
  created_unit=1
  install -m 0644 "$root/$target_version/share/jetlink/systemd/$unit" "$unit_dir/$unit"
  if [[ ! -e $rule && ! -L $rule ]]; then
    created_rule=1
    install -m 0644 "$root/$target_version/share/jetlink/udev/${rule##*/}" "$rule"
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
fi
install_power_order

switched=1
select_release "$target_version"
if [[ -z $previous ]]; then
  fresh_started=1
  systemctl enable --now "$unit"
else
  systemctl restart "$unit"
fi
for ((attempt=0; attempt<15; attempt++)); do
  pid=$(systemctl show "$unit" -p MainPID --value)
  if [[ $pid =~ ^[1-9][0-9]*$ && $(readlink -f "/proc/$pid/exe") == "$root/$target_version/bin/jetlink-server" ]]; then
    sleep 3
    if systemctl is-active --quiet "$unit" && [[ $(systemctl show "$unit" -p MainPID --value) == "$pid" ]]; then
      install_usbc_awake_guard
      if (( rollback_noo )); then
        /usr/bin/python3 -I -B -u "$root/$release_version/bin/noo-v8/auto_helper.py" --parked --restore-legacy
      fi
      # The other JetPack's build cannot run here any more.
      rm -rf -- "${root:?}/$kept"
      printf 'ssikssik Jetlink 서버 설치 완료 (%s)\n' "$target_version"
      exit 0
    fi
  fi
  sleep 1
done
die '새 Jetlink 서버가 안정적으로 실행되지 않아 설치를 되돌립니다.'
