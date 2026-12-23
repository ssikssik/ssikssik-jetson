"""Exercise fresh, legacy, damaged, interrupted and already verified helper paths offline."""
import contextlib
import fcntl
import hashlib
import json
import http.server
import io
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

import auto_helper as a


def sha(data):
  return hashlib.sha256(data).hexdigest()


class Helper(unittest.TestCase):
  def setUp(self):
    tmp = tempfile.TemporaryDirectory()
    self.addCleanup(tmp.cleanup)
    base = Path(tmp.name)
    self.marker = base / 'service' / a.MARKER
    self.src = base / 'src'
    self.units = base / 'units'
    self.cache = base / 'cache'
    for folder in (self.src, self.units, self.cache):
      folder.mkdir()
    self.cam = b'camera'
    self.fail_build = False
    self.run = Mock(side_effect=self.execute)
    self.stage = Mock(side_effect=lambda dest: dest.write_bytes(self.cam))
    self.state = [False, False, False]
    self.system = Mock(side_effect=self.control)
    self.idle = Mock()
    self.test = Mock()
    self.storage = Mock(return_value=Mock(free=15 << 30))
    for m in [patch.multiple(a, CACHE=self.cache, ROOT=self.marker.parent, HERE=self.src,
                             UNITS=self.units, SIZE=len(self.cam), SHA=sha(self.cam), cancelled=False,
                             run=self.run, stage=self.stage, system=self.system, idle=self.idle),
              patch.object(a.shutil, 'disk_usage', self.storage)]:
      m.start()
      self.addCleanup(m.stop)

  def control(self, verb, *args, required=True):
    if verb == 'is-enabled':
      return self.state[0]
    if verb == 'is-active':
      return self.state[1 if args[-1] == a.SOCKET else 2]
    if verb == 'stop':
      self.state[1:] = [False, False]
    elif verb == 'start':
      self.state[1:] = [True, args[-1] == a.SERVICE]
    elif verb in ('enable', 'disable'):
      self.state[0] = verb == 'enable'
    else:
      self.fail(verb)
    return True

  def old(self):
    a.ROOT.mkdir()
    (a.ROOT / 'noo_worker.py').write_bytes(b'legacy')
    for unit in (a.SERVICE, a.SOCKET):
      (self.units / unit).write_bytes(unit.encode())
    self.state[:] = [True, True, True]
    self.marker.write_text('1\n')

  def execute(self, *cmd, timeout, env=None, stderr=None, watch=None):
    self.assertFalse(any(self.state[1:]))
    if cmd[0] == a.BIN:
      self.assertEqual(env['MALLOC_ARENA_MAX'], '2')
      self.assertEqual(env['MALLOC_TRIM_THRESHOLD_'], '131072')
      self.assertEqual(env['CUDA_MODULE_LOADING'], 'LAZY')
      path = cmd[cmd.index('--cache') + 1]
      (path / 'models').mkdir()
      (path / 'engines').mkdir()
      (path / a.MODEL).write_bytes(self.cam)
      for suffix in ('.plan', '.json'):
        (path / (a.ENGINE + suffix)).write_bytes(b'plan')
      (path / 'pick.json').write_bytes(b'changed')
      if self.fail_build:
        raise a.Deferred('stopped')
      stderr.write(b'12:00:00 INFO build     42.0%  Optimizing\n12:00:01 INFO load     100.0%  loaded\n')
      stderr.flush()
      watch()
    else:
      self.assertIsNone(env)
      self.assertEqual(cmd, ('/bin/bash', self.src / 'check-inference.sh', '--parked'))
      self.assertTrue(not self.marker.exists() or self.marker.read_text() in ('1\n', '2\n'))
      self.test()

  def test_fresh_then_verified(self):
    (self.cache / 'pick.json').write_bytes(b'original')
    a.update()
    self.assertEqual(self.marker.read_text(), '3\n')
    self.assertEqual((self.cache / 'pick.json').read_bytes(), b'original')
    a.update()
    self.stage.assert_called_once()
    self.test.assert_called_once()
    self.system.assert_not_called()
    a.restore_legacy()
    self.assertFalse(a.ROOT.exists())

  def test_r2_requires_new_probe_and_keeps_r1_on_failure(self):
    self.old()
    self.state[:] = [False, False, False]
    self.marker.write_text('2\n')
    a.atomic(a.RESTORE, {'revision': 1, 'state': [True, True, True]})
    a.atomic(a.RECEIPT, {'old': True})
    old_model = self.cache / 'models/8481d32731445ff8.onnx'
    old_model.parent.mkdir()
    old_model.write_bytes(b'camera-r1')
    self.test.side_effect = RuntimeError('failed r2 probe')
    with self.assertRaises(RuntimeError):
      a.update()
    self.assertEqual(self.marker.read_text(), '2\n')
    self.assertEqual(old_model.read_bytes(), b'camera-r1')
    self.test.side_effect = None
    a.update()
    self.assertEqual(self.marker.read_text(), '3\n')
    self.assertEqual(self.test.call_count, 2)
    a.update()
    self.assertEqual(self.test.call_count, 2)
    self.stage.assert_called_once()
    a.restore_legacy()
    self.assertEqual(self.marker.read_text(), '1\n')
    self.assertEqual(self.state, [True, True, True])

  def test_rebuild_on_engine_change_without_extra_download(self):
    a.update()
    (self.cache / a.FILES[1]).write_bytes(b'other')
    a.update()
    self.assertEqual((self.cache / a.FILES[1]).read_bytes(), b'plan')
    self.stage.assert_called_once()
    self.assertEqual(self.test.call_count, 2)

  def test_interrupted_build_keeps_verified_download(self):
    self.fail_build = True
    with self.assertRaises(a.Deferred):
      a.update()
    self.assertFalse(self.marker.exists())
    self.assertFalse((self.cache / a.PARTIAL).exists())
    self.assertEqual((self.cache / a.MODEL).read_bytes(), self.cam)
    self.fail_build = False
    a.update()
    self.stage.assert_called_once()
    self.assertEqual(self.marker.read_text(), '3\n')

  def test_interrupted_download_is_kept_and_corrupt_one_is_removed(self):
    def interrupted(dest):
      dest.write_bytes(b'cam')
      raise a.Deferred('offline')
    self.stage.side_effect = interrupted
    with self.assertRaises(a.Deferred):
      a.update()
    self.assertEqual((self.cache / a.PARTIAL).read_bytes(), b'cam')
    self.stage.side_effect = lambda dest: dest.write_bytes(b'corrupt')
    with self.assertRaises(ValueError):
      a.update()
    self.assertFalse((self.cache / a.PARTIAL).exists())
    (self.cache / a.PARTIAL).symlink_to(self.src / 'other')
    self.stage.reset_mock()
    with self.assertRaises(ValueError):
      a.update()
    self.stage.assert_not_called()

  def test_reports_progress_and_survives_a_closed_reader(self):
    rd, wr = os.pipe()
    with patch.multiple(a, progress_fd=wr, reported=None):
      a.update()
    os.close(wr)
    with os.fdopen(rd) as stream:
      lines = stream.read().splitlines()
    self.assertEqual(lines, ['download 0', 'build 0', 'build 420', 'check 0'])
    rd, wr = os.pipe()
    os.close(rd)
    with patch.multiple(a, progress_fd=wr, reported=None):
      a.progress('build', .5)
    os.close(wr)

  def test_hash_validation_before_build(self):
    self.stage.side_effect = lambda dest: dest.write_bytes(b'corrupt')
    with self.assertRaises(ValueError):
      a.update()
    (self.cache / a.MODEL).symlink_to(self.src / 'other')
    with self.assertRaises(ValueError):
      a.update()
    self.run.assert_not_called()
    self.system.assert_not_called()

  def test_legacy_then_offline_rollback(self):
    self.old()
    a.update()
    self.assertEqual(self.marker.read_text(), '3\n')
    self.assertEqual(self.state, [False, False, False])
    self.assertEqual((a.ROOT / 'noo_worker.py').read_bytes(), b'legacy')
    a.update()
    self.test.assert_called_once()
    a.restore_legacy()
    self.assertEqual(self.state, [True, True, True])
    self.assertEqual(self.marker.read_text(), '1\n')
    self.assertNotIn('jetlink-server.service', str(self.system.call_args_list))

  def test_socket_only_migration(self):
    self.old()
    self.marker.unlink()
    self.state[:] = [False, True, False]
    a.update()
    a.restore_legacy()
    self.assertEqual(self.state, [False, True, False])
    self.assertFalse(self.marker.exists())

  def test_failed_test_restores_service(self):
    self.old()
    self.test.side_effect = RuntimeError('deadline')
    with self.assertRaises(RuntimeError):
      a.update()
    self.assertEqual(self.state, [True, True, True])
    self.assertEqual(self.marker.read_text(), '1\n')

  def test_changed_model_during_probe_never_verified(self):
    self.test.side_effect = lambda: (self.cache / a.FILES[1]).write_bytes(b'other')
    with self.assertRaises(ValueError):
      a.update()
    self.assertFalse(self.marker.exists())

  def test_interrupted_activation_restores_worker(self):
    self.old()
    self.test.side_effect = a.cancel
    with self.assertRaises(a.Deferred):
      a.update()
    self.assertEqual(self.state, [True, True, True])
    self.assertEqual(self.marker.read_text(), '1\n')

  def test_busy_or_full(self):
    self.storage.return_value.free = 1
    with self.assertRaises(a.Deferred):
      a.update()
    self.storage.return_value.free = 16 << 30
    self.idle.side_effect = a.Deferred('busy')
    with self.assertRaises(a.Deferred):
      a.update()
    self.stage.assert_not_called()
    self.system.assert_not_called()

  def test_rejects_unmanaged_service(self):
    a.ROOT.mkdir()
    (a.ROOT / 'unmanaged').touch()
    with self.assertRaises(ValueError):
      a.update()
    self.assertTrue((a.ROOT / 'unmanaged').exists())
    self.stage.assert_not_called()

  def test_newer_marker_preserved(self):
    self.old()
    self.marker.write_text('4\n')
    with self.assertRaises(ValueError):
      a.update()
    self.assertEqual(self.marker.read_text(), '4\n')
    self.system.assert_not_called()


  def test_trt11_uses_separate_engine_and_verification(self):
    a.ROOT.mkdir()
    self.marker.write_text('3\n')
    files = (a.MODEL, f'engines/{a.SHA[:16]}.trt{a.TRT11}.Orin-sm87.plan',
             f'engines/{a.SHA[:16]}.trt{a.TRT11}.Orin-sm87.json')

    def build(work, selected):
      self.assertEqual(selected, files)
      for name in files:
        (a.CACHE / name).write_bytes(self.cam)

    with patch.object(a, 'ensure_engine', side_effect=build) as engine, patch.object(a, 'run') as bench:
      a.update(a.TRT11)
      a.update(a.TRT11)
      engine.assert_called_once()
      self.assertEqual(bench.call_args.args[-1], a.TRT11)
    self.assertEqual(self.marker.read_text(), '3\n')
    self.assertEqual((a.ROOT / 'verified-version-trt11').read_text(), '3\n')
    self.assertEqual(set(json.loads((a.ROOT / 'verified-files-trt11.json').read_text())), set(files))
    self.assertFalse((a.ROOT / a.RECEIPT).exists())

  def test_jetpack_722_requires_matching_tensor_rt_package(self):
    with patch.object(a.subprocess, 'check_output', side_effect=[b'39.2.2-build', b'11.4.1.31-1+cuda13.4']) as query:
      self.assertEqual(a.installed_runtime(), a.TRT11)
      self.assertEqual(query.call_args.args[0][-1], 'libnvinfer11')
    with patch.object(a.subprocess, 'check_output', side_effect=[b'39.2.2-build', b'11.4.1.30-1']), self.assertRaises(ValueError):
      a.installed_runtime()


class Download(unittest.TestCase):
  body = bytes(range(256)) * 8

  def fetch(self, have=b'', ranges=True, cut=(), status=None):
    requests = []
    cuts = list(cut)
    body = self.body

    class Handler(http.server.BaseHTTPRequestHandler):
      def do_GET(self):
        wanted = self.headers.get('Range')
        requests.append(wanted)
        start = int(wanted[6:-1]) if wanted and ranges else 0
        self.send_response(status or (206 if start else 200))
        if start:
          self.send_header('Content-Range', f'bytes {start}-{len(body) - 1}/{len(body)}')
        self.send_header('Content-Length', str(len(body) - start))
        self.end_headers()
        self.wfile.write(body[start:cuts.pop(0) if cuts else None])

      def log_message(self, *args):
        pass

    server = http.server.HTTPServer(('127.0.0.1', 0), Handler)
    thread = threading.Thread(target=server.serve_forever, kwargs={'poll_interval': .01})
    thread.start()
    try:
      with tempfile.TemporaryDirectory() as tmp:
        dest = Path(tmp) / 'model'
        if have:
          dest.write_bytes(have)
        with patch.multiple(a, URL=f'http://127.0.0.1:{server.server_port}/', SIZE=len(body)), \
            patch.object(a.time, 'sleep'), contextlib.redirect_stderr(io.StringIO()):
          try:
            a.download(dest)
          except SystemExit as exc:
            return exc.code, requests
        return dest.read_bytes(), requests
    finally:
      server.shutdown()
      thread.join()
      server.server_close()

  def test_whole_file(self):
    self.assertEqual(self.fetch(), (self.body, [None]))
    self.assertEqual(self.fetch(have=self.body), (self.body, []))
    self.assertEqual(self.fetch(have=self.body + b'x'), (self.body, [None]))

  def test_continues_after_disconnect_and_previous_attempt(self):
    self.assertEqual(self.fetch(cut=[100, 700]), (self.body, [None, 'bytes=100-', 'bytes=700-']))
    self.assertEqual(self.fetch(have=self.body[:300]), (self.body, ['bytes=300-']))

  def test_server_without_ranges_restarts(self):
    self.assertEqual(self.fetch(have=b'old', ranges=False), (self.body, ['bytes=3-']))

  def test_gives_up_without_progress(self):
    self.assertEqual(self.fetch(status=503), (75, [None] * 5))


class ServerHandoff(unittest.TestCase):
  def test_accepts_lease_during_server_health_check(self):
    with tempfile.TemporaryDirectory() as tmp:
      path = Path(tmp) / 'upgrade.lock'
      with path.open('a') as installer, path.open('a') as updater:
        fcntl.flock(installer, fcntl.LOCK_EX)
        with self.assertRaises(a.Deferred):
          a.acquire(updater, timeout=0)
        with patch.object(a.time, 'sleep', side_effect=lambda _: fcntl.flock(installer, fcntl.LOCK_UN)) as sleep:
          a.acquire(updater, timeout=30)
          sleep.assert_called_once_with(.2)
        with self.assertRaises(BlockingIOError):
          fcntl.flock(installer, fcntl.LOCK_EX | fcntl.LOCK_NB)

  def test_cancellation_while_waiting(self):
    with patch.object(a, 'cancelled', False), patch.object(a.fcntl, 'flock', side_effect=BlockingIOError), \
        patch.object(a.time, 'sleep', side_effect=a.cancel) as sleep, self.assertRaises(a.Deferred):
      a.acquire(None, timeout=30)
    sleep.assert_called_once_with(.2)

  def test_server_version_and_probe_agree(self):
    script = (a.HERE / 'check-inference.sh').read_text()
    guard, = [line for line in script.splitlines() if line.startswith('[[ $("$bin" --version)')]
    probe = 'export LC_ALL=C\nbin=version\nversion() { echo "$release"; }\nrelease=$1\n' + guard
    with tempfile.TemporaryDirectory() as tmp:
      folder = Path(tmp).resolve()
      binary = folder / 'jetlink-server'
      binary.touch()
      with patch.multiple(a, BIN=binary, HERE=folder / 'noo-v8'), patch.object(a.subprocess, 'check_output') as command:
        for suffix in ('1', '2', '2a', '2z', '123456a', '0', '02', '2A', '2ab', '2é', '1234567a'):
          version = '0.10.4-ssikssik-0.9.' + suffix
          allowed = suffix in ('1', '2', '2a', '2z', '123456a')
          command.return_value = version.encode()
          if allowed:
            a.check_server()
          else:
            with self.assertRaises(a.Deferred):
              a.check_server()
          result = subprocess.run(['/bin/bash', '-c', probe, 'test', version], capture_output=True)
          self.assertEqual(result.returncode == 0, allowed, (version, result.stderr))

  def test_server_rollback_must_not_run_stale_installer(self):
    with tempfile.TemporaryDirectory() as tmp:
      root = Path(tmp).resolve()
      current = root / 'current'
      for version in ('0.8', '0.9.1'):
        folder = root / version / 'bin'
        folder.mkdir(parents=True)
        (folder / 'jetlink-server').touch()
      current.symlink_to(root / '0.9.1')
      with patch.multiple(a, BIN=current / 'bin/jetlink-server', HERE=root / '0.9.1/bin/noo-v8'), \
          patch.object(a.subprocess, 'check_output', return_value=b'0.10.4-ssikssik-0.9.1\n') as command:
        a.check_server()
        command.return_value = b'0.10.4-ssikssik-0.9\n'
        with self.assertRaises(a.Deferred):
          a.check_server()
        current.unlink()
        current.symlink_to(root / '0.8')
        with self.assertRaises(a.Deferred):
          a.check_server()
        self.assertEqual(command.call_count, 2)


class Cancellation(unittest.TestCase):
  def test_timeout_terminates_children(self):
    with tempfile.TemporaryDirectory() as tmp:
      marker = Path(tmp) / 'orphan'
      with self.assertRaises(a.Deferred):
        a.run('/bin/bash', '-c', 'sleep 1; touch "$1"', 'test', marker, timeout=.1)
      subprocess.run(['sleep', '1'], check=True)
      self.assertFalse(marker.exists())

  def test_watches_a_running_builder(self):
    with tempfile.TemporaryDirectory() as tmp:
      path = Path(tmp) / 'log'
      with path.open('xb') as out, path.open('rb') as log, patch.object(a, 'progress') as progress:
        # A line split across two reads must still be understood.
        a.run('/bin/bash', '-c', 'printf "INFO build      1" >&2; sleep .5; echo "2.0%  Graph" >&2; sleep .5',
              timeout=5, stderr=out, watch=a.build_watch(log))
      progress.assert_called_once_with('build', .12)

  def test_cli_denies_without_parked_lease(self):
    result = subprocess.run(['/bin/bash', a.HERE / 'auto-helper.sh'], capture_output=True)
    self.assertNotEqual(result.returncode, 0)


if __name__ == '__main__':
  unittest.main()
