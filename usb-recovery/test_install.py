"""Unprivileged installation checks using disposable paths and a fake systemctl."""
from pathlib import Path
import subprocess
import tempfile
import unittest
import parked_install as installer


class Install(unittest.TestCase):
  def exercise(self, fail=False):
    tmp = tempfile.TemporaryDirectory()
    self.addCleanup(tmp.cleanup)
    base = Path(tmp.name)
    script = installer.build()
    for path in (installer.GUARD, installer.AWAKE, installer.RESUME, installer.WATCH):
      target = base/path[1:]
      target.parent.mkdir(parents=True, exist_ok=True)
      target.write_text('original')
    (base/'var/backups').mkdir(parents=True)
    # Replace only the board checks, absolute destinations and service manager.
    script = script[:script.index('[[ $EUID')] + script[script.index('work=$(mktemp'):]
    script = script.replace('assert runpy.run_path("resume_usbc.py")["supported"](pathlib.Path("/"))',
                            'runpy.run_path("resume_usbc.py")')
    prefix, fast = script.split('watch=ssikssik-jetlink-usbc-resume.service',1)
    for directory in ['/etc/systemd/', '/usr/local/', '/var/backups/']:
      fast = fast.replace(directory, str(base)+directory)
    script = ('systemctl() { echo "$*"; '+('[[ $1 != is-active ]]' if fail else 'true')+'; }\n'
              + prefix+'watch=ssikssik-jetlink-usbc-resume.service'+fast.replace('sleep 3','true'))
    proc = subprocess.run(['bash', '-c', script], text=True, capture_output=True)
    self.assertEqual(proc.returncode, int(fail), proc.stdout+proc.stderr)
    for path in (installer.RESUME, installer.WATCH):
      expected = 'original' if fail else (installer.HERE/Path(path).name).read_text()
      self.assertEqual((base/path[1:]).read_text(), expected)
    self.assertIn('restart jetlink-usbc-awake.service', proc.stdout)
    self.assertNotIn('restart jetlink-server', proc.stdout)
    self.assertNotIn('reboot', proc.stdout)

  def test_install(self):
    self.exercise()

  def test_rollback(self):
    self.exercise(True)


if __name__ == '__main__':
  unittest.main()
