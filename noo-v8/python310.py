"""Private Linux ARM64 interpreter for NVIDIA's cp310 TensorRT bindings."""
from pathlib import Path
import runpy
import subprocess
import sys
import tarfile

# System libraries come only from the Jetson BSP. Never install a second
# driver, copy its libraries into rt/lib or change the global loader path.
SYSTEM_PATHS = ('/usr/lib/aarch64-linux-gnu/nvidia',)
BASE_ENV = {'PATH': '/usr/bin:/bin', 'LANG': 'C.UTF-8', 'OPENBLAS_NUM_THREADS': '1'}


def install(stage, files, cache, fetch):
  paths = []
  for entry in files:
    path = stage / entry['url'].rsplit('/', 1)[1]
    fetch(entry, path, cache)
    paths.append(path)
  archive, *wheels = paths
  if not hasattr(tarfile, 'data_filter'):
    raise RuntimeError('안전한 압축 해제를 지원하는 Python이 필요합니다.')
  with tarfile.open(archive, 'r:gz') as tar:
    if any(Path(member.name).parts[:1] != ('python',) for member in tar):
      raise ValueError('Python 설치 경로가 올바르지 않습니다.')
    tar.extractall(stage, filter='data')
  interpreter = stage / 'python/bin/python3.10'
  subprocess.run([interpreter, '-I', '-B', '-m', 'pip', '--isolated', '--disable-pip-version-check',
                  'install', '--no-cache-dir', '--no-index', '--no-compile', '--no-deps', *wheels],
                 cwd=stage, env=BASE_ENV, check=True)


CHECK = r"""
import ctypes
from pathlib import Path
import platform
import sys

root = Path.cwd()
sys.path[:0] = [str(root / 'lib'), str(root / 'rt/python')]
if platform.machine() != 'aarch64' or sys.version_info[:2] != (3, 10):
  raise RuntimeError('ARM64 Python 3.10이 필요합니다.')
for name in ('libnvos.so', 'libcuda.so.1', 'libnvcudla.so', 'libcudart.so.12'):
  ctypes.CDLL(name)

import numpy
import tensorrt
from cuda import cudart
from jetlink import noo_math, plan_warmup
from jetlink.server.backends import base
from jetlink.server.backends.trt import device_state, state_buffers
from jetlink.server.backends.trt.engine import TrtEngine

error, version = cudart.cudaRuntimeGetVersion()
if (tensorrt.__version__ != '10.3.0' or numpy.__version__ != '1.26.4' or
    error != cudart.cudaError_t.cudaSuccess or version != 12060):
  raise RuntimeError('TensorRT, NumPy, CUDA 버전이 맞지 않습니다.')
loaded = {Path(line.split(None, 5)[5]) for line in Path('/proc/self/maps').read_text().splitlines()
          if len(line.split(None, 5)) == 6 and ' r-xp ' in line}
for name in ('libnvinfer.so.10', 'libnvinfer_plugin.so.10', 'libnvonnxparser.so.10',
             'libnvdla_compiler.so', 'libcudla.so.1', 'libcudart.so.12'):
  if root / 'rt/lib' / name not in loaded:
    raise RuntimeError(f'격리된 런타임을 불러오지 못했습니다. {name}')
print('NOO v8 ARM64 Python 3.10, TensorRT 10.3, CUDA 12.6 모듈 확인 완료')
"""


def verify(stage):
  env = {**BASE_ENV, 'LD_LIBRARY_PATH': ':'.join([str(stage / 'rt/lib'), *SYSTEM_PATHS])}
  subprocess.run([stage / 'python/bin/python3.10', '-I', '-B', '-c', CHECK], env=env, cwd=stage, check=True)


if __name__ == '__main__':
  runpy.run_path(str(Path(__file__).with_name('prepare.py')))['main'](['--python310', *sys.argv[1:]])
