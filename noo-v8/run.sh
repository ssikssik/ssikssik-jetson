#!/bin/bash
set -euo pipefail
cd /opt/ssikssik-noo-v8
unset PYTHONHOME LD_PRELOAD
export LD_LIBRARY_PATH="$PWD/rt/lib:/usr/lib/aarch64-linux-gnu/nvidia"
export PYTHONPATH="$PWD/lib:$PWD/rt/python"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 CUDA_CACHE_DISABLE=1
exec /usr/bin/uclampset -m 640 "$PWD/python/bin/python3.10" -s -B -u "$PWD/noo_worker.py" "$@"
