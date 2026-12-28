"""Exercise the real installer selection and checksum steps without root or hardware."""
import hashlib
from pathlib import Path
import re
import subprocess
import tempfile
import unittest


PREVIOUS = "0.10.4-ssikssik-0.8"
BRIDGE = "0.10.4-ssikssik-0.9"
BRIDGE_SHA256 = "6a8f56b22bdef3682cf75e66575dc4968816d9bbc8ceedf3723dc43db595ad28"
STABLE = "0.10.4-ssikssik-0.9.2"
PREFIX_BRIDGE = "0.10.4-ssikssik-0.9.4"
PREFIX_BRIDGE_SHA256 = "544b879555f88d969b09a0dcce3c7e2980bc0edd0b4f30825fea1948c827f45c"
CURRENT = "0.11.2-ssikssik-0.9.8a"
CURRENT_SHA256 = "6c8cc4ba9ab6e377828f1027d421979367c82a1921bc352eb25f0c204ae15f85"
LETTER = STABLE + "a"
SOURCE = Path(__file__).with_name("install-n16.sh").read_text()


class NooInstall(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        # Exercise the numeric-only installer even after the optional channel goes live.
        self.source = re.sub(r"^readonly (?:letter|next_prefix)_(?:version|sha256)=.*\n", "", SOURCE, flags=re.M)
        self.source = re.sub(r"^readonly latest_version=\S+$", f"readonly latest_version={STABLE}", self.source, flags=re.M)
        self.bundles = self.root / "offline files"
        self.bundles.mkdir()
        self.current = self.root / "current"
        self.current.mkdir()
        self.installed = self.current / "VERSION"
        for version, key in ((STABLE, "latest_sha256"), (PREVIOUS, "previous_sha256")):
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

    def test_jetpack_722_selects_and_verifies_only_its_own_bundle(self):
        version = CURRENT
        archive = f"jetlink-server-{version}-linux-aarch64-trt11.tar.gz"
        payload = b"trt11"
        digest = hashlib.sha256(payload).hexdigest()
        (self.bundles / archive).write_bytes(payload)
        (self.bundles / (archive + ".sha256")).write_text(f"{digest}  {archive}\n")
        source = re.sub(r"^readonly trt11_sha256=[a-f0-9]{64}$", f"readonly trt11_sha256={digest}", SOURCE, flags=re.M)
        prefix = source[:source.index('[[ $EUID')]
        platform = source[source.index('l4t=$(dpkg-query'):source.index('# Some carrier boards')]
        download = source[source.index('# Check under the install lock'):source.index('install -d -m 0755 "$root"')]
        script = 'dpkg-query() { echo 39.2.2-test; }\n' + prefix + platform + 'root=$PWD\n' + download
        result = subprocess.run(["bash", "-c", script, "install", "--parked", "--offline", str(self.bundles)],
                                cwd=self.root, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(archive, result.stdout)

        # A same-version legacy filename never satisfies the 7.2.2 install.
        (self.bundles / archive).rename(self.bundles / archive.replace("-trt11", ""))
        (self.root / archive).unlink()
        result = subprocess.run(["bash", "-c", script, "install", "--parked", "--offline", str(self.bundles)],
                                cwd=self.root, capture_output=True)
        self.assertNotEqual(result.returncode, 0)

    def test_s2b_installer_requires_opt_in_and_matches_jetpack(self):
        source = SOURCE[:SOURCE.index('[[ $EUID')]
        source += SOURCE[SOURCE.index('l4t=$(dpkg-query'):SOURCE.index('# Some carrier boards')]
        source += '\nprintf "%s %s %s\\n" "$target_version" "$archive" "$expected_hash"\n'
        fields = dict(re.findall(r"^readonly (s2b_\w+)=(\S+)$", SOURCE, re.M))
        version = fields["s2b_version"]
        for patch, suffix, channel in ((1, "", "s2b_sha256"), (2, "-trt11", "s2b_trt11_sha256")):
            script = f'function dpkg-query {{ echo 39.2.{patch}-test; }}\n' + source
            result = subprocess.run(["bash", "-c", script, "install", "--parked", "--s2b"],
                                    capture_output=True, text=True, check=True)
            self.assertEqual(result.stdout.split(), [version, f"jetlink-server-{version}-linux-aarch64{suffix}.tar.gz",
                                                     fields[channel]])
            stable = subprocess.run(["bash", "-c", script, "install", "--parked"],
                                    capture_output=True, text=True, check=True)
            self.assertEqual(stable.stdout.split()[0], CURRENT)

    def test_superseded_preview_only_replaced_by_explicit_s2b_install(self):
        rank = SOURCE[SOURCE.index("die()"):SOURCE.index("release_version=$latest_version")]
        checks = SOURCE[SOURCE.index("# Check under the install lock"):SOURCE.index('for file in "$archive"')]
        script = rank + 'root=$PWD\ns2b=$1\ntarget_version=$2\nrollback_noo=0\n' + checks
        for active, opt_in, target, allowed in (
            ("0.9.9", "1", "0.9.8a", True),
            ("0.9.9", "0", "0.9.8", False),
            ("0.9.9", "1", "0.9.8", False),
            ("0.9.9a", "1", "0.9.8a", False),
            ("0.9.8", "1", "0.9.8a", True),
        ):
            self.installed.write_text(f"0.11.2-ssikssik-{active}\n")
            result = subprocess.run(["bash", "-c", script, "install", opt_in, f"0.11.2-ssikssik-{target}"],
                                    cwd=self.root, capture_output=True, text=True)
            self.assertEqual(result.returncode == 0, allowed, (active, opt_in, target, result.stderr))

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

    def test_ssh_installers_pin_matching_release_files(self):
        root = Path(__file__).parent
        commits = []
        for installer in ("install-ssh.sh", "install-n16.ps1"):
            script = (root / installer).read_text()
            commit, = re.findall(r"^base=https://raw\.githubusercontent\.com/ssikssik/ssikssik-jetson/([a-f0-9]{40})$", script, re.M)
            commits.append(commit)
            for filename in ("install-n16.sh", "model_setup.py", "models.json"):
                digest = hashlib.sha256((root / filename).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
                self.assertIn(f"echo {digest} $folder/{filename} | sha256sum -c -", script)
            self.assertNotIn("install-helper.sh", script)
        self.assertEqual(commits[0], commits[1])

    def check_online_target(self, source, version, digest):
        script = source[:source.index('[[ $EUID')] + 'printf "%s %s\\n" "$url/$archive" "$expected_hash"'
        result = subprocess.run(["bash", "-c", script, "check", "--parked"], capture_output=True, text=True, check=True)
        self.assertEqual(result.stdout.split(), [
            f"https://github.com/ssikssik/ssikssik-jetson/releases/download/v{version}/jetlink-server-{version}-linux-aarch64.tar.gz",
            digest,
        ])

    def test_online_release_url_and_digest(self):
        self.check_online_target(self.source, STABLE, hashlib.sha256(STABLE.encode()).hexdigest())
        self.assertEqual(re.findall(r"^readonly latest_sha256=(\S+)$", SOURCE, re.M), [PREFIX_BRIDGE_SHA256])
        self.check_online_target(SOURCE, CURRENT, CURRENT_SHA256)

    def test_default_release_readers(self):
        self.assertEqual(re.findall(r"^readonly version=(\S+)$", SOURCE, re.M), [BRIDGE])
        self.assertEqual(re.findall(r"^readonly sha256=([0-9a-f]{64})$", SOURCE, re.M), [BRIDGE_SHA256])
        self.assertEqual(re.findall(r"^version=(\S+)$", SOURCE, re.M), ["0.10.4-ssikssik-n16.5"])
        self.assertEqual(re.findall(r"^readonly latest_version=(\S+)$", SOURCE, re.M), [PREFIX_BRIDGE])
        latest_digest, = re.findall(r"^readonly latest_sha256=([0-9a-f]{64})$", SOURCE, re.M)
        self.assertNotEqual(latest_digest, BRIDGE_SHA256)
        self.assertEqual(re.findall(r"^readonly previous_version=(\S+)$", SOURCE, re.M), [PREVIOUS])
        self.assertEqual(re.findall(r"^readonly previous_sha256=([0-9a-f]{64})$", SOURCE, re.M),
                         ["41a05afa8ec992f2b4923762016a5ee1bb2ec0743489b4dd28b45cc499353823"])
        self.assertNotIn("install-helper.sh", SOURCE)
        self.assertNotIn("ssikssik-noo-v8.service", SOURCE)
        self.installed.write_text(PREVIOUS + "\n")
        for flag in ([], ["--noo-v8"]):
            result = self.run_steps("--parked", *flag, "--offline", self.bundles)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.splitlines()[-1], STABLE)

    def test_legacy_option_and_rollback_require_parked_and_offline(self):
        for args in (("--parked", "--rollback-noo-v8"), ("--rollback-noo-v8", "--offline", self.bundles),
                     ("--parked", "--noo-v8"), ("--noo-v8", "--offline", self.bundles),
                     ("--parked", "--noo-v8", "--offline", ""), ("--parked", "--noo-v8", self.bundles),
                     ("--parked", "--rollback-noo-v8", "--offline", self.bundles)):
            result = self.run_steps(*args)
            self.assertNotEqual(result.returncode, 0, args)
            self.assertNotIn("network attempted", result.stdout)

    def test_reject_corrupt_or_relabelled_archive(self):
        self.installed.write_text(STABLE + "\n")
        for version, flags in ((STABLE, []), (PREVIOUS, ["--rollback-noo-v8"])):
            package = self.bundles / f"jetlink-server-{version}-linux-aarch64.tar.gz"
            package.write_bytes(b"corrupt")
            for forged_checksum in (False, True):
                if forged_checksum:
                    digest = hashlib.sha256(package.read_bytes()).hexdigest()
                    Path(str(package) + ".sha256").write_text(f"{digest}  {package.name}\n")
                result = self.run_steps("--parked", *flags, "--offline", self.bundles)
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn("network attempted", result.stdout)

    def test_no_implicit_downgrade(self):
        self.installed.write_text("0.10.4-ssikssik-0.10\n")
        for args in ([], ["--offline", self.bundles], ["--rollback-noo-v8", "--offline", self.bundles]):
            result = self.run_steps("--parked", *args)
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn("network attempted", result.stdout)
        self.installed.write_text(STABLE + "\n")
        for flags, expected in (([], STABLE), (["--rollback-noo-v8"], PREVIOUS)):
            result = self.run_steps("--parked", *flags, "--offline", self.bundles)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.splitlines()[-1], expected)

    def test_patch_ordering(self):
        for version in ("0.9.2a", "0.9.3", "0.9.11", "0.10", "0.10.1", "0.9.0", "0.9.x", "0.9a",
                        "0.9.1A", "0.9.1aa", "0.9.01a", "0.9.1é", "0.9.1_"):
            self.installed.write_text(f"0.10.4-ssikssik-{version}\n")
            result = self.run_steps("--parked", "--offline", self.bundles)
            self.assertNotEqual(result.returncode, 0, version)
        for version in ("0.10.4-ssikssik-0.8.9", BRIDGE, BRIDGE + ".1", BRIDGE + ".1z", STABLE):
            self.installed.write_text(version + "\n")
            result = self.run_steps("--parked", "--offline", self.bundles)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.splitlines()[-1], STABLE)

    def test_future_letter_patch(self):
        letter = LETTER
        package = self.bundles / f"jetlink-server-{letter}-linux-aarch64.tar.gz"
        package.write_bytes(letter.encode())
        digest = hashlib.sha256(package.read_bytes()).hexdigest()
        Path(str(package) + ".sha256").write_text(f"{digest}  {package.name}\n")
        marker = "# Only an explicit offline rollback"
        self.source = self.source.replace(marker, f"readonly letter_version={letter}\nreadonly letter_sha256={digest}\n{marker}")
        self.check_online_target(self.source, letter, digest)
        for installed in (BRIDGE, BRIDGE + ".1", BRIDGE + ".1z", STABLE, letter):
            self.installed.write_text(installed + "\n")
            result = self.run_steps("--parked", "--offline", self.bundles)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.splitlines()[-1], letter)
        result = self.run_steps("--parked", "--rollback-noo-v8", "--offline", self.bundles)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines()[-1], PREVIOUS)
        for installed in (STABLE + "b", STABLE + "z", BRIDGE + ".3", BRIDGE + ".10"):
            self.installed.write_text(installed + "\n")
            result = self.run_steps("--parked", "--offline", self.bundles)
            self.assertNotEqual(result.returncode, 0, installed)
            self.assertIn("더 최신", result.stderr)

    def test_letter_patch_requires_both_fields_and_forward_progress(self):
        marker = "# Only an explicit offline rollback"
        original = self.source
        sha = "readonly letter_sha256=" + "f" * 64
        version = f"readonly letter_version={STABLE}a"
        for data in (version, sha, version + "\n" + sha[:-1], version + "a\n" + sha,
                     f"readonly letter_version={BRIDGE}.1z\n{sha}"):
            self.source = original.replace(marker, data + "\n" + marker)
            result = self.run_steps("--parked")
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn("network attempted", result.stdout)
