from pathlib import Path
import subprocess
import tempfile
import unittest


class Trial(unittest.TestCase):
  def setUp(self):
    self.tmp = tempfile.TemporaryDirectory()
    self.addCleanup(self.tmp.cleanup)
    self.base = Path(self.tmp.name)
    for name,value in {'uptime':'10.05 8', 'reason':'SYS_RESET', 'armed':'100', 'carrier':'1', 'synced':'', 'log':'[   16.411] jetson kernel: iwlwifi 0001:01:00.0: Detected Intel(R) Wi-Fi 6 AX210 160MHz'}.items():
      (self.base/name).write_text(value+'\n')

  def runfile(self, name):
    source = Path(__file__).with_name(name+'.sh').read_text()
    for path, local in {
        '/var/lib/ssikssik-ax210':'.', '/proc/uptime':'uptime', '/sys/module/iwlwifi':'driver',
        '/sys/devices/platform/bus@0/c360000.pmc/reset_reason':'reason',
        '/sys/class/net/wlP1p1s0/carrier':'carrier', '/run/systemd/timesync/synchronized':'synced',
        '/run/ssikssik-ax210-':'', 'uname -r':'echo 6.8.12-1021-tegra', 'date +%s':'echo 158',
        'sleep 6':'echo 16.06 12 > uptime', 'sleep 2':'true', 'sync "$state/used" "$state"':'true',
        'journalctl -k -b -q -o short-monotonic --no-pager':'cat log',
        'systemctl is-active --quiet jetlink-server.service':'true'}.items():
      source = source.replace(path,local)
    subprocess.run(['/bin/sh','-ec',source], cwd=self.base,check=True,capture_output=True)

  def test_success(self):
    self.runfile('early')
    (self.base/'driver').mkdir()
    (self.base/'uptime').write_text('41.00 20\n')
    self.runfile('confirm')
    self.assertTrue((self.base/'accepted').exists())

  def test_reboot_after_hang(self):
    self.runfile('early')
    (self.base/'uptime').write_text('10 1\n')
    (self.base/'end').unlink()
    self.runfile('early')
    self.assertFalse((self.base/'end').exists())

  def test_after_watchdog(self):
    (self.base/'reason').write_text('BCCPLEXWDT')
    self.runfile('early')
    self.assertFalse((self.base/'end').exists())

  def test_no_wifi(self):
    self.runfile('early')
    (self.base/'carrier').write_text('0')
    self.runfile('confirm')
    self.assertFalse((self.base/'accepted').exists())

  def test_stall(self):
    self.runfile('early')
    (self.base/'driver').mkdir()
    (self.base/'uptime').write_text('43 0\n')
    with (self.base/'log').open('a') as f:
      f.write('\nrcu: INFO: rcu_preempt self-detected stall on CPU')
    self.runfile('confirm')
    self.assertFalse((self.base/'accepted').exists())

  def test_already_up(self):
    (self.base/'uptime').write_text('24 0\n')
    self.runfile('early')
    self.assertTrue((self.base/'armed').exists())


if __name__ == '__main__':
  unittest.main()
