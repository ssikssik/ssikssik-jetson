from contextlib import nullcontext
import hashlib
import json
import re
import runpy
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import model_setup as models


class ModelTests(unittest.TestCase):
    def test_usb_uses_active_release_not_legacy_metadata(self):
        folder = Path(__file__).parent
        text = (folder / "install-n16.sh").read_text()
        self.assertEqual(re.findall(r"^version=(\S+)$", text, re.M), ["0.10.4-ssikssik-n16.5"])
        legacy, = re.findall(r"^sha256=([a-f0-9]{64})$", text, re.M)
        version, = re.findall(r"^readonly version=(\S+)$", text, re.M)
        digest, = re.findall(r"^readonly sha256=([a-f0-9]{64})$", text, re.M)
        self.assertRegex(version, r"^0\.10\.4-ssikssik-0\.[1-9][0-9]*$")
        self.assertNotEqual(legacy, digest)
        latest, = re.findall(r"^readonly latest_version=(\S+)$", text, re.M)
        self.assertRegex(latest, r"^0\.10\.4-ssikssik-0\.[1-9][0-9]*(?:\.[1-9][0-9]*)?$")
        package = runpy.run_path(str(folder / "install-usb.py"))["package"]
        with tempfile.TemporaryDirectory() as tmp:
            package.__globals__["CACHE"] = Path(tmp)
            with self.assertRaises(FileNotFoundError) as exc:
                package(False)
            channel = "letter" if "readonly letter_version=" in text else "latest"
            active, = re.findall(rf"^readonly {channel}_version=(\S+)$", text, re.M)
            archive = f"jetlink-server-{active}-linux-aarch64.tar.gz"
            self.assertEqual(Path(exc.exception.filename).name, archive + ".sha256")
            # Use distinct mock packages so a USB installer reading the frozen
            # digest with the active filename fails this check.
            data = active.encode()
            active_hash = hashlib.sha256(data).hexdigest()
            (Path(tmp) / archive).write_bytes(data)
            (Path(tmp) / (archive + ".sha256")).write_text(f"{active_hash}  {archive}\n")
            staged = re.sub(rf"^readonly {channel}_sha256=\S+$", f"readonly {channel}_sha256={active_hash}", text, flags=re.M)
            (Path(tmp) / "install-n16.sh").write_text(staged)
            package.__globals__["ROOT"] = Path(tmp)
            self.assertEqual(package(False)[archive], data)
            (Path(tmp) / (archive + ".sha256")).write_text(f"{digest}  {archive}\n")
            with self.assertRaises(ValueError):
                package(False)

    def test_usb_letter_release(self):
        folder = Path(__file__).parent
        package = runpy.run_path(str(folder / "install-usb.py"))["package"]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            package.__globals__.update(CACHE=root, ROOT=root)
            installer = root / "install-n16.sh"
            text = (folder / installer.name).read_text()
            text = re.sub(r"^readonly letter_(?:version|sha256)=.*\n", "", text, flags=re.M)
            version = "0.10.4-ssikssik-0.9.2a"
            archive = f"jetlink-server-{version}-linux-aarch64.tar.gz"
            data = version.encode()
            digest = hashlib.sha256(data).hexdigest()
            meta = f"readonly letter_version={version}\nreadonly letter_sha256={digest}\n"
            installer.write_text(text + meta)
            files = {archive: data, archive + ".sha256": f"{digest}  {archive}\n".encode()}
            base = f"https://github.com/ssikssik/ssikssik-jetson/releases/download/v{version}/"

            def download(command, check):
                self.assertTrue(check)
                name = command[-1].rsplit("/", 1)[-1]
                self.assertEqual(command[-1], base + name)
                Path(command[command.index("-o") + 1]).write_bytes(files[name])

            with patch("subprocess.run", side_effect=download):
                self.assertEqual(package(True)[archive], data)
            self.assertEqual(package(False)[archive], data)
            (root / archive).write_bytes(version[:-1].encode())
            with self.assertRaises(ValueError):
                package(False)
            (root / archive).write_bytes(data)
            for bad in (meta*2, meta.splitlines()[0], meta.replace("2a", "2aa")):
                installer.write_text(text + bad)
                with self.assertRaises(ValueError):
                    package(False)

    def test_menu(self):
        self.assertEqual(len({row["sha"][:16] for row in models.CATALOG}), 43)
        self.assertEqual(models.select("5")[0]["name"], "Springbok")
        for answers, numbers in [(["1"], []), (["2"], [9, 10, 11, 41]),
                                 (["3"], list(range(1, 44)))]:
            with patch("builtins.input", side_effect=answers), patch("builtins.print"):
                self.assertEqual(models.select("menu"), [models.CATALOG[i-1] for i in numbers])
        for invalid in ("", "0", "44", "1,", "-1"):
            with self.assertRaises(ValueError):
                models.select(invalid)

    def test_t6w5_source(self):
        row, = models.select("41")
        self.assertEqual(row["name"], "N16 KR T6w5 (v9)")
        self.assertEqual(row["size"], 817151022)
        self.assertEqual(row["sha"], "2cfe2d7873b56a2b7b53b594a9d14fe51afffccdedf6a63dc566c6a25c7f219a")
        self.assertEqual(next(models.sources(row, row["sha"])), row["url"])
        self.assertIn("ssid=a23dac96ecbe45f5b3a3d7dbb420dd3f", row["url"])

    def test_ls2_sources(self):
        for number, name, sha, ssid in (
                ("42", "LS2 Nav v2 A0", "27760d1f4b506c4003d8e9a3b802b5c7eb755762c723b09056dbf0f9ad4cc9f7",
                 "4548806a63b5447f9674e6365772b5b2"),
                ("43", "LS2 Nav L10B", "5f6ce9e2e401edb76171957b3f5d424a3590dc481b49653a327532c8f418f117",
                 "bee3c7ad1c6a4db595ee257c8c4dadcb")):
            row, = models.select(number)
            self.assertEqual((row["name"], row["size"], row["sha"]), (name, 793583033, sha))
            self.assertEqual(next(models.sources(row, row["sha"])), row["url"])
            self.assertIn(f"ssid={ssid}&fid={ssid}", row["url"])
            self.assertNotIn(row, models.select("n16"))

    def test_etcw_source(self):
        row, = models.select("40")
        self.assertEqual(row["name"], "ETCW Driving")
        self.assertEqual(row["size"], 768748828)
        self.assertTrue(next(models.sources(row, row["sha"])).startswith(
            "https://huggingface.co/datasets/sunnypilot/sunnypilot_models_v1/resolve/main/models/onnx/ETCW"))

    def test_checklist(self):
        def run(keys):
            with patch("builtins.input", return_value="4"), patch("builtins.print"), \
                 patch.object(models, "keyboard", return_value=nullcontext(iter(keys).__next__)):
                return models.select("menu")

        self.assertEqual(run(["down"] * 8 + [" ", "down", " ", " ", "down", " ", "\r"]), models.select("9,11"))
        self.assertEqual(run(["a", "\r"]), models.CATALOG)
        self.assertEqual(run(["a", "a", "\r", "up", " ", "\n"]), models.select("43"))
        with self.assertRaises(SystemExit):
            run([" ", "q"])
        self.assertEqual(models.windows_key(iter("\xe0P").__next__), "down")
        self.assertEqual(models.windows_key(iter("\x00H").__next__), "up")
        self.assertIn("[x] 11. N16 KR v8", "".join(models.checklist_lines(10, {10}, 10)))

    def test_cache_and_checksums(self):
        row = dict(name="test", size=3, sha=hashlib.sha256(b"abc").hexdigest())
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = models.model_path(root, row)
            with patch.object(models, "download", lambda p, r: p.write_bytes(b"bad")):
                with self.assertRaises(ValueError):
                    models.ensure_model(root, row)
                self.assertFalse(path.exists())
            path.write_bytes(b"abc")
            with patch.object(models, "receive_usb") as receive:
                self.assertEqual(models.ensure_model(root, row, "test"), path)
                receive.assert_not_called()

    def test_engine_requires_valid_plan(self):
        with tempfile.TemporaryDirectory() as tmp, patch("subprocess.run") as run:
            root = Path(tmp)
            row = models.CATALOG[10]
            path = models.model_path(root, row)
            path.touch()
            (root / "engines").mkdir()
            meta = root / "engines" / (row["sha"][:16] + ".trt10.Orin-sm87.json")
            meta.write_text(json.dumps(dict(backend="trt", spec=dict(
                sha256=row["sha"], nbytes=row["size"], frame_skip=4))))
            with self.assertRaises(RuntimeError):
                models.build_engine(root, row, path)
            meta.with_suffix(".plan").write_bytes(b"plan")
            models.build_engine(root, row, path)
            self.assertEqual(run.call_args.args[0][-2:], ["--frame-skip", "4"])

    def test_server_owns_plan_space_check(self):
        with tempfile.TemporaryDirectory() as tmp, patch("shutil.disk_usage") as usage:
            root = Path(tmp)
            row = models.CATALOG[-1]
            usage.return_value.free = 8_000_000_000 + row["size"] - 1
            with self.assertRaises(OSError):
                models.check_space(root, [row], True)
            usage.return_value.free += 1
            models.check_space(root, [row], True)
            models.model_path(root, row).touch()
            usage.return_value.free = 1
            models.check_space(root, [row], True)

    def test_batch_preserves_preinstall_engine_between_builds(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            marker = root / "last-loaded.json"
            marker.write_bytes(b"original")

            def build(*args):
                self.assertEqual(marker.read_bytes(), b"original")
                marker.write_bytes(b"temporary")

            with patch.object(models, "cache_root", return_value=root), patch("signal.signal"), \
                 patch.object(models, "check_space"), patch.object(models, "ensure_model"), \
                 patch.object(models, "build_engine", side_effect=build), patch("subprocess.run"), \
                 patch.object(models, "LOCK", root / "lock"), patch("time.sleep"):
                models.install(models.select("n16"), None)
            self.assertEqual(marker.read_bytes(), b"original")

    def test_failure_restarts_service_and_restores_pick(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pick = root / "pick.json"
            pick.write_bytes(b"initial")

            def fail(*args):
                pick.write_bytes(b"changed")
                raise subprocess.CalledProcessError(1, "build")

            with patch.object(models, "cache_root", return_value=root), patch("signal.signal"), \
                 patch.object(models, "check_space"), patch.object(models, "ensure_model"), \
                 patch.object(models, "build_engine", side_effect=fail), patch("subprocess.run") as run, \
                 patch.object(models, "LOCK", root / "lock"):
                with self.assertRaises(subprocess.CalledProcessError):
                    models.install(models.select("n16"), None)
                self.assertEqual(pick.read_bytes(), b"initial")
                run.assert_called_with(["systemctl", "start", models.SERVICE], check=True)

    def test_reverse_role_and_late_sysfs(self):
        installer = Path(__file__).with_name("install-n16.sh").read_text()
        script = installer.split("cat > \"$tmp_script\" <<'PY'\n")[1].split("\nPY\n")[0]
        ns = {}
        exec(compile(script, "jetlink-usbc-awake.py", "exec"), ns)
        with tempfile.TemporaryDirectory() as tmp:
            ftype = Path(tmp) / "ftype"
            monitor = ns["CableMonitor"]()
            self.assertFalse(monitor.attached(ftype, 0))
            ftype.write_text("SOURCE(8)\n")
            self.assertTrue(monitor.attached(ftype, 2))
            self.assertTrue(monitor.attached(ftype, 320))
            ftype.unlink()
            self.assertTrue(monitor.attached(ftype, 324))
            ftype.write_text("SINK(16)\n")
            self.assertTrue(monitor.attached(ftype, 328))
            ftype.write_text("NOTYPE(0)\n")
            self.assertTrue(monitor.attached(ftype, 330))
            self.assertFalse(monitor.attached(ftype, 338))
            for value in ("AUDIOACC(1)", "DEBUGACC(2)", "NOTSINK(16)", "", "SOURCE(0)"):
                ftype.write_text(value)
                self.assertFalse(monitor.attached(ftype, 340))
            ftype.write_text("SINK(16)")
            self.assertTrue(monitor.attached(ftype, 342))
            ftype.unlink()
            self.assertFalse(monitor.attached(ftype, 352))

    def test_installer_ships_dual_port_usbc_awake_guard(self):
        import fcntl
        import os

        installer = Path(__file__).parent / "install-n16.sh"
        text = installer.read_text(encoding="utf-8")
        subprocess.run(["bash", "-n", str(installer)], check=True)
        match = re.search(r"cat > \"\$tmp_script\" <<'PY'\n(.*?)\nPY\n", text, re.S)
        self.assertIsNotNone(match)
        script = match.group(1)
        self.assertIn("/run/jetlink-awake.lock", script)
        self.assertIn("/sys/bus/i2c/devices/1-0025/fusb301/ftype", script)
        self.assertIn("jetlink-usbc-awake.service", text)
        self.assertNotIn("tegra-xusb/unbind", text)

        ns = {}
        exec(compile(script, "jetlink-usbc-awake.py", "exec"), ns)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ftype = root / "ftype"
            lock_path = root / "jetlink-awake.lock"
            guard = ns["AwakeLockGuard"](lock_path)

            ftype.write_text("SINK(16)\n", encoding="utf-8")
            monitor = ns["CableMonitor"]()
            self.assertTrue(monitor.attached(ftype, 0))
            self.assertTrue(guard.acquire())
            # Exclusive non-blocking flock (same check as jetlink-server Sleeper.idle()) must block.
            probe_fd = os.open(lock_path, os.O_RDWR)
            try:
                with self.assertRaises(BlockingIOError):
                    fcntl.flock(probe_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            finally:
                os.close(probe_fd)

            # Inode replacement must re-acquire cleanly.
            lock_path.unlink()
            self.assertTrue(guard.acquire())
            probe_fd = os.open(lock_path, os.O_RDWR)
            try:
                with self.assertRaises(BlockingIOError):
                    fcntl.flock(probe_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            finally:
                os.close(probe_fd)

            # Switching to USB-A (fusb301 detached) releases the lock so SC7 sleep resumes.
            ftype.write_text("NONE(0)\n", encoding="utf-8")
            self.assertFalse(monitor.attached(ftype, 20))
            self.assertTrue(guard.release())
            probe_fd = os.open(lock_path, os.O_RDWR)
            try:
                fcntl.flock(probe_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                fcntl.flock(probe_fd, fcntl.LOCK_UN)
            finally:
                os.close(probe_fd)


if __name__ == "__main__":
    unittest.main()
