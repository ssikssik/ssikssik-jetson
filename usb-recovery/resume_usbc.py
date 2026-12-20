"""Bounded USB-C recovery for a P3768 Orin NX running JetPack R39.2.1."""
from pathlib import Path
import sys
import time

CHIP = Path('sys/bus/i2c/devices/1-0025/fusb301')
READY = 'USB3'
SLOW = 'USB2'
EMPTY = 'empty'
SKIP = 'occupied or unavailable'


def read(path):
  try:
    return path.read_text().strip()
  except (OSError, UnicodeError):
    return ''


def supported(root):
  return ('nvidia,p3768-0000+p3767-0001-super' in read(root/'proc/device-tree/compatible').split('\0')
          and read(root/'etc/nv_tegra_release').startswith('# R39 (release), REVISION: 2.1,')
          and (root/CHIP.parent/'driver').resolve().name == 'fusb301'
          and '0x01 - FUSB_STATE_ERROR_RECOVERY' in read(root/CHIP/'fchip_state').splitlines())


def ports(root):
  devices = root/'sys/bus/usb/devices'
  found = {}
  for hub in devices.glob('usb*'):
    if hub.resolve().parent.name != '3610000.usb' or read(hub/'idVendor') != '1d6b':
      continue
    number = {'0002': 1, '0003': 2}.get(read(hub/'idProduct'))
    if number:
      if number in found:
        return {}
      found[number] = devices/f"{hub.name[3:]}-{number}"
  return found


def sample(root, paths):
  if set(paths) != {1, 2}:
    return SKIP, ''
  # Give the SuperSpeed companion priority, even during an incomplete probe.
  for number in (2, 1):
    path = paths[number]
    try:
      path.stat()
    except FileNotFoundError:
      continue
    except OSError:
      return SKIP, ''
    if (read(path/'idVendor'), read(path/'idProduct')) != ('1209', '0001'):
      return SKIP, ''
    speed = read(path/'speed')
    if number == 2 and speed in ('5000', '10000', '20000'):
      return READY, ''
    dev = read(path/'devnum')
    if number == 1 and speed == '480' and dev.isdecimal():
      return SLOW, dev
    return SKIP, ''
  return EMPTY, ''


def host(root):
  return (read(root/'sys/class/usb_role/usb2-0-role-switch/role') == 'host'
          and read(root/CHIP/'ftype') == 'SINK(16)')


def recover(root=Path('/'), sleep=time.sleep, *, boot=False):
  if not supported(root):
    return 'unsupported'
  paths = ports(root)
  if set(paths) != {1, 2}:
    return SKIP
  if boot and read(root/CHIP/'ftype') == 'SOURCE(8)':
    print('USB-C boot: waiting for host role, leaving the attached source alone', flush=True)
  attempts = 0
  seen = set()
  absent = 0
  # A rejected gadget may only exist for ~100 ms every six seconds.
  # Only sample quickly for a short window, never in the steady state.
  for _ in range(1200):
    sleep(0.04)
    state, dev = sample(root, paths)
    if state == READY:
      return READY
    if state == SKIP or not host(root):
      seen.clear()
      absent = 0
      continue
    if state == SLOW:
      seen.add(dev)
      absent = 0
    else:
      absent += 1
    # No reset of an enumerated device. Require distinct rejected probes
    # followed by an empty bus, or a continuously empty host after resume.
    # A parked comma normally releases its gadget. Never cycle CC for
    # silence alone on boot, or while a PC is hosting the Jetson.
    if state != EMPTY or attempts >= 2 or (len(seen) < 2 and (boot or absent < 375)):
      continue
    if not supported(root) or ports(root) != paths or not host(root):
      return SKIP
    if sample(root, paths)[0] != EMPTY:
      continue
    print(f'USB-C negotiation {attempts+1}: {len(seen)} rejected 480 Mb/s probes, port empty', flush=True)
    (root/CHIP/'fchip_state').write_text('1\n')
    attempts += 1
    seen.clear()
    absent = 0
    sleep(3)
  return 'no USB3 observed'


def slept_seconds():
  return time.clock_gettime(time.CLOCK_BOOTTIME) - time.monotonic()


def watch():
  # JetLink may suspend directly without starting systemd-suspend.service.
  previous = slept_seconds()
  # Start after the carrier's FUSB301 and both root hubs have probed.
  # A service restart later in a drive must not open a boot window.
  if time.monotonic() < 90:
    time.sleep(4)
    print('USB-C boot:', recover(boot=True), flush=True)
  while True:
    time.sleep(2)
    current = slept_seconds()
    if current - previous >= 2:
      print('Jetson resumed', flush=True)
      time.sleep(4)
      print(recover(), flush=True)
    previous = current


if __name__ == '__main__':
  if sys.argv[1:] == ['--watch']:
    watch()
  elif sys.argv[1:] == ['--parked']:
    print(recover(), flush=True)
  else:
    sys.exit('Specify --watch or --parked')
