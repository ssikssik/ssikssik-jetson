#!/bin/bash
# Bench an isolated copy of the integrated engine. Never change the active pick.
set -euo pipefail
export LC_ALL=C
umask 077
[[ $EUID == 0 && ( $# == 1 || $# == 2 ) && $1 == --parked ]] || {
  echo 'P단 정차와 시동 꺼짐을 확인하고 sudo로 --parked 옵션을 지정하세요.' >&2
  exit 1
}
bin=/opt/jetlink/current/bin/jetlink-server
source_dir=/mnt/data/jetlink
sha=0e42a00ec008efcce119cbafecf3f4924102316671b2625ca919a4bf8f5ba030
prefix=${sha:0:16}
runtime=${2:-10.16.2.10}
[[ $runtime == 10.16.2.10 || $runtime == 11.4.1.31 ]]
engine=$prefix.trt$runtime.Orin-sm87
[[ $("$bin" --version) =~ ^[0-9]+\.[0-9]+\.[0-9]+-ssikssik-0\.9\.[1-9][0-9]{0,5}[a-z]?$ ]]
legacy_stopped() {
  for unit in ssikssik-noo-v8.{service,socket}; do
    if systemctl is-active --quiet "$unit"; then
      echo "이전 보조 서비스가 실행 중입니다." >&2
      return 1
    fi
  done
}
legacy_stopped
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
grep -Fq 'NOO v8 integrated (+166), synthetic route, 4 warmup frames excluded (45 ms total)' "$work/report"
legacy_stopped
echo '정차 중 통합 NOO v8 엔진의 합성 입력 추론을 확인했습니다.'
