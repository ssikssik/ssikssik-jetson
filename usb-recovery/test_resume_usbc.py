from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import resume_usbc as usb


class Recovery(unittest.TestCase):
  def put(self, path, text):
    file = self.root/path
    file.parent.mkdir(exist_ok=True, parents=True)
    file.write_text(text)

  def setUp(self):
    directory = tempfile.TemporaryDirectory()
    self.addCleanup(directory.cleanup)
    self.root = Path(directory.name)
    self.put('proc/device-tree/compatible', 'nvidia,p3768-0000+p3767-0001-super\0')
    self.put('etc/nv_tegra_release', '# R39 (release), REVISION: 2.1, GCID: test')
    self.state = self.root/usb.CHIP/'fchip_state'
    self.status = '0x01 - FUSB_STATE_ERROR_RECOVERY\n'
    self.put(self.state, self.status)
    self.put(usb.CHIP/'ftype', 'SINK(16)')
    (self.root/usb.CHIP.parent/'driver').symlink_to('fusb301')
    self.put('sys/class/usb_role/usb2-0-role-switch/role', 'host')
    self.devices = self.root/'sys/bus/usb/devices'
    self.devices.mkdir(parents=True)
    for bus, product in [('usb3','0002'), ('usb4','0003')]:
      hub = self.root/'3610000.usb'/bus
      self.put(hub/'idVendor', '1d6b')
      self.put(hub/'idProduct', product)
      (self.devices/bus).symlink_to(hub)
    self.count = 0

  def tick(self, seconds):
    if self.state.read_text() != self.status:
      self.assertEqual(self.state.read_text(), '1\n')
      self.count += 1
      self.put(self.state, self.status)

  def device(self, port='3-1', speed='480', vendor='1209'):
    for key, value in [('idVendor',vendor),('idProduct','0001'),('speed',speed),('devnum','8')]:
      self.put(self.devices/port/key, value)

  def test_superspeed_wins(self):
    self.device()
    self.device('4-2', '5000')
    self.assertEqual(usb.recover(self.root, self.tick), usb.READY)
    self.assertEqual(self.count, 0)

  def test_attached_usb2_is_never_interrupted(self):
    self.device()
    usb.recover(self.root, self.tick)
    self.assertEqual(self.count, 0)

  def test_unknown_device(self):
    self.device(vendor='0955')
    usb.recover(self.root, self.tick)
    self.assertEqual(self.count, 0)

  def test_empty_port_bounded(self):
    usb.recover(self.root, self.tick)
    self.assertEqual(self.count, 2)

  def test_reverse(self):
    self.put(usb.CHIP/'ftype', 'SOURCE(8)')
    usb.recover(self.root, self.tick)
    self.assertEqual(self.count, 0)

  def test_platform(self):
    self.put('etc/nv_tegra_release', 'R36')
    self.assertEqual(usb.recover(self.root, self.tick), 'unsupported')

  def test_missing_companion(self):
    (self.devices/'usb4').unlink()
    self.assertEqual(usb.recover(self.root, self.tick), usb.SKIP)

  def test_repeated_probes(self):
    outcomes = [(usb.SLOW,'3'), (usb.EMPTY,''), (usb.SLOW,'4'), (usb.EMPTY,''), (usb.EMPTY,''), (usb.READY,'')]
    with patch.object(usb, 'sample', side_effect=outcomes):
      self.assertEqual(usb.recover(self.root, self.tick), usb.READY)
    self.assertEqual(self.count, 1)

  def test_race(self):
    outcomes = [(usb.SLOW,'3'), (usb.EMPTY,''), (usb.SLOW,'4'), (usb.EMPTY,''), (usb.READY,''), (usb.READY,'')]
    with patch.object(usb, 'sample', side_effect=outcomes):
      self.assertEqual(usb.recover(self.root, self.tick), usb.READY)
    self.assertEqual(self.count, 0)

  def test_boot_leaves_empty_or_reversed_port_alone(self):
    for partner in ('SINK(16)', 'SOURCE(8)'):
      self.put(usb.CHIP/'ftype', partner)
      usb.recover(self.root, self.tick, boot=True)
      self.assertEqual(self.count, 0)

  def test_boot_waits_for_role_change_and_stops_at_usb3(self):
    self.put(usb.CHIP/'ftype', 'SOURCE(8)')
    ticks = []
    def tick(seconds):
      self.tick(seconds)
      ticks.append(seconds)
      if len(ticks) == 15:
        self.put(usb.CHIP/'ftype', 'SINK(16)')
      if len(ticks) == 25:
        self.device('4-2','5000')
    self.assertEqual(usb.recover(self.root, tick, boot=True), usb.READY)
    self.assertEqual(len(ticks), 25)
    self.assertEqual(self.count, 0)

  def test_boot_recovers_only_two_distinct_rejected_probes(self):
    outcomes = [(usb.SLOW,'3'), (usb.EMPTY,''), (usb.SLOW,'3'), (usb.EMPTY,''),
                (usb.SLOW,'4'), (usb.EMPTY,''), (usb.EMPTY,''), (usb.READY,'')]
    with patch.object(usb, 'sample', side_effect=outcomes):
      self.assertEqual(usb.recover(self.root, self.tick, boot=True), usb.READY)
    self.assertEqual(self.count, 1)

  def test_boot_probe_runs_once(self):
    with patch.object(usb, 'slept_seconds', side_effect=[0,0,0]), patch.object(usb.time, 'sleep'), \
         patch.object(usb.time, 'monotonic', return_value=12), patch.object(usb, 'recover', return_value=usb.READY) as recover:
      with self.assertRaises(StopIteration):
        usb.watch()
      recover.assert_called_once_with(boot=True)

  def test_resume_once(self):
    with patch.object(usb, 'slept_seconds', side_effect=[0,0,11293,11293]), patch.object(usb.time, 'sleep'), patch.object(usb.time, 'monotonic', return_value=500), \
         patch.object(usb, 'recover', return_value=usb.READY) as recover:
      with self.assertRaises(StopIteration):
        usb.watch()
      recover.assert_called_once_with()


if __name__ == '__main__':
  unittest.main()
