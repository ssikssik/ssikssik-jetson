"""Prepare a verified Springbok NOO v8 engine without changing the active JetLink model."""
from __future__ import annotations

import contextlib
import fcntl
import hashlib
import http.client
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
TRT10 = '10.16.2.10'
TRT11 = '11.4.1.31'
ENGINE = f'engines/{SHA[:16]}.trt{TRT10}.Orin-sm87'
FILES = (MODEL, ENGINE + '.plan', ENGINE + '.json')
PARTIAL = f'.noo-v8-{SHA[:16]}.part'
PROGRESS_FD = 'SSIKSSIK_NOO_PROGRESS_FD'
CHECK_SECONDS = 150  # Copying the engine, loading it and the fixed 120 s bench.
cancelled = False
progress_fd = None
reported = None

class Deferred(Exception):
  """An operation that can be attempted again at the next parked update."""


def cancel(*_):
  # Do not throw in the middle of a rename or while Popen is acquiring a PID.
  global cancelled
  cancelled = True


def checkpoint():
  if cancelled:
    raise Deferred('주차 확인이 중단되었습니다.')


def progress(stage, fraction):
  """Display only. A missing or closed reader must never affect the preparation."""
  global reported
  value = (stage, int(min(max(fraction, 0), 1) * 1000))
  if progress_fd is None or value == reported:
    return
  reported = value
  with contextlib.suppress(OSError):
    os.write(progress_fd, b'%s %d\n' % (stage.encode(), value[1]))


def run(*args, timeout, env=None, stderr=None, watch=None):
  """Only the short-lived work gets a process group. No signal reaches the serving host."""
  checkpoint()
  proc = subprocess.Popen(args, start_new_session=True, stdin=subprocess.DEVNULL, env=env, stderr=stderr)
  deadline = time.monotonic() + timeout
  try:
    while proc.poll() is None:
      checkpoint()
      if watch:
        watch()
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


def cache_ready(files):
  return all(present(CACHE / name) for name in files) and (CACHE / MODEL).stat().st_size == SIZE


def receipt(files):
  # A verified plan cannot silently be swapped for a newly built or truncated plan.
  result = {}
  for name in files:
    st = secure(CACHE / name)
    result[name] = [st.st_dev, st.st_ino, st.st_ctime_ns, st.st_size]
  return result


def fetch(dest):
  """Append the missing part of the model. Reject HTML, redirects and any other file size."""
  class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
      raise ValueError('다운로드 경로 변경')

  have = dest.stat().st_size if dest.exists() else 0
  if have > SIZE:
    dest.unlink()
    have = 0
  headers = {'Range': f'bytes={have}-'} if have else {}
  request = urllib.request.Request(URL, headers=headers)
  with urllib.request.build_opener(NoRedirect()).open(request, timeout=90) as src, dest.open('ab') as out:
    if have and src.status == 200:
      # The share ignored the range and sends the whole file again.
      out.truncate(0)
      have = 0
    if have and (src.status != 206 or src.headers.get('Content-Range') != f'bytes {have}-{SIZE - 1}/{SIZE}'):
      raise ValueError('이어받기 응답 불일치')
    if (not have and src.status != 200) or int(src.headers.get('Content-Length', SIZE - have)) != SIZE - have:
      raise ValueError('통합 모델 크기 불일치')
    while block := src.read(1 << 20):
      have += len(block)
      if have > SIZE:
        raise ValueError('통합 모델 용량 초과')
      out.write(block)
    if have != SIZE:
      raise ConnectionError('통합 모델 다운로드 중단')


def download(dest):
  # A phone hotspot often drops for a moment. Continue where it stopped, and
  # give up only after several attempts in a row without receiving anything.
  idle_attempts = 0
  while True:
    before = dest.stat().st_size if dest.exists() else 0
    try:
      if before != SIZE:
        fetch(dest)
      return
    except (OSError, http.client.HTTPException) as exc:
      print(f'젯슨 인터넷 연결을 확인하세요. {type(exc).__name__}', file=sys.stderr)
      idle_attempts = 0 if dest.exists() and dest.stat().st_size > before else idle_attempts + 1
      if idle_attempts >= 5:
        sys.exit(75)
      time.sleep(3)


def stage(dest):
  def watch():
    with contextlib.suppress(OSError):
      progress('download', dest.stat().st_size / SIZE)

  run('/usr/bin/python3', '-I', '-B', '-u', '-c',
      'import runpy,sys,pathlib; runpy.run_path(sys.argv[1])["download"](pathlib.Path(sys.argv[2]))',
      HERE / 'auto_helper.py', dest, timeout=1500, watch=watch)


def build_watch(log):
  """Forward the builder's log to the journal and pick up the percentage it prints."""
  tail = b''

  def watch():
    nonlocal tail
    data = log.read()
    if not data:
      return
    with contextlib.suppress(OSError):
      sys.stderr.buffer.write(data)
      sys.stderr.buffer.flush()
    *lines, tail = (tail + data).split(b'\n')
    for line in lines:
      if match := re.search(rb'\bbuild +([0-9]{1,3}\.[0-9])%', line):
        progress('build', float(match[1]) / 100)
  return watch


def ensure_engine(work, files=FILES):
  model = CACHE / MODEL
  if present(model):
    if digest(model) != SHA:
      raise ValueError('기존 통합 모델의 해시가 다릅니다. 덮어쓰지 않습니다.')
  else:
    partial = CACHE / PARTIAL
    present(partial)  # Rejects links and files owned or writable by others.
    progress('download', 0)
    stage(partial)
    if digest(partial) != SHA:
      partial.unlink()
      raise ValueError('통합 모델 해시 불일치')
    # Keep the verified model even if building is interrupted later.
    partial.replace(model)
  idle()
  cache = work / 'cache'
  cache.mkdir()
  # Bound allocator retention while compiling on an 8 GiB Orin NX. Keep
  # these settings private to the builder, including during a live upgrade.
  env = dict(os.environ, MALLOC_ARENA_MAX='2', MALLOC_TRIM_THRESHOLD_='131072', CUDA_MODULE_LOADING='LAZY')
  progress('build', 0)
  with (work / 'build.log').open('xb') as out, (work / 'build.log').open('rb') as log:
    watch = build_watch(log)
    try:
      run(BIN, 'build', model, '--frame-skip', '4', '--backend', 'trt', '--cache', cache, timeout=1500, env=env,
          stderr=out, watch=watch)
    finally:
      watch()
  if digest(cache / MODEL) != SHA or not all(present(cache / name) for name in files[1:]):
    raise ValueError('통합 엔진 생성 실패')
  # Do not import the temporary pick.json or last-loaded.json into the serving cache.
  for name in files[1:]:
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
  (CACHE / PARTIAL).unlink(missing_ok=True)
  if not any(ROOT.iterdir()):
    ROOT.rmdir()


def update(runtime=TRT10):
  engine = f'engines/{SHA[:16]}.trt{runtime}.Orin-sm87'
  files = (MODEL, engine + '.plan', engine + '.json') if runtime == TRT11 else FILES
  marker_name = MARKER + '-trt11' if runtime == TRT11 else MARKER
  receipt_name = 'verified-files-trt11.json' if runtime == TRT11 else RECEIPT
  for path in (ROOT.parent, UNITS, CACHE.parent, CACHE):
    secure(path, directory=True)
  for path in (CACHE / 'models', CACHE / 'engines', ROOT):
    path.mkdir(mode=0o755, exist_ok=True)
    secure(path, directory=True)
  if any(ROOT.iterdir()) and not any(present(ROOT / name) for name in ('noo_worker.py', MARKER, RESTORE, RECEIPT, marker_name, receipt_name)):
    raise ValueError('기존 설치를 확인할 수 없습니다.')
  marker = ROOT / marker_name
  version = int(marker.read_text()) if present(marker) else 0
  if version not in (0, 1, 2, REVISION):
    raise ValueError('지원하지 않는 NOO v8 설치 버전')
  state = legacy_state()
  verified = (version == REVISION and cache_ready(files) and present(ROOT / receipt_name)
              and json.loads((ROOT / receipt_name).read_text()) == receipt(files))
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
        ensure_engine(Path(directory), files)
      before = receipt(files)
      started = time.monotonic()
      progress('check', 0)
      # The bench has a fixed length, so elapsed time is its progress.
      probe = ('/bin/bash', HERE / 'check-inference.sh', '--parked')
      if runtime == TRT11:
        probe += (runtime,)
      run(*probe, timeout=190,
          watch=lambda: progress('check', min(.99, (time.monotonic() - started) / CHECK_SECONDS)))
      if receipt(files) != before:
        raise ValueError('검사 중 통합 모델이 변경되었습니다.')
      atomic(receipt_name, before)
    checkpoint()
    if state[0]:
      system('disable', SERVICE)
    if any(legacy_state()):
      raise RuntimeError('이전 보조 서비스를 중지하지 못했습니다.')
    checkpoint()
    atomic(marker_name, REVISION)
    checkpoint()
  except BaseException:
    if not verified:
      # The 0.9 engine and model have distinct names and remain valid on failure.
      if version in (1, 2):
        atomic(marker_name, version)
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


def installed_runtime():
  def package(name):
    return subprocess.check_output(['dpkg-query', '-W', '-f=${Version}', name], timeout=4).decode().strip()

  l4t = package('nvidia-l4t-core')
  if l4t.startswith('39.2.2-') and package('libnvinfer11').startswith(TRT11 + '-'):
    return TRT11
  if l4t.startswith('39.2.1-') and package('libnvinfer10').startswith(TRT10 + '-'):
    return TRT10
  raise ValueError('지원하지 않는 JetLink 플랫폼입니다.')


def main():
  rollback = sys.argv[1:] == ['--parked', '--restore-legacy']
  if os.geteuid() or (not rollback and sys.argv[1:] != ['--parked']):
    raise ValueError('관리자 권한 및 주차 확인이 필요합니다.')
  os.umask(0o022)
  global progress_fd
  if value := os.environ.pop(PROGRESS_FD, None):
    progress_fd = int(value)
  signal.signal(signal.SIGTERM, cancel)
  signal.signal(signal.SIGINT, cancel)
  if os.uname().machine != 'aarch64':
    raise ValueError('지원하지 않는 JetLink 플랫폼입니다.')
  if rollback:
    if installed_runtime() != TRT10:
      raise ValueError('TensorRT 10에서만 이전 서버를 복원할 수 있습니다.')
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
    update(installed_runtime())


if __name__ == '__main__':
  try:
    main()
  except Deferred as exc:
    print(exc, file=sys.stderr)
    sys.exit(75)
