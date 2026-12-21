"""Install only the pinned NOO helper. Never stop or reconfigure the live JetLink server."""
from __future__ import annotations

import contextlib
import fcntl
import hashlib
import os
from pathlib import Path
import shutil
import signal
import socket
import stat
import subprocess
import sys
import tempfile
import time
import urllib.error


HERE = Path(__file__).resolve().parent
ROOT = Path('/opt/ssikssik-noo-v8')
CACHE = Path('/mnt/data/jetlink')
BIN = Path('/opt/jetlink/current/bin/jetlink-server')
UNITS = Path('/etc/systemd/system')
SERVICE = 'ssikssik-noo-v8.service'
SOCKET = 'ssikssik-noo-v8.socket'
FILES = ('prepare.py', 'python310.py', 'artifacts.json', 'noo_worker.py', 'run.sh')
MARKER = 'verified-version'
REVISION = 1
SHA = '74830595ed4276e9b897b3a38bb214f93fa58e684e1d1ccd3ee47241813e8be9'
CAMERA = dict(url='https://upload.shind0.synology.me/models/carrot-parallax-v35-74830595ed4276e9/big_driving_supercombo.onnx',
              size=766236295, sha256=SHA)
MODEL = f'models/{SHA[:16]}.onnx'
ENGINE = f'engines/{SHA[:16]}.trt10.16.2.10.Orin-sm87'
PLANS = {'turn': '08ab0ace378b356ce5be641ebb69d8a49d21daac6ded7f6a01b7378487c95d17',
         'curb': 'bd124ad673fd65e27f062a288253e376b1b76881077120119097f21ee0711aad'}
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


def run(*args, timeout):
  """Only the short-lived work gets a process group. No signal reaches the serving host."""
  checkpoint()
  proc = subprocess.Popen(args, start_new_session=True, stdin=subprocess.DEVNULL)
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


def same(src, dst):
  return present(dst) and digest(src) == digest(dst)


def camera_ready():
  return (present(CACHE / MODEL) and (CACHE / MODEL).stat().st_size == CAMERA['size']
          and all(present(CACHE / (ENGINE + suffix)) for suffix in ('.plan', '.json')))


def stage_task(task, dest):
  # Run network access and package extraction in a cancellable subprocess.
  import runpy
  prep = runpy.run_path(str(HERE / 'prepare.py'))
  try:
    if task == 'camera':
      prep['fetch'](CAMERA, dest, None)
    else:
      prep['prepare'](dest, 'all', None)
  except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
    print(f'젯슨 인터넷 연결을 확인하세요. {type(exc).__name__}', file=sys.stderr)
    sys.exit(75)


def stage(task, dest):
  run('/usr/bin/python3', '-I', '-B', '-u', '-c',
      'import runpy,sys,pathlib; runpy.run_path(sys.argv[1])["stage_task"](sys.argv[2],pathlib.Path(sys.argv[3]))',
      HERE / 'auto_helper.py', task, dest, timeout=600)


def ensure_camera(work):
  model = CACHE / MODEL
  if present(model) and digest(model) != SHA:
    raise ValueError('기존 Springbok 파일이 다릅니다. 덮어쓰지 않습니다.')
  if camera_ready():
    return
  if not model.exists():
    model = work / 'springbok.onnx'
    stage('camera', model)
  if model != CACHE / MODEL and digest(model) != SHA:
    raise ValueError('카메라 모델 해시 불일치')
  idle()
  cache = work / 'cache'
  cache.mkdir()
  run(BIN, 'build', model, '--frame-skip', '4', '--backend', 'trt', '--cache', cache, timeout=1500)
  if digest(cache / MODEL) != SHA or not all(present(cache / (ENGINE + s)) for s in ('.plan', '.json')):
    raise ValueError('Springbok 엔진 생성 실패')
  # Do not import the temporary pick.json or last-loaded.json into the serving cache.
  for name in (MODEL, ENGINE + '.plan', ENGINE + '.json'):
    if name == MODEL and (CACHE / MODEL).exists():
      continue
    (cache / name).replace(CACHE / name)


def matches_runtime():
  # Adopt the original manual service without fetching another copy of the same runtime.
  return (all(same(HERE / name, ROOT / name) for name in FILES)
          and all(same(HERE / name, UNITS / name) for name in (SOCKET, SERVICE))
          and all(present(ROOT / name) for name in ('python/bin/python3.10', 'rt/lib/libnvinfer.so.10'))
          and all(present(ROOT / f'plans/{key}.plan') and digest(ROOT / f'plans/{key}.plan') == sha
                  for key, sha in PLANS.items()))


def active():
  return all(system('is-active', '--quiet', name, required=False) for name in (SERVICE, SOCKET))


def ready():
  with socket.socket(socket.AF_UNIX) as sock:
    sock.settimeout(.5)
    sock.connect('/run/ssikssik-noo-v8/infer.sock')
    sock.sendall(b'SSNOOV81')
    expected = SHA.encode()
    data = b''
    deadline = time.monotonic() + 35
    while len(data) < len(expected):
      checkpoint()
      if time.monotonic() >= deadline:
        raise RuntimeError('보조 서비스 준비 시간 초과')
      try:
        block = sock.recv(len(expected) - len(data))
      except socket.timeout:
        continue
      if not block:
        break
      data += block
    if data != expected:
      raise ValueError('NOO v8 모델 식별자 불일치')


def install_unit(src, target):
  with tempfile.NamedTemporaryFile(dir=UNITS, delete=False) as out:
    temp = Path(out.name)
    try:
      out.write(src.read_bytes())
      out.flush()
      temp.chmod(0o644)
      temp.replace(target)
    finally:
      temp.unlink(missing_ok=True)


def activate(work, replace):
  backup = work / 'old'
  for name in (SOCKET, SERVICE):
    if present(UNITS / name):
      shutil.copyfile(UNITS / name, work / name)
  idle(retries=3)
  try:
    # Keep the service disabled across a power loss until the joint test commits.
    if (UNITS / SERVICE).exists():
      system('disable', SERVICE)
    prior = [name for name in (SOCKET, SERVICE) if (UNITS / name).exists()]
    if prior:
      system('stop', *prior)
    checkpoint()
    if replace:
      if ROOT.exists():
        ROOT.rename(backup)
      (work / 'new').rename(ROOT)
      for name in (SOCKET, SERVICE):
        install_unit(HERE / name, UNITS / name)
      system('daemon-reload')
    (ROOT / MARKER).unlink(missing_ok=True)
    idle()
    system('start', SERVICE)
    ready()
    idle(retries=3)
    run('/bin/bash', HERE / 'check-inference.sh', '--parked', timeout=190)
    if not active():
      raise RuntimeError('보조 서비스가 중단되었습니다.')
    checkpoint()
    system('enable', SERVICE)
    checkpoint()
    (work / 'verified').write_text(f'{REVISION}\n')
    (work / 'verified').replace(ROOT / MARKER)
    checkpoint()
  except BaseException:
    if not replace:
      (ROOT / MARKER).unlink(missing_ok=True)
    system('stop', SOCKET, SERVICE, required=False)
    system('disable', SERVICE, required=False)
    # Restore the original files but leave the unverified worker stopped.
    if replace and not (work / 'new').exists():
      ROOT.rename(work / 'failed')
    if backup.exists():
      backup.rename(ROOT)
    if replace:
      for name in (SOCKET, SERVICE):
        if (work / name).exists():
          install_unit(work / name, UNITS / name)
        else:
          (UNITS / name).unlink(missing_ok=True)
      system('daemon-reload')
    raise


def update():
  for path in (ROOT.parent, UNITS, CACHE.parent, CACHE):
    secure(path, directory=True)
  for path in (CACHE / 'models', CACHE / 'engines'):
    path.mkdir(mode=0o755, exist_ok=True)
    secure(path, directory=True)
  if ROOT.is_symlink() or ROOT.exists():
    secure(ROOT, directory=True)
    if any(ROOT.iterdir()) and not any(present(ROOT / name) for name in ('noo_worker.py', 'run.sh')):
      raise ValueError('기존 설치를 확인할 수 없습니다.')
  marker = ROOT / MARKER
  version = int(marker.read_text()) if present(marker) else 0
  if version > REVISION:
    raise ValueError('최신 보조 서비스를 다운그레이드할 수 없습니다.')
  reuse = matches_runtime()
  if (version == REVISION and reuse and camera_ready() and active()
      and system('is-enabled', '--quiet', SERVICE, required=False)):
    return
  if shutil.disk_usage(ROOT.parent).free < 3 << 30 or shutil.disk_usage(CACHE).free < (3 if camera_ready() else 12) << 30:
    raise Deferred('젯슨 저장 공간 부족')
  idle(retries=10)
  with tempfile.TemporaryDirectory(dir=CACHE, prefix='.noo-camera-') as directory:
    ensure_camera(Path(directory))
  with tempfile.TemporaryDirectory(dir=ROOT.parent, prefix='.noo-helper-') as directory:
    work = Path(directory)
    if not reuse:
      new = work / 'new'
      new.mkdir(mode=0o755)
      for name in FILES:
        shutil.copyfile(HERE / name, new / name)
      (new / 'run.sh').chmod(0o755)
      stage('helper', new)
    activate(work, not reuse)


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
      subprocess.check_output([BIN, '--version'], timeout=4).strip() != b'0.10.4-ssikssik-0.8'):
    raise Deferred('설치 중 JetLink 서버 변경')


def main():
  if os.geteuid() or sys.argv[1:] != ['--parked']:
    raise ValueError('관리자 권한 및 주차 확인이 필요합니다.')
  os.umask(0o022)
  signal.signal(signal.SIGTERM, cancel)
  signal.signal(signal.SIGINT, cancel)
  if (os.uname().machine != 'aarch64' or not Path('/etc/nv_tegra_release').read_text().startswith('# R39 (release), REVISION: 2.1,')
      or not subprocess.check_output(['dpkg-query', '-W', '-f=${Version}', 'libnvinfer10'], timeout=4).startswith(b'10.16.2.10-')):
    raise ValueError('지원하지 않는 JetLink 플랫폼입니다.')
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
