"""PC staging and serial transfer without a network, serial device or sudo."""
import base64
import hashlib
import json
from pathlib import Path
import re
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch


ROOT = Path(__file__).resolve().parent
INSTALLER = (ROOT / "install-n16.sh").read_text(encoding="utf-8")
SSH = (ROOT / "install-ssh.sh").read_text(encoding="utf-8")
RAW = "https://raw.githubusercontent.com/ssikssik/ssikssik-jetson"
API = "https://api.github.com/repos/ssikssik/ssikssik-jetson/releases"
COMMIT, = re.findall(r"^base=.*/([0-9a-f]{40})$", SSH, re.MULTILINE)


class UsbInstall(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.cache = self.root / "offline"
        self.installer = self.root / "published.sh"
        self.local = self.root / "install-n16.sh"
        self.local.write_bytes(b"old ZIP\r\n")
        self.urls = []
        self.overrides = {}
        usb = runpy.run_path(str(ROOT / "install-usb.py"))
        self.package = usb["package"]
        self.transfer = usb["transfer"]
        self.receiver = usb["RECEIVER"]
        self.main = usb["main"]
        self.package.__globals__.update(CACHE=self.cache, ROOT=self.root)
        self.archives = {}
        self.assets = {}
        text = INSTALLER
        for target, channel, suffix in (("7.2.1", "next_prefix", ""), ("7.2.2", "trt11", "-trt11")):
            version, = re.findall(rf"^readonly {channel}_version=(\S+)$", text, re.M)
            self.latest = "v" + version
            archive = f"jetlink-server-{version}-linux-aarch64{suffix}.tar.gz"
            self.archives[target] = archive
            data = target.encode() * 10001  # Exercise multiple blocks and a short final block.
            digest = hashlib.sha256(data).hexdigest()
            text = re.sub(rf"^readonly {channel}_sha256=\S+$", f"readonly {channel}_sha256={digest}", text, flags=re.M)
            self.assets[archive] = data
            self.assets[archive + ".sha256"] = f"{digest}  {archive}\n".encode()
        self.installer.write_bytes(text.encode())

    def release(self, tag):
        assets = [{"name": name, "state": "uploaded", "digest": "sha256:" + hashlib.sha256(blob).hexdigest()}
                  for name, blob in self.assets.items() if name.startswith(f"jetlink-server-{tag[1:]}-linux-")]
        return {"tag_name": tag, "prerelease": False, "draft": False, "assets": assets}

    def download(self, command, check):
        self.assertTrue(check)
        url = command[-1]
        self.urls.append(url)
        if url == f"{RAW}/main/install-ssh.sh":
            digest = hashlib.sha256(self.installer.read_bytes()).hexdigest()
            data = re.sub(r"(?m)^echo [a-f0-9]{64} (?=\$folder/install-n16\.sh )", f"echo {digest} ", SSH).encode()
        elif url == f"{RAW}/{COMMIT}/install-n16.sh":
            data = self.installer.read_bytes()
        elif url == f"{API}/latest" or url.startswith(f"{API}/tags/"):
            tag = self.latest if url.endswith("/latest") else url.rsplit("/", 1)[1]
            data = json.dumps(self.release(tag)).encode()
        else:
            name = url.rsplit("/", 1)[1]
            version = name[len("jetlink-server-"):].split("-linux-")[0]
            self.assertEqual(url, f"https://github.com/ssikssik/ssikssik-jetson/releases/download/v{version}/{name}")
            data = self.assets[name]
        Path(command[command.index("-o") + 1]).write_bytes(self.overrides.get(url, data))

    def prepare(self):
        with patch("subprocess.run", side_effect=self.download), patch("builtins.print"):
            return self.package(True)

    def test_prepare_and_reuse_both_pinned_builds(self):
        files = self.prepare()
        self.assertEqual(files, {**self.assets, "install-n16.sh": self.installer.read_text(encoding="utf-8").encode()})
        self.assertEqual(self.local.read_bytes(), b"old ZIP\r\n")
        self.assertEqual({p.name for p in self.cache.iterdir()},
                         set(self.assets) | {"install-n16.sh", "install-n16.sh.sha256", "selection.txt"})
        self.urls.clear()
        self.assertEqual(self.prepare(), files)
        self.assertCountEqual(self.urls, [f"{API}/latest", f"{RAW}/main/install-ssh.sh"])
        self.local.unlink()
        with patch("subprocess.run", side_effect=AssertionError("network attempted")):
            self.assertEqual(self.package(False), files)

    def test_trt11_can_advance_independently(self):
        self.prepare()
        self.urls.clear()
        version = "0.12.0-ssikssik-0.10.1b"
        text = self.installer.read_text(encoding="utf-8")
        text = re.sub(r"^readonly trt11_version=\S+$", f"readonly trt11_version={version}", text, flags=re.M)
        self.installer.write_text(text, encoding="utf-8")
        old = self.archives["7.2.2"]
        new = f"jetlink-server-{version}-linux-aarch64-trt11.tar.gz"
        self.assets[new] = self.assets.pop(old)
        self.assets[new + ".sha256"] = self.assets.pop(old + ".sha256").replace(old.encode(), new.encode())
        self.latest = "v" + version
        self.assertEqual(set(self.prepare()), set(self.assets) | {"install-n16.sh"})
        self.assertTrue(any(url.startswith(f"{API}/tags/") for url in self.urls))
        self.assertEqual([url.rsplit("/", 1)[1] for url in self.urls if "/download/" in url], [new + ".sha256", new])
        self.assertIn(new, self.package(False))

    def test_repair_only_the_corrupted_file(self):
        ready = self.prepare()
        for name in ready:
            with self.subTest(name=name):
                self.urls.clear()
                (self.cache / name).write_bytes(b"damaged")
                with self.assertRaises(ValueError):
                    self.package(False)
                self.assertEqual(self.prepare(), ready)
                self.assertEqual([url.rsplit("/", 1)[1] for url in self.urls
                                  if url not in (f"{API}/latest", f"{RAW}/main/install-ssh.sh")], [name])

    def test_previews_bad_release_metadata_and_mismatches_are_rejected(self):
        valid = self.release(self.latest)
        assets = valid["assets"]
        invalid = [{"prerelease": True}, {"draft": True}, {"tag_name": "v0.11.2-ssikssik-0.9.9"},
                   {"assets": assets[:-1]}, {"assets": assets + [assets[0]]}]
        for change in ({"state": "new"}, {"digest": None}, {"digest": "sha256:" + "1" * 64}):
            invalid.append({"assets": [{**assets[0], **change}, *assets[1:]]})
        for fields in invalid:
            with self.subTest(fields=fields):
                self.overrides[f"{API}/latest"] = json.dumps({**valid, **fields}).encode()
                with self.assertRaises(ValueError):
                    self.prepare()
        self.assertFalse(any("/releases/download/" in url for url in self.urls))
        self.assertFalse((self.cache / "selection.txt").exists())

    def test_do_not_trust_unpinned_installer_or_redirected_repository(self):
        url = f"{RAW}/main/install-ssh.sh"
        for bad in (SSH + SSH, SSH.replace(RAW, "https://example.invalid"), SSH.replace(COMMIT, "main")):
            with self.subTest(bad=bad):
                self.overrides[url] = bad.encode()
                with self.assertRaises(ValueError):
                    self.prepare()
        self.assertEqual(set(self.urls), {url})
        self.overrides = {f"{RAW}/{COMMIT}/install-n16.sh": b"tampered"}
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            self.prepare()
        self.assertFalse((self.cache / "install-n16.sh").exists())

    def test_lookup_and_model_failure_leave_previous_preparation_usable(self):
        previous = self.prepare()
        with patch("builtins.print"), patch("subprocess.run", side_effect=subprocess.CalledProcessError(22, "curl")), \
                self.assertRaisesRegex(RuntimeError, "--prepare"):
            self.package(True)
        self.overrides[f"{API}/latest"] = b"invalid JSON"
        with self.assertRaisesRegex(ValueError, "GitHub"):
            self.prepare()
        self.overrides.clear()
        self.installer.write_bytes(self.installer.read_bytes() + b"\n# newer installer\n")
        with patch("sys.argv", ["install-usb.py", "--prepare", "--models", "1"]), patch("builtins.print"), \
                patch("subprocess.run", side_effect=self.download), patch("model_setup.ensure_model", side_effect=OSError), \
                self.assertRaises(OSError):
            self.main()
        self.assertEqual((self.cache / "selection.txt").read_text(), "server")
        self.assertEqual(self.package(False), previous)

    def test_no_fallback_to_bridge_or_other_build(self):
        self.cache.mkdir()
        bridge = "jetlink-server-0.10.4-ssikssik-0.9.4-linux-aarch64.tar.gz"
        (self.cache / bridge).write_bytes(b"old")
        with self.assertRaisesRegex(ValueError, "--prepare"):
            self.package(False)
        self.prepare()
        for name, data in self.assets.items():
            with self.subTest(name=name):
                path = self.cache / name
                path.unlink()
                with self.assertRaisesRegex(ValueError, "--prepare"):
                    self.package(False)
                path.write_bytes(data + b"x")
                with self.assertRaises(ValueError):
                    self.package(False)
                path.write_bytes(data)

    def test_invalid_pins_fail_before_bundle_download(self):
        with patch("subprocess.run", side_effect=self.download), patch("builtins.print"):
            for key in ("next_prefix", "trt11"):
                version, = re.findall(rf"^readonly {key}_version=.*$", INSTALLER, re.M)
                digest, = re.findall(rf"^readonly {key}_sha256=.*$", INSTALLER, re.M)
                for bad in ("", version + "\n" + version, version + "/extra"):
                    with self.subTest(key=key, bad=bad):
                        self.installer.write_text(INSTALLER.replace(version, bad), encoding="utf-8")
                        with self.assertRaises(ValueError):
                            self.package(True)
                for bad in ("", digest + "\n" + digest, f"readonly {key}_sha256=" + "0" * 64):
                    with self.subTest(key=key, bad=bad):
                        self.installer.write_text(INSTALLER.replace(digest, bad), encoding="utf-8")
                        with self.assertRaises(ValueError):
                            self.package(True)

        self.assertFalse(any("/releases/download/" in url for url in self.urls))

    def test_bad_download_preserves_previous_files(self):
        ready = self.prepare()
        previous = self.assets.copy()
        first = self.archives["7.2.1"]
        updated = b"new build"
        digest = hashlib.sha256(updated).hexdigest()
        text = self.installer.read_text(encoding="utf-8").replace(hashlib.sha256(previous[first]).hexdigest(), digest)
        self.installer.write_text(text, encoding="utf-8")
        self.assets[first] = updated
        self.assets[first + ".sha256"] = f"{digest}  {first}\n".encode()
        self.overrides[f"https://github.com/ssikssik/ssikssik-jetson/releases/download/{self.latest}/{first}"] = b"bad"
        with patch("sys.argv", ["install-usb.py", "--prepare", "--models", "server"]), patch("builtins.print"), \
                patch("subprocess.run", side_effect=self.download), self.assertRaisesRegex(ValueError, "SHA-256"):
            self.main()
        for name, data in previous.items():
            self.assertEqual((self.cache / name).read_bytes(), data)
        self.assertEqual(self.package(False), ready)

    def test_incomplete_first_install_is_blocked(self):
        self.cache.mkdir()
        (self.cache / "selection.txt").write_text("incomplete")
        with patch("sys.argv", ["install-usb.py", "--parked"]), self.assertRaisesRegex(ValueError, "--prepare"):
            self.main()

    @unittest.skipIf(sys.platform == "win32", "젯슨 수신기에는 POSIX 터미널 모듈이 필요합니다.")
    def test_receiver_requests_only_supported_jetpack(self):
        release = b"# R39 (release), REVISION: 2.1, GCID: 0\n"
        for l4t, fallback, expected in ((b"39.2.1-test", b"", "7.2.1"), (b"39.2.2-test", release, "7.2.2"),
                                         (b"", release, "7.2.1"), (b"39.2.20-test", b"", None)):
            with self.subTest(l4t=l4t), patch("subprocess.run", return_value=Mock(stdout=l4t)) as run, \
                    patch.object(Path, "read_bytes", return_value=fallback), patch("tty.setraw"), \
                    patch("termios.tcgetattr"), patch("termios.tcsetattr"), patch("builtins.print") as output:
                env = dict(token="test", choice="", manifests={target: [] for target in self.archives})
                if expected:
                    exec(self.receiver, env)
                    self.assertEqual(output.call_args_list[0].args, ("test", expected))
                else:
                    with self.assertRaisesRegex(ValueError, "JetPack"):
                        exec(self.receiver, env)
                    output.assert_not_called()
                    self.assertEqual(run.call_count, 1)
                self.assertEqual(run.call_args_list[0].args[0], ["dpkg-query", "-W", "-f=${Version}", "nvidia-l4t-core"])

    def test_only_requested_build_crosses_usb(self):
        files = self.prepare()
        block = self.transfer.__globals__["BLOCK"]
        for target, archive in self.archives.items():
            with self.subTest(target=target):
                packets = [base64.b64encode(files[name][i:i + block])
                           for name in ("install-n16.sh", archive + ".sha256", archive)
                           for i in range(0, len(files[name]), block)]
                port = Mock()
                port.write.side_effect = len
                replies = [target] + ["NEXT"] * len(packets) + ["INSTALL", "OK"]
                port.read_until.side_effect = [f"test {reply}\n".encode() for reply in replies]
                with patch("secrets.token_hex", return_value="test"), patch("builtins.print"):
                    self.transfer(port, files)
                self.assertEqual([call.args[0] for call in port.write.call_args_list[1:]], packets)
