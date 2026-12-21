"""Exercise fresh, legacy, damaged, interrupted and already verified helper paths offline."""
import hashlib
from pathlib import Path
import subprocess
import tempfile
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
    for name in (*a.FILES, a.SOCKET, a.SERVICE):
      (self.src / name).write_bytes(name.encode())
    self.cam = b'camera'
    self.plans = {'turn': b'turn', 'curb': b'curb'}
    self.run = Mock(side_effect=self.execute)
    self.stage = Mock(side_effect=self.prepare)
    self.system = Mock(return_value=True)
    self.idle = Mock()
    self.ready = Mock()
    self.test = Mock()
    self.storage = Mock(return_value=Mock(free=15 << 30))
    for m in [patch.multiple(a, CACHE=self.cache, ROOT=self.marker.parent, HERE=self.src,
                             UNITS=self.units, CAMERA={'size': len(self.cam)}, SHA=sha(self.cam),
                             PLANS={k: sha(v) for k, v in self.plans.items()}, cancelled=False,
                             run=self.run, stage=self.stage, system=self.system, idle=self.idle, ready=self.ready),
              patch.object(a.shutil, 'disk_usage', self.storage)]:
      m.start()
      self.addCleanup(m.stop)

  def prepare(self, task, path):
    if task == 'camera':
      path.write_bytes(self.cam)
    else:
      for name, data in [('python/bin/python3.10', b'python'), ('rt/lib/libnvinfer.so.10', b'trt'),
                         *((f'plans/{k}.plan', v) for k, v in self.plans.items())]:
        target = path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)

  def execute(self, *cmd, timeout):
    if cmd[0] == a.BIN:
      path = cmd[cmd.index('--cache') + 1]
      (path / 'models').mkdir()
      (path / 'engines').mkdir()
      (path / a.MODEL).write_bytes(self.cam)
      for suffix in ('.plan', '.json'):
        (path / (a.ENGINE + suffix)).write_bytes(b'plan')
      (path / 'pick.json').write_bytes(b'changed')
    else:
      self.assertEqual(cmd, ('/bin/bash', self.src / 'check-inference.sh', '--parked'))
      self.assertFalse(self.marker.exists())
      self.test()

  def test_fresh_then_verified(self):
    (self.cache / 'pick.json').write_bytes(b'original')
    a.update()
    self.assertEqual(self.marker.read_text(), '1\n')
    self.assertEqual(self.stage.call_count, 2)
    self.assertEqual((self.cache / 'pick.json').read_bytes(), b'original')
    self.system.assert_any_call('enable', a.SERVICE)
    a.update()
    self.assertEqual(self.stage.call_count, 2)
    self.test.assert_called_once()
    self.assertNotIn('jetlink-server.service', str(self.system.call_args_list))

  def test_legacy_manual_no_download(self):
    a.update()
    self.marker.unlink()
    self.stage.reset_mock()
    a.update()
    self.stage.assert_not_called()
    self.assertEqual(self.test.call_count, 2)
    self.assertEqual(self.marker.read_text(), '1\n')

  def test_new_revision_rechecks_when_worker_unchanged_and_reinstalls_when_changed(self):
    a.update()
    self.stage.reset_mock()
    with patch.object(a, 'REVISION', 2):
      a.update()
      self.stage.assert_not_called()
      self.assertEqual(self.marker.read_text(), '2\n')
    with self.assertRaises(ValueError):
      a.update()
    (self.src / 'noo_worker.py').write_bytes(b'new')
    with patch.object(a, 'REVISION', 3):
      a.update()
    self.assertEqual(self.marker.read_text(), '3\n')
    self.assertEqual((a.ROOT / 'noo_worker.py').read_bytes(), b'new')
    self.assertEqual(self.test.call_count, 3)

  def test_failed_test_restores_files_and_disables(self):
    a.update()
    self.system.reset_mock()
    (self.src / 'noo_worker.py').write_bytes(b'new')
    (self.src / a.SERVICE).write_bytes(b'new unit')
    self.test.side_effect = RuntimeError('deadline')
    with patch.object(a, 'REVISION', 2), self.assertRaises(RuntimeError):
      a.update()
    self.assertEqual((a.ROOT / 'noo_worker.py').read_bytes(), b'noo_worker.py')
    self.assertEqual((self.units / a.SERVICE).read_text(), a.SERVICE)
    self.assertEqual(self.marker.read_text(), '1\n')
    self.system.assert_any_call('disable', a.SERVICE, required=False)

  def test_interrupted_activation_leaves_no_marker(self):
    self.test.side_effect = a.cancel
    with self.assertRaises(a.Deferred):
      a.update()
    self.assertFalse(self.marker.exists())
    self.assertFalse((self.units / a.SERVICE).exists())
    self.system.assert_any_call('stop', a.SOCKET, a.SERVICE, required=False)

  def test_failed_handshake_never_enables(self):
    self.ready.side_effect = ValueError('wrong camera')
    with self.assertRaises(ValueError):
      a.update()
    self.assertFalse(self.marker.exists())
    self.assertNotIn("call('enable'", str(self.system.call_args_list))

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

  def test_corrupt_download_and_symlink_blocked(self):
    self.stage.side_effect = lambda _, dest: dest.write_bytes(b'corrupt')
    with self.assertRaises(ValueError):
      a.update()
    (self.cache / a.MODEL).symlink_to(self.src / 'run.sh')
    with self.assertRaises(ValueError):
      a.update()
    self.run.assert_not_called()
    self.system.assert_not_called()

  def test_rejects_unmanaged_service(self):
    a.ROOT.mkdir()
    (a.ROOT / 'unmanaged').touch()
    with self.assertRaises(ValueError):
      a.update()
    self.assertTrue((a.ROOT / 'unmanaged').exists())
    self.stage.assert_not_called()


class Cancellation(unittest.TestCase):
  def test_timeout_terminates_children(self):
    with tempfile.TemporaryDirectory() as tmp:
      marker = Path(tmp) / 'orphan'
      with self.assertRaises(a.Deferred):
        a.run('/bin/bash', '-c', 'sleep 1; touch "$1"', 'test', marker, timeout=.1)
      subprocess.run(['sleep', '1'], check=True)
      self.assertFalse(marker.exists())

  def test_cli_denies_without_parked_lease(self):
    result = subprocess.run(['/bin/bash', a.HERE / 'auto-helper.sh'], capture_output=True)
    self.assertNotEqual(result.returncode, 0)


if __name__ == '__main__':
  unittest.main()
