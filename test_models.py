import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import model_setup as models


class ModelTests(unittest.TestCase):
    def test_menu(self):
        self.assertEqual(len({row["sha"][:16] for row in models.CATALOG}), 39)
        for answers, numbers in [(["1"], []), (["2"], [9, 10, 11]),
                                 (["3"], list(range(1, 40))), (["4", "11, 2,11"], [11, 2])]:
            with patch("builtins.input", side_effect=answers), patch("builtins.print"):
                self.assertEqual(models.select("menu"), [models.CATALOG[i-1] for i in numbers])
        for invalid in ("", "0", "40", "1,", "-1"):
            with self.assertRaises(ValueError):
                models.select(invalid)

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


if __name__ == "__main__":
    unittest.main()
