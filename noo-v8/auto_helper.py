"""Prepare a verified Springbok NOO v8 engine without changing the active JetLink model."""
from __future__ import annotations

import contextlib
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request


HERE = Path(__file__).resolve().parent
ROOT = Path('/opt/ssikssik-noo-v8')
CACHE = Path('/mnt/data/jetlink')
BIN = Path('/opt/jetlink/current/bin/jetlink-server')
UNITS = Path('/etc/systemd/system')
SERVICE = 'ssikssik-noo-v8.service'
SOCKET = 'ssikssik-noo-v8.socket'
MARKER = 'verified-version'
REVISION = 3
RESTORE = 'before-integrated.json'
RECEIPT = 'verified-files.json'
SHA = '0e42a00ec008efcce119cbafecf3f4924102316671b2625ca919a4bf8f5ba030'
SIZE = 840876760
SHARE = '33d2f48cb5ba46248013b81e15423954'
URL = f'https://lunabox.myqnapcloud.com/share.cgi?ssid={SHARE}&fid={SHARE}&open=normal&ep='
MODEL = f'models/{SHA[:16]}.onnx'
ENGINE = f'engines/{SHA[:16]}.trt10.16.2.10.Orin-sm87'
FILES = (MODEL, ENGINE + '.plan', ENGINE + '.json')
cancelled = False

class Deferred(Exception):
  """An operation that can be attempted again at the next parked update."""


def cancel(*_):
  # Do not throw in the middle of a rename or while Popen is acquiring a PID.
  global cancelled
  cancelled = True


def checkpoint():
  if cancelled:
    raise Deferred('주차 확인이 중단되었습니다.')


def run(*args, timeout, env=None):
  """Only the short-lived work gets a process group. No signal reaches the serving host."""
  checkpoint()
  proc = subprocess.Popen(args, start_new_session=True, stdin=subprocess.DEVNULL, env=env)
  deadline = time.monotonic() + timeout
  try:
    while proc.poll() is None:
      checkpoint()
      if time.monotonic() >= deadline:
        raise Deferred('작업 시간 초과')
      try:
        proc.wait(.2)
      except subprocess.TimeoutExpired:
        pass
    checkpoint()
    if proc.returncode == 75:
      raise Deferred('설치 조건을 다시 확인하세요.')
    if proc.returncode:
      raise subprocess.CalledProcessError(proc.returncode, args)
  finally:
    if proc.returncode is None:
      # Terminate the entire build/download/bench pipeline, including any subprocesses.
      with contextlib.suppress(ProcessLookupError):
        os.killpg(proc.pid, signal.SIGTERM)
      with contextlib.suppress(subprocess.TimeoutExpired):
        proc.wait(.5)
      with contextlib.suppress(ProcessLookupError):
        os.killpg(proc.pid, signal.SIGKILL)
      proc.wait(3)


def system(*args, required=True):
  try:
    return subprocess.run(['/usr/bin/systemctl', *args], check=required, timeout=8).returncode == 0
  except (OSError, subprocess.TimeoutExpired):
    if required:
      raise
    return False


def idle(retries=0):
  for attempt in range(retries + 1):
    try:
      run('/bin/bash', '-c', 'source "$1"; idle_gpu || exit 75', 'check', HERE / 'idle-gpu.sh', timeout=5)
      return
    except Deferred:
      checkpoint()
      if attempt == retries:
        raise
      time.sleep(.5)


def secure(path, directory=False):
  st = path.lstat()
  valid = stat.S_ISDIR(st.st_mode) if directory else stat.S_ISREG(st.st_mode)
  if not valid or st.st_uid != os.geteuid() or st.st_mode & 0o022:
    raise ValueError(f'안전하지 않은 경로  {path}')
  return st


def digest(path):
  secure(path)
  with path.open('rb') as stream:
    sha = hashlib.sha256()
    while block := stream.read(1 << 20):
      checkpoint()
      sha.update(block)
    return sha.hexdigest()


def present(path):
  if path.is_symlink():
    raise ValueError(f'심볼릭 링크  {path}')
  return path.exists() and secure(path).st_size > 0


def cache_ready():
  return all(present(CACHE / name) for name in FILES) and (CACHE / MODEL).stat().st_size == SIZE


def receipt():
  # A verified plan cannot silently be swapped for a newly built or truncated plan.
  result = {}
  for name in FILES:
    st = secure(CACHE / name)
    result[name] = [st.st_dev, st.st_ino, st.st_ctime_ns, st.st_size]
  return result


def download(dest):
  # The share is a direct HTTPS binary response. Reject HTML, redirects and partial files.
  class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
      raise ValueError('다운로드 경로 변경')

  try:
    with urllib.request.build_opener(NoRedirect()).open(URL, timeout=90) as src, dest.open('xb') as out:
      if src.status != 200 or int(src.headers.get('Content-Length', SIZE)) != SIZE:
        raise ValueError('통합 모델 크기 불일치')
      while block := src.read(1 << 20):
        if out.tell() + len(block) > SIZE:
          raise ValueError('통합 모델 용량 초과')
        out.write(block)
      if out.tell() != SIZE:
        raise ValueError('통합 모델 다운로드 중단')
  except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
    print(f'젯슨 인터넷 연결을 확인하세요. {type(exc).__name__}', file=sys.stderr)
    sys.exit(75)


def stage(dest):
  run('/usr/bin/python3', '-I', '-B', '-u', '-c',
      'import runpy,sys,pathlib; runpy.run_path(sys.argv[1])["download"](pathlib.Path(sys.argv[2]))',
      HERE / 'auto_helper.py', dest, timeout=600)


def ensure_engine(work):
  model = CACHE / MODEL
  if present(model):
    if digest(model) != SHA:
      raise ValueError('기존 통합 모델의 해시가 다릅니다. 덮어쓰지 않습니다.')
  else:
    model = work / 'springbock_noo_v8_r2.onnx'
    stage(model)
    if digest(model) != SHA:
      raise ValueError('통합 모델 해시 불일치')
  idle()
  cache = work / 'cache'
  cache.mkdir()
  # Bound allocator retention while compiling on an 8 GiB Orin NX. Keep
  # these settings private to the builder, including during a live upgrade.
  env = dict(os.environ, MALLOC_ARENA_MAX='2', MALLOC_TRIM_THRESHOLD_='131072', CUDA_MODULE_LOADING='LAZY')
  run(BIN, 'build', model, '--frame-skip', '4', '--backend', 'trt', '--cache', cache, timeout=1500, env=env)
  if digest(cache / MODEL) != SHA or not all(present(cache / name) for name in FILES[1:]):
    raise ValueError('통합 엔진 생성 실패')
  # Do not import the temporary pick.json or last-loaded.json into the serving cache.
  for name in FILES:
    if name == MODEL and (CACHE / MODEL).exists():
      continue
    (cache / name).replace(CACHE / name)


def atomic(name, value):
  with tempfile.NamedTemporaryFile(dir=ROOT, mode='w', delete=False) as out:
    tmp = Path(out.name)
    try:
      json.dump(value, out)
      out.write('\n')
      out.flush()
      os.fsync(out.fileno())
      tmp.replace(ROOT / name)
    finally:
      tmp.unlink(missing_ok=True)


def legacy_state():
  service = present(UNITS / SERVICE)
  sock = present(UNITS / SOCKET)
  if service != sock or (service and not present(ROOT / 'noo_worker.py')):
    raise ValueError('기존 NOO v8 설치가 불완전합니다.')
  if not service:
    return [False, False, False]
  return [system('is-enabled', '--quiet', SERVICE, required=False),
          system('is-active', '--quiet', SOCKET, required=False),
          system('is-active', '--quiet', SERVICE, required=False)]


def resume(state):
  enabled, sock, running = state
  if enabled:
    system('enable', SERVICE)
  if running:
    system('start', SERVICE)
  elif sock:
    system('start', SOCKET)


def restore_legacy():
  # The parent installer still holds the server lock during an explicit rollback.
  if not ROOT.exists():
    return
  secure(ROOT, directory=True)
  marker = ROOT / MARKER
  if present(ROOT / RESTORE):
    prior = json.loads((ROOT / RESTORE).read_text())
    if (prior['revision'] not in (0, 1) or len(prior['state']) != 3
        or not all(isinstance(x, bool) for x in prior['state'])):
      raise ValueError('이전 설치 기록 오류')
    resume(prior['state'])
    if prior['revision'] == 1:
      atomic(MARKER, 1)
    else:
      marker.unlink(missing_ok=True)
    (ROOT / RESTORE).unlink()
  elif present(marker) and marker.read_text().strip() in ('2', str(REVISION)):
    marker.unlink()
  (ROOT / RECEIPT).unlink(missing_ok=True)
  if not any(ROOT.iterdir()):
    ROOT.rmdir()


def update():
  for path in (ROOT.parent, UNITS, CACHE.parent, CACHE):
    secure(path, directory=True)
  for path in (CACHE / 'models', CACHE / 'engines', ROOT):
    path.mkdir(mode=0o755, exist_ok=True)
    secure(path, directory=True)
  if any(ROOT.iterdir()) and not any(present(ROOT / name) for name in ('noo_worker.py', MARKER, RESTORE, RECEIPT)):
    raise ValueError('기존 설치를 확인할 수 없습니다.')
  marker = ROOT / MARKER
  version = int(marker.read_text()) if present(marker) else 0
  if version not in (0, 1, 2, REVISION):
    raise ValueError('지원하지 않는 NOO v8 설치 버전')
  state = legacy_state()
  verified = (version == REVISION and cache_ready() and present(ROOT / RECEIPT)
              and json.loads((ROOT / RECEIPT).read_text()) == receipt())
  if verified and not any(state):
    return
  if not verified and shutil.disk_usage(CACHE).free < 12 << 30:
    raise Deferred('젯슨 저장 공간 부족')
  idle(retries=10)
  if not present(ROOT / RESTORE):
    atomic(RESTORE, {'revision': 1 if version == 1 else 0, 'state': state})
  try:
    if any(state):
      system('stop', SOCKET, SERVICE)
    checkpoint()
    if not verified:
      # Never serve a replaced engine under an earlier verification.
      if version == REVISION:
        marker.unlink()
      with tempfile.TemporaryDirectory(dir=CACHE, prefix='.noo-integrated-') as directory:
        ensure_engine(Path(directory))
      before = receipt()
      run('/bin/bash', HERE / 'check-inference.sh', '--parked', timeout=190)
      if receipt() != before:
        raise ValueError('검사 중 통합 모델이 변경되었습니다.')
      atomic(RECEIPT, before)
    checkpoint()
    if state[0]:
      system('disable', SERVICE)
    if any(legacy_state()):
      raise RuntimeError('이전 보조 서비스를 중지하지 못했습니다.')
    checkpoint()
    atomic(MARKER, REVISION)
    checkpoint()
  except BaseException:
    if not verified:
      # The 0.9 engine and model have distinct names and remain valid on failure.
      if version in (1, 2):
        atomic(MARKER, version)
      else:
        marker.unlink(missing_ok=True)
    resume(state)
    raise


def acquire(lock, timeout):
  # The freshly restarted USB host can answer before install-n16.sh finishes
  # its health check. Let that transaction commit or roll back under the lock.
  deadline = time.monotonic() + timeout
  while True:
    checkpoint()
    try:
      fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
      return
    except BlockingIOError:
      if time.monotonic() >= deadline:
        raise Deferred('다른 설치 작업 진행 중')
      time.sleep(.2)


def check_server():
  if (BIN.resolve(strict=True).parent / 'noo-v8' != HERE or
      not re.fullmatch(rb'[0-9]+\.[0-9]+\.[0-9]+-ssikssik-0\.9\.[1-9][0-9]{0,5}[a-z]?',
                           subprocess.check_output([BIN, '--version'], timeout=4).strip())):
    raise Deferred('설치 중 JetLink 서버 변경')


def main():
  rollback = sys.argv[1:] == ['--parked', '--restore-legacy']
  if os.geteuid() or (not rollback and sys.argv[1:] != ['--parked']):
    raise ValueError('관리자 권한 및 주차 확인이 필요합니다.')
  os.umask(0o022)
  signal.signal(signal.SIGTERM, cancel)
  signal.signal(signal.SIGINT, cancel)
  if (os.uname().machine != 'aarch64' or not Path('/etc/nv_tegra_release').read_text().startswith('# R39 (release), REVISION: 2.1,')
      or not subprocess.check_output(['dpkg-query', '-W', '-f=${Version}', 'libnvinfer10'], timeout=4).startswith(b'10.16.2.10-')):
    raise ValueError('지원하지 않는 JetLink 플랫폼입니다.')
  if rollback:
    # Only the offline server installer invokes this after switching back to 0.8.
    if (not os.path.samestat(os.fstat(9), os.stat('/run/lock/ssikssik-n16-install.lock'))
        or subprocess.check_output([BIN, '--version'], timeout=4).strip() != b'0.10.4-ssikssik-0.8'):
      raise ValueError('기존 서버 복원 상태를 확인할 수 없습니다.')
    with open('/run/ssikssik-noo-v8.lock', 'a') as helper:
      acquire(helper, timeout=0)
      restore_legacy()
    return
  with open('/run/lock/ssikssik-n16-install.lock', 'a') as server, open('/run/ssikssik-noo-v8.lock', 'a') as helper:
    acquire(server, timeout=30)
    acquire(helper, timeout=0)
    check_server()
    checkpoint()
    update()


if __name__ == '__main__':
  try:
    main()
  except Deferred as exc:
    print(exc, file=sys.stderr)
    sys.exit(75)
