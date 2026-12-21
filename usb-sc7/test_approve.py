"""Jetson side of the USB park approval. All identities, keys and paths are simulated."""

import hmac
import io
import json
import os
import runpy
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch


class Approval(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.arm = Path(folder.name) / "armed"
        self.key = bytes(range(32))
        self.nonce = bytes(range(1, 33))
        self.identity = {"boot": "test", "pid": 1324, "dev": "4"}
        self.main = runpy.run_path(str(Path(__file__).with_name("approve.py")))["main"]

    def exchange(self, key=None, reply_time=0.1, disconnect=False, **changed):
        nonce = self.nonce.hex().encode()
        response = hmac.digest(key or self.key, b"ssikssik-sc7-usb-v1/" + nonce, "sha256").hex()
        output = Mock(side_effect=[None, BrokenPipeError()] if disconnect else None)
        with patch.dict(
            self.main.__globals__,
            {
                "ARM": self.arm,
                "identity": Mock(side_effect=[self.identity.copy(), dict(self.identity, **changed)]),
                "signal": Mock(),
                "os": NS(urandom=lambda n: self.nonce, replace=os.replace),
                "pair_key": lambda: self.key,
                "time": NS(monotonic=Mock(side_effect=[10.0, 10.0 + reply_time, 10.0 + reply_time])),
                "sys": NS(stdin=NS(buffer=io.BytesIO(b"proof " + response.encode() + b"\n"))),
                "print": output,
            },
        ):
            self.main()
        return [call.args[0] for call in output.call_args_list]

    def test_one_use_ticket(self):
        nonce = self.nonce.hex()
        self.assertEqual(self.exchange(), ["challenge " + nonce, "armed " + nonce])
        self.assertEqual(json.loads(self.arm.read_text()), dict(self.identity, at=10.1))
        self.assertEqual(self.arm.stat().st_mode & 0o777, 0o600)

    def test_invalid_exchange_does_not_arm(self):
        for change in (
            {"pid": 44},
            {"dev": "5"},
            {"boot": "next"},
            {"key": bytes(32)},
            {"reply_time": 1.35},
            {"disconnect": True},
        ):
            with self.subTest(change=change), self.assertRaises((ValueError, BrokenPipeError)):
                self.exchange(**change)
            self.assertFalse(self.arm.exists())

    def test_pair_permissions(self):
        pair_key = self.main.__globals__["pair_key"]
        st = {"st_uid": 0, "st_mode": 0o100600, "st_nlink": 1}
        for change in ({"st_uid": 1000}, {"st_mode": 0o100644}, {"st_mode": 0o010600}, {"st_nlink": 2}, {}):
            fake = Mock(O_RDONLY=0, O_NOFOLLOW=1, O_NONBLOCK=2, O_CLOEXEC=4)
            fake.fstat.return_value = NS(**dict(st, **change))
            fake.read.return_value = self.key
            with patch.dict(pair_key.__globals__, os=fake):
                if change:
                    with self.assertRaises(ValueError):
                        pair_key()
                    fake.read.assert_not_called()
                else:
                    self.assertEqual(pair_key(), self.key)
                    for size in (31, 33):
                        fake.read.return_value = bytes(size)
                        with self.assertRaises(ValueError):
                            pair_key()
