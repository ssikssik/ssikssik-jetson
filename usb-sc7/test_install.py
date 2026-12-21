"""Exercise file replacement and recovery without touching systemd or a real Jetson."""

import json
import runpy
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import Mock


class Installer(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        self.lib = root / "lib"
        self.system = root / "system"
        self.lib.mkdir()
        self.system.mkdir()
        self.apply = runpy.run_path(str(Path(__file__).with_name("install.py")))["apply"]
        self.g = self.apply.__globals__
        self.unit = self.g["UNIT"]
        self.service = self.system / self.unit
        self.backup = self.lib / ".usb-sc7-install.json"
        self.key = self.lib / "pair"
        self.key.write_bytes(bytes(range(32)))
        self.key.chmod(0o600)
        self.helper = root / "helper"
        self.helper.write_text("ssikssik-sc7-v1 /usr/local/lib/ssikssik-sc7/approve.py")
        self.host = Mock(return_value=True)
        self.speed = "5000"
        runtime = {
            "valid": self.host,
            "host": self.host,
            "btok": self.host,
            "dev": root / "dev",
            "read": lambda p: {
                "idVendor": "1209",
                "idProduct": "0001",
                "speed": self.speed,
                "mem_sleep": "s2idle [deep]",
            }[Path(p).name],
            "stats": lambda: (4, 0),
            "unsafe": lambda: False,
            "mainpid": lambda unit: 345,
        }
        self.ctl = Mock()
        self.g.update(
            LIB=self.lib,
            SYSTEM=self.system,
            RUN=root,
            HELPER=self.helper,
            runpy=NS(run_path=lambda path: runtime),
            control=self.ctl,
            subprocess=Mock(check_output=Mock(return_value="not-found")),
            time=Mock(),
        )

    def test_fresh_idempotent_and_rollback(self):
        self.apply("install")
        self.assertTrue(self.service.exists())
        self.assertEqual((self.lib / "approve.py").stat().st_mode & 0o777, 0o600)
        self.assertNotIn("pair", json.loads(self.backup.read_text())["original"])
        self.ctl.reset_mock()
        self.apply("install")
        self.assertFalse(any(call.args[0] == "stop" for call in self.ctl.call_args_list))
        self.apply("rollback")
        self.assertEqual(list(self.lib.iterdir()), [self.key])
        self.assertEqual(list(self.system.iterdir()), [])

    def test_prototype_rollback(self):
        original = {
            "jet.py": "# prior controller",
            "approve.py": "# prior approval",
            self.unit: "# prior service",
        }
        for name, value in original.items():
            path = self.service if name == self.unit else self.lib / name
            path.write_text(value)
            path.chmod(self.g["MODES"][name])
        self.g["PROTOTYPE"] = self.g["hashes"](original)
        self.apply("install")
        self.apply("rollback")
        self.assertEqual(self.service.read_text(), original[self.unit])
        self.assertEqual((self.lib / "jet.py").read_text(), original["jet.py"])
        self.assertEqual((self.lib / "approve.py").read_text(), original["approve.py"])

    def test_start_failure_unwinds(self):
        def fail(*args):
            if args == ("is-active", "--quiet", self.unit):
                raise RuntimeError("unavailable")

        self.ctl.side_effect = fail
        with self.assertRaisesRegex(RuntimeError, "unavailable"):
            self.apply("install")
        self.assertEqual(list(self.lib.iterdir()), [self.key])
        self.assertEqual(list(self.system.iterdir()), [])

    def test_unmanaged_or_edited_files(self):
        jet = self.lib / "jet.py"
        jet.write_text("# custom")
        with self.assertRaises(RuntimeError):
            self.apply("install")
        self.assertEqual(jet.read_text(), "# custom")
        jet.unlink()
        self.apply("install")
        jet.write_text("# edit")
        for action in ("install", "rollback"):
            with self.assertRaises(RuntimeError):
                self.apply(action)
            self.assertEqual(jet.read_text(), "# edit")

    def test_unprepared_jetson(self):
        self.host.return_value = False
        with self.assertRaisesRegex(RuntimeError, "호스트"):
            self.apply("install")
        self.host.return_value = True
        self.speed = "480"
        with self.assertRaisesRegex(RuntimeError, "5Gbps"):
            self.apply("install")
        self.helper.write_text("old")
        with self.assertRaisesRegex(RuntimeError, "서버"):
            self.apply("install")
        self.key.chmod(0o644)
        with self.assertRaisesRegex(RuntimeError, "권한"):
            self.apply("install")
        self.key.unlink()
        self.key.symlink_to(self.helper)
        with self.assertRaisesRegex(RuntimeError, "권한"):
            self.apply("install")
        self.ctl.assert_not_called()

    def test_activity_blocks_changes(self):
        for marker in ("usb-armed", "usb-trial", "state"):
            f = self.g["RUN"] / ("ssikssik-sc7-" + marker)
            f.touch()
            with self.assertRaisesRegex(RuntimeError, "절전 동작"):
                self.apply("install")
            f.unlink()
        self.ctl.assert_not_called()
