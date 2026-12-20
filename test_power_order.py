"""Exercise the parked ordering fix against a private, unprivileged unit tree."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


class PowerOrder(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.target = self.root / "jetlink-server.service.d/30-ssikssik-nvpmodel.conf"
        self.target.parent.mkdir()
        source = Path(__file__).with_name("install-n16.sh").read_text()
        self.assertIn('fi\ninstall_power_order\n\nswitched=1', source)
        self.script = source[:source.index('[[ $EUID')] + r'''
unit_dir=$PWD
work=$(mktemp -d)
stage=
switched=0
created_env=0
created_rule=0
created_unit=0
systemctl() {
  echo "$*" >> "$unit_dir/log"
  case "$*" in
    'show jetlink-server.service -p LoadState --value') echo loaded ;;
    'is-enabled --quiet nvpmodel.service') [[ $scenario != disabled ]] ;;
    'show jetlink-server.service -p After --value')
      if [[ $scenario != missing ]]; then echo 'basic.target nvpmodel.service'; fi ;;
    daemon-reload) ;;
    *) exit 10 ;;
  esac
}
''' + source[source.index('created_dropin=0'):source.index('for file in "$archive"')]

    def invoke(self, scenario="normal"):
        return subprocess.run(["bash", "-c", self.script, "test", "--parked", "--power-order-only"],
                              cwd=self.root, env=dict(os.environ, scenario=scenario), capture_output=True)

    def test_existing_install_and_repeat(self):
        for _ in range(2):
            result = self.invoke()
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(self.target.read_text(), "[Unit]\nAfter=nvpmodel.service\n")
        self.assertNotIn("restart", (self.root / "log").read_text())

    def test_conflict_and_symlink_are_preserved(self):
        self.target.write_text("custom\n")
        self.assertNotEqual(self.invoke().returncode, 0)
        self.assertEqual(self.target.read_text(), "custom\n")
        self.target.unlink()
        self.target.symlink_to("missing")
        self.assertNotEqual(self.invoke().returncode, 0)
        self.assertTrue(self.target.is_symlink())

    def test_verification_failure_rolls_back_only_new_file(self):
        self.assertNotEqual(self.invoke("missing").returncode, 0)
        self.assertFalse(self.target.exists())
        self.assertEqual((self.root / "log").read_text().count("daemon-reload"), 2)
        self.target.write_text("[Unit]\nAfter=nvpmodel.service\n")
        self.assertNotEqual(self.invoke("missing").returncode, 0)
        self.assertTrue(self.target.is_file())

    def test_disabled_power_unit_untouched(self):
        self.assertNotEqual(self.invoke("disabled").returncode, 0)
        self.assertFalse(self.target.exists())
