#!/bin/bash
# The helper and the CLI share the GPU with JetLink even with an isolated cache.
idle_gpu() {
  local load i
  for i in {1..10}; do
    read -r load </sys/devices/platform/bus@0/17000000.gpu/load || return 1
    [[ $load =~ ^[0-9]+$ && $load -lt 50 ]] || {
      echo '젯슨 GPU가 사용 중입니다. 기존 추론이 끝난 뒤 다시 검사하세요.' >&2
      return 1
    }
    sleep .2
  done
}
