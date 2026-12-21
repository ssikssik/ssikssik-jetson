"""Prepare a verified, isolated NOO v8 runtime. Never install system packages."""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import runpy
import shutil
import stat
import subprocess
import tarfile
import tempfile
import urllib.request
from urllib.parse import urlsplit


ROOT = Path('/opt/ssikssik-noo-v8')
MANIFEST_SHA = '456550e095a6c99e4a8ada4ec6b88b1dd4c47c9e22427fd718ff53394a222a64'
MODULES = ('noo_math.py', 'plan_warmup.py', 'server/backends/base.py',
           'server/backends/trt/cudart.py', 'server/backends/trt/engine.py',
           'server/backends/trt/state_buffers.py', 'server/backends/trt/device_state.py')
JETLINK = 'third_party/jetlink/'
COMMON = {
  JETLINK + 'LICENSE': 'lib/jetlink/LICENSE',
  **{JETLINK + 'jetlink/' + name: 'lib/jetlink/' + name for name in MODULES},
  **{JETLINK + 'jetlink/' + name: 'plans/' + name for name in ('turn.plan', 'curb.plan')},
}
CUDA = 'usr/local/cuda-12.6/targets/aarch64-linux/lib/'
LIB = 'usr/lib/aarch64-linux-gnu/'
PYTHON = 'usr/lib/python3.10/dist-packages/'
TRT = {
  CUDA + 'libcudart.so.12.6.68': 'lib/libcudart.so.12',
  CUDA + 'libcudla.so.1.0.0': 'lib/libcudla.so.1',
  LIB + 'nvidia/libnvdla_compiler.so': 'lib/libnvdla_compiler.so',
  **{LIB + name + '.so.10.3.0': 'lib/' + name + '.so.10' for name in
     ('libnvinfer', 'libnvinfer_plugin', 'libnvinfer_vc_plugin', 'libnvonnxparser')},
  **{PYTHON + 'tensorrt/' + name: 'python/tensorrt/' + name for name in ('__init__.py', 'tensorrt.so')},
  PYTHON + 'tensorrt-10.3.0.dist-info/LICENSE.txt': 'share/tensorrt/LICENSE.txt',
  'usr/share/doc/nvidia-l4t-dla-compiler/LICENSE.nvdla.gz': 'share/nvidia-l4t-dla-compiler/LICENSE.nvdla.gz',
}


def manifest():
  data = Path(__file__).with_name('artifacts.json').read_bytes()
  if hashlib.sha256(data).hexdigest() != MANIFEST_SHA:
    raise ValueError('NOO v8 다운로드 목록이 변경되었습니다.')
  return json.loads(data)


class SecureRedirect(urllib.request.HTTPRedirectHandler):
  def redirect_request(self, req, fp, code, msg, headers, newurl):
    if urlsplit(newurl).scheme != 'https':
      raise ValueError('HTTPS 다운로드가 필요합니다.')
    return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(entry, target, cache):
  url = entry['url']
  name = url.rsplit('/', 1)[1]
  print(f'NOO v8 파일 검사 중  {name}', flush=True)
  if cache is None:
    if urlsplit(url).scheme != 'https':
      raise ValueError('HTTPS 다운로드가 필요합니다.')
    source = urllib.request.build_opener(SecureRedirect()).open(url, timeout=90)
  else:
    # Browsers decode the "+" in the standalone Python filename.
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    try:
      fd = os.open(cache / name, flags)
    except FileNotFoundError:
      if '%2B' not in name:
        raise
      fd = os.open(cache / name.replace('%2B', '+'), flags)
    if not stat.S_ISREG(os.fstat(fd).st_mode):
      os.close(fd)
      raise ValueError(f'일반 파일이 아닙니다. {name}')
    source = os.fdopen(fd, 'rb')
  # Never unpack directly from a mutable external cache, even after checking it.
  remaining = entry['size']
  digest = hashlib.sha256()
  with source, target.open('xb') as out:
    while block := source.read(min(1 << 20, remaining + 1)):
      remaining -= len(block)
      if remaining < 0:
        raise ValueError(f'파일이 너무 큽니다. {name}')
      digest.update(block)
      out.write(block)
  if remaining or digest.hexdigest() != entry['sha256']:
    raise ValueError(f'파일 크기 또는 SHA256 불일치  {name}')


def extract(stream, directory, wanted, found):
  # Only literal, preselected destination paths are created. Ignore all other
  # contents including package hooks, symlinks and upstream launcher scripts.
  with tarfile.open(fileobj=stream, mode='r|*') as archive:
    for item in archive:
      name = item.name.removeprefix('./')
      if name not in wanted:
        continue
      if name in found or not item.isfile() or item.size <= 0:
        raise ValueError(f'비정상적인 압축 항목  {name}')
      dest = directory / wanted[name]
      dest.parent.mkdir(mode=0o755, parents=True, exist_ok=True)
      with archive.extractfile(item) as source, dest.open('xb') as out:
        shutil.copyfileobj(source, out, 1 << 20)
      found.add(name)


def require_all(wanted, found):
  missing = set(wanted) - found
  if missing:
    raise ValueError(f'누락된 항목  {sorted(missing)}')


def common(stage, catalog, cache):
  package = stage / 'bundle.tar.gz'
  fetch(catalog['bundle'], package, cache)
  found = set()
  with package.open('rb') as stream:
    extract(stream, stage, COMMON, found)
  require_all(COMMON, found)
  # Keep imports local without executing the full server's package initializers.
  folder = stage / 'lib/jetlink/server/backends/trt'
  while folder != stage / 'lib':
    (folder / '__init__.py').touch()
    folder = folder.parent


def trt103(stage, catalog, cache):
  wanted = TRT.copy()
  found = set()
  package = stage / 'runtime.deb'
  for entry in catalog['trt103']:
    fetch(entry, package, cache)
    name = entry['url'].rsplit('/', 1)[1].split('_')[0]
    wanted[f'usr/share/doc/{name}/copyright'] = f'share/{name}/copyright'
    # dpkg-deb understands both XZ and Zstandard. Never run dpkg -i or package scripts.
    with subprocess.Popen(['/usr/bin/dpkg-deb', '--fsys-tarfile', package], stdout=subprocess.PIPE) as deb:
      with deb.stdout:
        extract(deb.stdout, stage / 'rt', wanted, found)
        while deb.stdout.read(1 << 20):  # consume trailing tar padding before wait()
          pass
      if deb.wait() != 0:
        raise RuntimeError(f'런타임 압축 해제 실패  {name}')
    package.unlink()
  require_all(wanted, found)


def publish(root, stage, names):
  # The enclosing installer stops the service while replacing its private files.
  moved = []
  installed = []
  try:
    for name in names:
      dest = root / name
      old = stage / ('old-' + name)
      if dest.is_symlink() or (dest.exists() and not dest.is_dir()):
        raise ValueError(f'잘못된 설치 위치  {dest}')
      if dest.exists():
        dest.rename(old)
        moved.append((old, dest))
      (stage / name).rename(dest)
      installed.append(dest)
  except BaseException:
    for dest in reversed(installed):
      dest.rename(stage / dest.name)
    for old, dest in reversed(moved):
      old.rename(dest)
    raise


def prepare(root, mode, cache):
  catalog = manifest()
  with tempfile.TemporaryDirectory(dir=root, prefix='.prepare-') as temp:
    stage = Path(temp)
    names = []
    if mode in ('common', 'all'):
      common(stage, catalog, cache)
      names.extend(['lib', 'plans'])
    if mode in ('trt103', 'all'):
      trt103(stage, catalog, cache)
      names.append('rt')
    if mode in ('python310', 'all'):
      # Resolve only the sibling script, even when started with python3 -I.
      py = runpy.run_path(str(Path(__file__).with_name('python310.py')))
      py['install'](stage, catalog['python310'], cache, fetch)
      names.append('python')
      if mode == 'all':
        py['verify'](stage)
    if not names:
      raise ValueError('알 수 없는 설치 모드입니다.')
    publish(root, stage, names)


def main(argv=None):
  parser = argparse.ArgumentParser()
  mode = parser.add_mutually_exclusive_group(required=True)
  for name in ('common', 'trt103', 'python310', 'all'):
    mode.add_argument('--' + name, dest='mode', action='store_const', const=name)
  parser.add_argument('--cache', type=Path, help='사전 다운로드한 파일만 사용')
  args = parser.parse_args(argv)
  if os.geteuid() != 0:
    parser.error('관리자 권한이 필요합니다.')
  os.umask(0o022)
  for path in (*reversed(ROOT.parents), ROOT):
    if path == ROOT:
      path.mkdir(mode=0o755, exist_ok=True)
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
      raise ValueError(f'안전하지 않은 설치 경로  {path}')
  fd = os.open(ROOT, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
  try:
    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    prepare(ROOT, args.mode, args.cache)
  finally:
    os.close(fd)


if __name__ == '__main__':
  main()
