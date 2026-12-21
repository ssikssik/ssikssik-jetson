#!/bin/bash
# Read only the prepared Springbok model and its matching Orin engine.
set -euo pipefail
umask 077
[[ $EUID == 0 && $# == 1 && $1 == --parked ]] || {
  echo 'P단 정차와 시동 꺼짐을 확인하고 sudo로 --parked 옵션을 지정하세요.' >&2
  exit 1
}
bin=/opt/jetlink/current/bin/jetlink-server
source_dir=/mnt/data/jetlink
sha=74830595ed4276e9b897b3a38bb214f93fa58e684e1d1ccd3ee47241813e8be9
prefix=${sha:0:16}
engine=$prefix.trt10.16.2.10.Orin-sm87
[[ $("$bin" --version) =~ ^0\.10\.4-ssikssik-0\.[78]$ ]]
systemctl is-active --quiet ssikssik-noo-v8.service
worker=$(systemctl show -p MainPID --value ssikssik-noo-v8.service)
[[ $worker =~ ^[1-9][0-9]*$ ]]
source "$(dirname -- "$0")/idle-gpu.sh"
idle_gpu
work=$(mktemp -d /mnt/data/.noo-v8-test.XXXXXXXX)
trap 'rm -rf -- "$work"' EXIT
mkdir "$work/engines" "$work/models"
cp -- "$source_dir/models/$prefix.onnx" "$work/models/"
echo "$sha  $work/models/$prefix.onnx" | sha256sum -c -
cp -- "$source_dir/engines/$engine.plan" "$source_dir/engines/$engine.json" "$work/engines/"
unset SSIKSSIK_NOO_V8_PROBE_DIAGNOSTIC SSIKSSIK_NOO_V8_PROBE_SOCKET
export SSIKSSIK_NOO_V8_PROBE=1 HOME="$work" CUDA_CACHE_PATH="$work/cuda" TMPDIR="$work"
idle_gpu
timeout --foreground 165 "$bin" bench --cache "$work" --backend trt --seconds 120 --frame-skip 4 --sha256 "$sha" 2>&1 | tee "$work/report"
grep -Eq "^model $prefix, 240[01] frames at 20 Hz over 120 s$" "$work/report"
grep -Fq '4 warmup frames excluded (45 ms total, 20 ms helper)' "$work/report"
[[ $(systemctl show -p MainPID --value ssikssik-noo-v8.service) == "$worker" ]]
echo '정차 중 서버와 보조 서비스의 합성 입력 동시 추론을 확인했습니다.'
