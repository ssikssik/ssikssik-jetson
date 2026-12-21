"""Exercise the real installer selection and checksum steps without root or hardware."""
import hashlib
from pathlib import Path
import re
import subprocess
import tempfile
import unittest


STABLE = "0.10.4-ssikssik-0.6"
NOO = "0.10.4-ssikssik-0.7"
SOURCE = Path(__file__).with_name("install-n16.sh").read_text()


class NooInstall(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.source = SOURCE
        self.bundles = self.root / "offline files"
        self.bundles.mkdir()
        self.current = self.root / "current"
        self.current.mkdir()
        self.installed = self.current / "VERSION"
        for version, key in ((STABLE, "sha256"), (NOO, "noo_sha256")):
            package = self.bundles / f"jetlink-server-{version}-linux-aarch64.tar.gz"
            package.write_bytes(version.encode())
            digest = hashlib.sha256(package.read_bytes()).hexdigest()
            Path(str(package) + ".sha256").write_text(f"{digest}  {package.name}\n")
            self.source = re.sub(rf"^readonly {key}=\S+$", f"readonly {key}={digest}", self.source, flags=re.M)

    def run_steps(self, *args):
        start = self.source.index("# Check under the install lock")
        end = self.source.index('install -d -m 0755 "$root"', start)
        script = self.source[:self.source.index('[[ $EUID')] + """
root=$PWD
curl() { echo 'network attempted'; exit 22; }
""" + self.source[start:end] + '\necho "$target_version"'
        return subprocess.run(["bash", "-c", script, "install", *map(str, args)], cwd=self.root,
                              capture_output=True, text=True)

    def test_busy_gpu_or_unreadable_load_blocks_probe(self):
        source = (Path(__file__).parent / "noo-v8/idle-gpu.sh").read_text()
        script = source.replace("/sys/devices/platform/bus@0/17000000.gpu/load", '"$1"')
        script += "\nsleep() { true; }\nidle_gpu \"$1\"\n"
        load = self.root / "gpu load"
        for value, allowed in ((None, False), ("", False), ("not available", False),
                               ("0", True), ("49", True), ("50", False), ("965", False)):
            if value is not None:
                load.write_text(value + "\n")
            result = subprocess.run(["bash", "-eu", "-c", script, "check", load], capture_output=True)
            self.assertEqual(result.returncode == 0, allowed, value)

    def test_default_release_readers(self):
        self.assertEqual(re.findall(r"^readonly version=(\S+)$", SOURCE, re.M), [STABLE])
        self.assertEqual(len(re.findall(r"^readonly sha256=([0-9a-f]{64})$", SOURCE, re.M)), 1)
        self.assertEqual(re.findall(r"^version=(\S+)$", SOURCE, re.M), ["0.10.4-ssikssik-n16.5"])
        for flag, expected in (([], STABLE), (["--noo-v8"], NOO)):
            result = self.run_steps("--parked", *flag, "--offline", self.bundles)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.splitlines()[-1], expected)

    def test_noo_requires_parked_and_offline(self):
        for args in (("--parked", "--noo-v8"), ("--noo-v8", "--offline", self.bundles),
                     ("--parked", "--noo-v8", "--offline", ""), ("--parked", "--noo-v8", self.bundles),
                     ("--parked", "--rollback-noo-v8", "--offline", self.bundles)):
            result = self.run_steps(*args)
            self.assertNotEqual(result.returncode, 0, args)
            self.assertNotIn("network attempted", result.stdout)

    def test_reject_corrupt_or_relabelled_archive(self):
        package = self.bundles / f"jetlink-server-{NOO}-linux-aarch64.tar.gz"
        package.write_bytes(b"corrupt")
        for forged_checksum in (False, True):
            if forged_checksum:
                digest = hashlib.sha256(package.read_bytes()).hexdigest()
                Path(str(package) + ".sha256").write_text(f"{digest}  {package.name}\n")
            result = self.run_steps("--parked", "--noo-v8", "--offline", self.bundles)
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn("network attempted", result.stdout)

    def test_no_implicit_downgrade(self):
        self.installed.write_text(NOO + "\n")
        for args in ([], ["--offline", self.bundles]):
            result = self.run_steps("--parked", *args)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("--rollback-noo-v8", result.stderr)
            self.assertNotIn("network attempted", result.stdout)
        for flag, expected in (("--noo-v8", NOO), ("--rollback-noo-v8", STABLE)):
            result = self.run_steps("--parked", flag, "--offline", self.bundles)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.splitlines()[-1], expected)
