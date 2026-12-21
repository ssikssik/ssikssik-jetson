"""Offline only. Pure in-memory sysfs, inhibitor, lock, USB event and suspend mocks."""

import importlib.util
import io
import json
import os
import subprocess
import types
import unittest
from pathlib import Path, PurePosixPath

SOURCE = Path(__file__).with_name("jet.py")
SPEC = importlib.util.spec_from_file_location("jet_for_test", SOURCE)
APPROVAL = {"boot": "boot1", "pid": 1604, "dev": "17", "at": 0.0}
PID = 1604


class Memory(PurePosixPath):
    def read_text(self):
        if self in self.env.read_errors:
            raise OSError("mock read")
        if self not in self.env.fs:
            raise FileNotFoundError(str(self))
        return self.env.fs[self]

    def write_text(self, data):
        self.env.writes.append((self, data.strip()))
        if self in self.env.write_errors:
            raise OSError("mock write")
        if self.name == "wakealarm" and data.strip() == "0":
            data = ""
        self.env.fs[self] = data

    def unlink(self):
        del self.env.fs[self]

    def exists(self):
        return self in self.env.fs

    def resolve(self):
        return self.env.links.get(self, self)

    def stat(self):
        assert self == self.env.j.awake
        return types.SimpleNamespace(st_dev=0, st_ino=90)


class Simulation:
    def __init__(self):
        self.fs = {}
        self.links = {}
        self.writes = []
        self.read_errors = set()
        self.write_errors = set()
        self.t = 0
        self.bootoffset = 0
        self.commands = []
        self.events = []
        self.proc = PID
        self.errors = ""
        self.hold = ""
        self.inhibitors = "systemd-logind sleep delay"
        self.connected = ""
        self.onwait = lambda: None
        self.approval = lambda: True
        self.usb_events = "[    0.500000] ssikssik kernel: usb 2-2: USB disconnect, device number 17"
        self.file_mode = 0o100600
        self.file_uid = 0
        self.file_links = 1
        self.file_dev = 20
        self.onresume = self.resume_ok
        self.taken = []
        self.denylock = None

        class File(Memory):
            env = self

        self.F = File
        j = self.j = importlib.util.module_from_spec(SPEC)
        SPEC.loader.exec_module(j)
        j.P = File
        for attr in ("base", "dev", "bt", "ctl", "xc", "state", "awake", "boot", "armed"):
            setattr(j, attr, File(getattr(j, attr)))
        for attr in ("roots", "paths", "clocks"):
            setattr(j, attr, list(map(File, getattr(j, attr))))
        j.time = types.SimpleNamespace(
            sleep=self.advance, CLOCK_BOOTTIME=42, clock_gettime=lambda ident: self.t + self.bootoffset
        )
        j.now = lambda: self.t
        j.log = lambda *a: self.events.append(a)
        j.os = types.SimpleNamespace(
            getpid=lambda: 321,
            major=lambda x: 0,
            minor=lambda x: 2,
            open=lambda p, *a: p,
            fdopen=lambda p, mode: io.StringIO(),
            O_WRONLY=1,
            O_NOFOLLOW=2,
            O_NONBLOCK=4,
            O_CLOEXEC=8,
            O_CREAT=16,
            replace=self.replace,
            urandom=lambda n: bytes(n),
        )
        j.fcntl = types.SimpleNamespace(LOCK_EX=1, LOCK_NB=2, flock=self.flock)
        j.sp = types.SimpleNamespace(
            run=self.run, check_output=self.command, SubprocessError=subprocess.SubprocessError
        )
        j.os.path = os.path
        j.os.fstat = self.fstat
        j.os.O_RDONLY = 0
        j.os.open = self.opener
        j.os.close = lambda f: None
        j.os.read = lambda f, n: self.data[:n]
        self.F.lstat = lambda path: self.fstat(path)
        self.data = None
        j.open = lambda *a: (_ for _ in ()).throw(AssertionError("unexpected open"))
        self.alarms = [d / "wakealarm" for d in j.clocks]
        self.success = File("/sys/power/suspend_stats/success")
        self.fail = File("/sys/power/suspend_stats/fail")
        self.reset = File("/sys/bus/platform/devices/c360000.pmc/reset_reason")
        self.fs.update(
            {
                j.ctl: "on",
                j.boot: "boot1",
                self.success: "0",
                self.fail: "0",
                self.reset: "MAINSWRST",
                self.reset.with_name("reset_level"): "L1",
                j.bt / "idVendor": "8087",
                j.bt / "idProduct": "0032",
                File("/sys/power/mem_sleep"): "s2idle [deep]",
                File("/sys/power/state"): "freeze mem",
                File("/sys/class/usb_role/usb2-0-role-switch/role"): "host",
                File("/sys/bus/i2c/devices/1-0025/fusb301/ftype"): "SINK(16)",
                File("/etc/nv_tegra_release"): "# R39 (release), REVISION: 2.1, test",
                File("/proc/device-tree/compatible"): "nvidia,p3768-0000+p3767-0001-super\0",
                File(
                    "/proc/cmdline"
                ): "module_blacklist=tegra_xudc systemd.mask=nv-l4t-usb-device-mode.service",
                File(
                    "/proc/locks"
                ): "1: FLOCK ADVISORY READ 321 00:02:90 0 EOF\n2: FLOCK ADVISORY READ 555 00:02:90 0 EOF",
            }
        )
        self.links[j.xc / "driver"] = File("/drivers/tegra-xusb")
        self.links[j.base / "1-3:1.0/driver"] = File("/drivers/btusb")
        for d in j.roots:
            self.links[d] = j.xc / d.name
        for d in j.paths + [j.bt]:
            self.fs[d / "power/runtime_status"] = "suspended"
            self.fs[d / "power/wakeup"] = "enabled"
        for d, epoch in zip(j.clocks, (1_800_000_000, 312)):
            self.fs[d / "device/power/wakeup"] = "enabled"
            self.fs[d / "since_epoch"] = str(epoch)
            self.fs[d / "wakealarm"] = ""

    def replace(self, a, b):
        self.fs[b] = self.fs.pop(a)

    def advance(self, seconds):
        self.t += seconds
        if self.t > 500:
            raise AssertionError("unbounded wait")
        self.onwait()

    def flock(self, f, flags):
        if self.denylock == len(self.taken):
            raise BlockingIOError()
        self.taken.append(f)

    def command(self, cmd, **kwargs):
        if cmd[0] == "journalctl":
            if "short-monotonic" in cmd:
                return self.usb_events if self.approval() else ""
            return self.errors
        if cmd[0] == "systemd-inhibit":
            return self.inhibitors
        if cmd[0] == "bluetoothctl":
            return self.connected
        if cmd[:2] == ("systemctl", "show"):
            return str({"jetlink-server": self.proc, "jetlink-usbc-awake": 555}[cmd[-1]])
        if cmd[:2] == ("systemctl", "list-units"):
            return self.hold
        if cmd[:2] == ("systemctl", "--failed"):
            return ""
        raise AssertionError(cmd)

    def opener(self, path, *args):
        if path == self.j.armed:
            if path not in self.fs:
                raise FileNotFoundError
            self.data = self.fs[path]
        return path

    def fstat(self, fd):
        assert fd == self.j.armed
        return types.SimpleNamespace(
            st_mode=self.file_mode,
            st_uid=self.file_uid,
            st_nlink=self.file_links if fd in self.fs else 0,
            st_size=len(self.data),
            st_dev=self.file_dev,
            st_ino=408,
        )

    def issue(self, **kwargs):
        a = dict(APPROVAL)
        a.update(kwargs)
        self.fs[self.j.armed] = json.dumps(a).encode()

    def run(self, args, **kwargs):
        assert args == ["systemctl", "suspend"] and self.t >= 4.15
        assert self.j.idle() and self.j.read(self.j.ctl) == "auto"
        expected = ["1800043200", "43632"]
        assert [self.j.read(a) for a in self.alarms] == expected
        assert len(self.taken) == 2 and not any(x.closed for x in self.taken)
        self.commands.append(self.t)
        self.onresume()

    def resume_ok(self):
        self.bootoffset += 26.5
        self.fs[self.success] = "1"
        self.fs[self.reset] = "SC7"
        self.fs[self.reset.with_name("reset_level")] = "WARM"
        self.fs[self.j.dev] = "exists"
        for key, val in [("speed", "5000"), ("idVendor", "1209"), ("idProduct", "0001")]:
            self.fs[self.j.dev / key] = val

    def cycle(self):
        self.j.sleep(PID, APPROVAL.copy())


class JetSC7(unittest.TestCase):
    def setUp(self):
        self.s = Simulation()
        self.j = self.s.j

    def clean(self, alarms=("", "")):
        self.assertEqual(self.j.read(self.j.ctl), "on")
        self.assertFalse(self.j.state.exists())
        self.assertEqual([self.s.fs[a].strip() for a in self.s.alarms], list(alarms))
        self.assertTrue(all(f.closed for f in self.s.taken))

    def blocked(self):
        with self.assertRaises((RuntimeError, OSError)):
            self.s.cycle()
        self.assertFalse(self.s.commands)

    def simulate_main(self, approve=True, disconnect_at=18, link="5000"):
        class End(BaseException):
            pass

        j, s = self.j, self.s
        j.open = lambda *a: io.StringIO()
        j.fcntl.LOCK_SH = 4
        calls = []

        def tick():
            if s.t > 30 or calls:
                raise End
            if s.t >= disconnect_at:
                if s.fs.pop(j.dev, None) and approve:
                    s.issue(at=s.t - 0.1)
            else:
                s.fs[j.dev] = "exists"

        s.fs.update(
            {
                j.dev / "idVendor": "1209",
                j.dev / "idProduct": "0001",
                j.dev / "speed": link,
                j.dev / "devnum": "17",
            }
        )
        s.onwait = tick
        j.sleep = lambda server, a: calls.append((server, a["dev"]))
        with self.assertRaises(End):
            j.main()
        self.assertFalse(any("TypeError" in str(e) for e in s.events), s.events)
        return calls

    def test_approved_main(self):
        self.assertEqual(self.simulate_main(), [(PID, "17")])
        self.assertNotIn(self.j.armed, self.s.fs)

    def test_unapproved_main(self):
        self.assertFalse(self.simulate_main(approve=False))

    def test_slow_connection_not_armed(self):
        self.assertFalse(self.simulate_main(link="480"))

    def test_short_connection_not_armed(self):
        self.assertFalse(self.simulate_main(disconnect_at=12))
        self.assertNotIn(self.j.armed, self.s.fs)

    def test_ok(self):
        self.s.cycle()
        self.clean()
        self.assertEqual(len(self.s.commands), 1)
        self.assertIn(("resume", (1, 0), 26.5, "SC7", "WARM", PID), self.s.events)
        self.assertIn(("USB after resume", "5000", "server PID retained", True), self.s.events)

    def test_idle_hold_restarts(self):
        p = self.j.xc / "power/runtime_status"
        self.s.onwait = lambda: self.s.fs.__setitem__(p, "active" if 3.0 < self.s.t < 3.4 else "suspended")
        self.s.cycle()
        self.assertGreaterEqual(self.s.commands[0], 7.55)
        self.clean()

    def test_active_timeout(self):
        self.s.fs[self.j.roots[1] / "power/runtime_status"] = "active"
        self.blocked()
        self.assertTrue(10 <= self.s.t < 11)
        self.clean()

    def test_guard_blocks(self):
        for key, value in [
            ("/sys/power/mem_sleep", "[s2idle] deep"),
            ("/proc/cmdline", ""),
            ("/proc/device-tree/compatible", "nvidia,p3768-0000+p3767-0001-other"),
            ("/etc/nv_tegra_release", "# R36 (release), REVISION: 4.7,"),
            ("/sys/module/tegra_xudc", "loaded"),
            ("/proc/locks", ""),
            (self.s.fail, "1"),
            (self.j.bt / "idVendor", "9999"),
            (self.j.base / "1-1", "480"),
            (self.j.dev, "5000"),
            (self.j.clocks[1] / "device/power/wakeup", "disabled"),
            *((p / "power/wakeup", "disabled") for p in self.j.paths),
        ]:
            with self.subTest(path=key):
                self.setUp()
                self.s.fs[self.s.F(key)] = value
                self.blocked()
                self.assertFalse(self.s.writes)

    def test_locks(self):
        for which in range(2):
            self.setUp()
            self.s.denylock = which
            self.blocked()
            self.clean()

    def test_hold_and_inhibitors(self):
        for attr, value in [
            ("hold", "jetlink-web-awake.service"),
            ("connected", "device"),
            ("inhibitors", "user sleep block"),
            ("proc", 99),
        ]:
            with self.subTest(attr=attr):
                self.setUp()
                setattr(self.s, attr, value)
                self.blocked()
                self.clean()

    def test_kernel_errors(self):
        for err in (
            "PWRDOWN_ERR",
            "CBB fault",
            "usb2-port2: attempt power cycle",
            "Cannot enable",
            "failed to suspend",
            "tegra-xudc: usage count underflow",
        ):
            with self.subTest(err=err):
                self.setUp()
                self.s.errors = err
                self.blocked()
                self.clean()
        self.s.errors = "ramoops: using memory"
        self.assertIsNone(self.j.unsafe())

    def test_rtc_busy(self):
        self.s.fs[self.s.alarms[1]] = "500"
        self.blocked()
        self.clean(("", "500"))
        self.assertFalse(self.s.writes)

    def test_unreadable_rtc(self):
        self.s.read_errors.add(self.s.alarms[1])
        self.blocked()
        self.assertFalse(self.s.writes)

    def test_partial_arm(self):
        self.s.write_errors.add(self.s.alarms[1])
        self.blocked()
        self.clean()

    def test_expired_permission(self):
        self.s.approval = lambda: False
        self.blocked()
        self.clean()

    def test_usb_reappears_during_approval(self):
        self.s.approval = lambda: self.s.fs.setdefault(self.j.dev, "present")
        self.blocked()
        self.clean()

    def test_alarm_changed_during_approval(self):
        self.s.approval = lambda: self.s.fs.update({self.s.alarms[1]: "55555"}) or True
        self.blocked()
        self.clean(("", "55555"))

    def test_alarm_recovery_retries(self):
        self.s.approval = lambda: self.s.write_errors.add(self.s.alarms[0]) or False
        self.blocked()
        self.assertTrue(self.j.state.exists())
        self.assertEqual(self.s.fs[self.s.alarms[1]], "")
        self.s.write_errors.clear()
        self.j.cleanup()
        self.clean()
        self.j.cleanup()

    def test_bt_recovery_retries(self):
        self.s.approval = lambda: self.s.write_errors.add(self.j.ctl) or False
        self.blocked()
        self.assertTrue(self.j.state.exists())
        self.assertFalse(any(self.s.fs[a] for a in self.s.alarms))
        self.s.write_errors.clear()
        self.j.cleanup()
        self.clean()

    def test_suspend_failed(self):
        self.s.onresume = lambda: self.s.fs.update({self.s.fail: "1"})
        with self.assertRaisesRegex(RuntimeError, "resume"):
            self.s.cycle()
        self.clean()

    def test_resume_stall(self):
        self.s.onresume = lambda: None
        with self.assertRaisesRegex(RuntimeError, "resume"):
            self.s.cycle()
        self.assertTrue(13 <= self.s.t - self.s.commands[0] < 14)
        self.clean()

    def test_reboot(self):
        def reset():
            self.s.resume_ok()
            self.s.fs[self.j.boot] = "boot2"

        self.s.onresume = reset
        with self.assertRaisesRegex(RuntimeError, "resume"):
            self.s.cycle()
        self.clean()

    def test_reconnect_480_observed(self):
        def slow():
            self.s.resume_ok()
            self.s.fs[self.j.dev / "speed"] = "480"

        self.s.onresume = slow
        self.s.cycle()
        self.assertIn(("USB 480 after resume",), self.s.events)
        self.assertGreaterEqual(self.s.t - self.s.commands[0], 25)
        self.clean()

    def test_once(self):
        self.s.issue()
        self.assertEqual(self.j.consume(PID, "17"), APPROVAL)
        with self.assertRaises(FileNotFoundError):
            self.j.consume(PID, "17")

    def test_file_properties(self):
        for k, v in [("file_uid", 1000), ("file_mode", 0o100640), ("file_mode", 0o10600), ("file_links", 2)]:
            with self.subTest(k=k, v=v):
                self.setUp()
                setattr(self.s, k, v)
                self.s.issue()
                with self.assertRaises(RuntimeError):
                    self.j.consume(PID, "17")

    def test_reject_wrong_proof(self):
        for changes in [
            {"boot": ""},
            {"boot": "other"},
            {"dev": "18"},
            {"pid": 99},
            {"pid": float(PID)},
            {"extra": 1},
            {"at": 0.1},
            {"at": -2.51},
            {"at": float("nan")},
        ]:
            with self.subTest(changes=changes):
                self.s.issue(**changes)
                with self.assertRaises(RuntimeError):
                    self.j.consume(PID, "17")
                self.assertFalse(self.j.armed.exists())

    def test_bad_file(self):
        for raw in [b"bad", b"{}", b"[]", b"0" * 513, b""]:
            self.s.fs[self.j.armed] = raw
            with self.assertRaises((RuntimeError, ValueError)):
                self.j.consume(PID, "17")
            self.assertFalse(self.j.armed.exists())

    def test_expiry_during_idle(self):
        self.s.t = 13
        self.blocked()
        self.clean()

    def test_new_ticket(self):
        self.s.issue()
        self.blocked()
        self.clean()

    def test_server_change_in_final_check(self):
        self.s.approval = lambda: self.s.__setattr__("proc", 99) or True
        self.blocked()
        self.clean()

    def test_usb_transient_reconnect(self):
        for msg in [
            "usb 2-2: new SuperSpeed USB device number 18 using tegra-xusb",
            "usb 1-1: new high-speed USB device number 3 using tegra-xusb",
            "usb 2-2: USB disconnect, device number 18",
        ]:
            with self.subTest(msg=msg):
                self.setUp()
                self.s.usb_events += "\n[    1.000000] ssikssik kernel: " + msg
                self.blocked()
                self.clean()

    def test_wrong_usb_disconnect(self):
        self.s.usb_events = self.s.usb_events.replace("number 17", "number 1")
        self.blocked()
        self.clean()

    def test_aged_usb_disconnect(self):
        self.s.t = 1.0
        with self.assertRaises(RuntimeError):
            self.j.confirm(dict(APPROVAL, at=1.0), PID)

    def test_old_trial_marker_cannot_shorten_recovery_deadline(self):
        self.s.fs[self.j.P("/run/ssikssik-sc7-usb-trial")] = ""
        self.s.cycle()
        self.clean()
        self.assertEqual(len(self.s.commands), 1)


if __name__ == "__main__":
    unittest.main()
