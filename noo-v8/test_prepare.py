"""Offline staging tests with small disposable archives, no root or GPU."""
import hashlib
import io
from pathlib import Path
import subprocess
import tarfile
import tempfile
import unittest
from unittest.mock import patch

import prepare as p


def archive(names, link=None):
  blob = io.BytesIO()
  with tarfile.open(fileobj=blob, mode='w:gz') as tar:
    for name in names:
      member = tarfile.TarInfo(name)
      if name == link:
        member.type = tarfile.SYMTYPE
        member.linkname = '/tmp/test'
        tar.addfile(member)
      else:
        member.size = 1
        tar.addfile(member, io.BytesIO(b'x'))
  return blob.getvalue()


def artifact(file, data):
  file.write_bytes(data)
  return {'url': 'https://example.invalid/' + file.name,
          'size': len(data), 'sha256': hashlib.sha256(data).hexdigest()}


class Prepare(unittest.TestCase):
  def setUp(self):
    tmp = tempfile.TemporaryDirectory()
    self.addCleanup(tmp.cleanup)
    self.cache = Path(tmp.name)
    self.root = self.cache / 'install'
    self.root.mkdir()
    self.file = self.cache / 'bundle.tar.gz'

  def common(self, names, **kwargs):
    bundle = artifact(self.file, archive(names, **kwargs))
    with patch.object(p, 'manifest', return_value={'bundle': bundle}):
      p.prepare(self.root, 'common', self.cache)

  def test_pinned_release(self):
    m = p.manifest()
    self.assertEqual(m['bundle']['size'], 139450435)
    self.assertEqual(len(m['trt103']), 8)
    self.assertEqual(len(m['python310']), 3)
    for item in m['python310']:
      self.assertIn('aarch64', item['url'])
      self.assertTrue(item['url'].startswith('https://'))
      self.assertGreater(item['size'], 0)
      self.assertEqual(len(bytes.fromhex(item['sha256'])), 32)
    for item in m['trt103']:
      self.assertTrue(item['url'].startswith('https://repo.download.nvidia.com/jetson/common/'))
      self.assertTrue(item['url'].endswith('_arm64.deb'))
      self.assertNotIn('-dev-', item['url'])
    with patch.object(p, 'MANIFEST_SHA', '0' * 64), self.assertRaises(ValueError):
      p.manifest()

  def test_selective_reinstall(self):
    for _ in range(2):
      self.common([*p.COMMON, '../bad', 'lib/start.py', 'third_party/jetlink/jetlink/__init__.py'])
    expected = set(p.COMMON.values())
    expected.update('lib/jetlink/' + prefix + '__init__.py' for prefix in
                    ('', 'server/', 'server/backends/', 'server/backends/trt/'))
    self.assertEqual(expected, {str(f.relative_to(self.root)) for f in self.root.rglob('*') if f.is_file()})
    self.assertEqual((self.root / 'lib/jetlink/__init__.py').read_bytes(), b'')
    self.assertFalse((self.cache / 'bad').exists())

  def test_python_cache_only(self):
    entries = p.manifest()['python310']
    with patch.object(p.urllib.request, 'build_opener', side_effect=AssertionError):
      with self.assertRaises(FileNotFoundError):
        p.prepare(self.root, 'python310', self.cache)
      self.assertFalse(list(self.root.iterdir()))
      name = entries[0]['url'].rsplit('/', 1)[1]
      item = artifact(self.cache / name.replace('%2B', '+'), b'python')
      item['url'] = entries[0]['url']
      p.fetch(item, self.root / 'archive', self.cache)
      self.assertEqual((self.root / 'archive').read_bytes(), b'python')

  def test_https_only(self):
    with self.assertRaises(ValueError):
      p.fetch({'url': 'http://example.invalid/file'}, self.file, None)
    with self.assertRaises(ValueError):
      p.SecureRedirect().redirect_request(None, None, 302, None, {}, 'http://example.invalid/file')

  def test_full_failure_preserves_runtime(self):
    (self.root / 'rt').mkdir()
    prior = self.root / 'rt/old'
    prior.write_bytes(b'old')
    helpers = {'install': lambda *args: None, 'verify': unittest.mock.Mock(side_effect=RuntimeError)}
    with patch.object(p.runpy, 'run_path', return_value=helpers), patch.object(p, 'common'), patch.object(p, 'trt103'):
      with self.assertRaises(RuntimeError):
        p.prepare(self.root, 'all', self.cache)
    self.assertEqual(prior.read_bytes(), b'old')
    self.assertEqual(list(self.root.iterdir()), [prior.parent])

  def test_cache_integrity(self):
    entry = artifact(self.file, b'original')
    for data in (b'short', b'altered!', b'original+'):
      self.file.write_bytes(data)
      with self.assertRaises(ValueError):
        p.fetch(entry, self.root / data.decode(), self.cache)
    self.file.rename(self.cache / 'old')
    self.file.symlink_to(self.cache / 'old')
    with self.assertRaises(OSError):
      p.fetch(entry, self.root / 'link', self.cache)

  def test_reject_missing_duplicate_and_link(self):
    first = next(iter(p.COMMON))
    for names, opts in ((list(p.COMMON)[1:], {}), ([*p.COMMON, first], {}), (p.COMMON, {'link': first})):
      with self.assertRaises(ValueError):
        self.common(names, **opts)
      self.assertFalse(list(self.root.iterdir()))

  def test_unsafe_target_rolls_back(self):
    (self.root / 'lib').mkdir()
    prior = self.root / 'lib/prior'
    prior.write_text('prior')
    (self.root / 'plans').symlink_to(self.cache, target_is_directory=True)
    with self.assertRaises(ValueError):
      self.common(p.COMMON)
    self.assertEqual(prior.read_text(), 'prior')
    self.assertFalse((self.cache / 'turn.plan').exists())

  def test_isolated_runtime(self):
    blob = archive(['./' + name for name in (*p.TRT, 'usr/share/doc/fake/copyright', 'usr/bin/postinstall')])
    fake = artifact(self.cache / 'fake_1_arm64.deb', blob)
    popen = subprocess.Popen

    def unpack(command, **kwargs):
      self.assertEqual(command[:2], ['/usr/bin/dpkg-deb', '--fsys-tarfile'])
      return popen(['/bin/cat', command[2]], **kwargs)

    with patch.object(p, 'manifest', return_value={'trt103': [fake]}), patch.object(subprocess, 'Popen', unpack):
      p.prepare(self.root, 'trt103', self.cache)
    files = {str(f.relative_to(self.root)) for f in self.root.rglob('*') if f.is_file()}
    self.assertEqual(files, {'rt/' + name for name in (*p.TRT.values(), 'share/fake/copyright')})


if __name__ == '__main__':
  unittest.main()
