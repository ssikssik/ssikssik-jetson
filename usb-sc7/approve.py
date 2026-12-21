"""Invoked only for the USB V3 provisioning request start ssikssik-sc7-v1."""

import hmac
import json
import os
import signal
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path as P

DEV = P("/sys/bus/usb/devices/2-2")
ARM = P("/run/ssikssik-sc7-usb-armed")
BOOT = P("/proc/sys/kernel/random/boot_id")


def check(ok):
    if not ok:
        raise ValueError("park request refused")


def identity():
    check(
        [(DEV / k).read_text().strip() for k in ("idVendor", "idProduct", "speed")]
        == ["1209", "0001", "5000"]
    )
    pid = int(
        subprocess.check_output(
            ["systemctl", "show", "-p", "MainPID", "--value", "jetlink-server"], timeout=0.35
        )
    )
    check(pid > 1 and (P("/proc") / str(pid) / "exe").resolve().name == "jetlink-server")
    check(
        subprocess.run(
            ["systemctl", "is-active", "--quiet", "ssikssik-sc7"], check=False, timeout=0.35
        ).returncode
        == 0
    )
    return {"boot": BOOT.read_text().strip(), "pid": pid, "dev": (DEV / "devnum").read_text().strip()}


def pair_key():
    fd = os.open(
        "/usr/local/lib/ssikssik-sc7/pair", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
    )
    try:
        st = os.fstat(fd)
        check(
            stat.S_ISREG(st.st_mode)
            and st.st_uid == 0
            and stat.S_IMODE(st.st_mode) in (0o400, 0o600)
            and st.st_nlink == 1
        )
        key = os.read(fd, 33)
        check(len(key) == 32)
        return key
    finally:
        os.close(fd)


def main():
    signal.alarm(3)
    before = identity()
    nonce = os.urandom(32).hex()
    key = pair_key()
    expected = hmac.digest(key, b"ssikssik-sc7-usb-v1/" + nonce.encode(), "sha256").hex()
    start = time.monotonic()
    print("challenge " + nonce, flush=True)
    line = sys.stdin.buffer.readline(73)
    check(hmac.compare_digest(line, b"proof " + expected.encode() + b"\n"))
    check(identity() == before and time.monotonic() < start + 1.35)
    before["at"] = time.monotonic()
    with tempfile.NamedTemporaryFile(mode="w", dir=ARM.parent, prefix=".ssikssik-sc7-", delete=False) as out:
        json.dump(before, out)
    os.replace(out.name, ARM)
    try:
        print("armed " + nonce, flush=True)
    except BaseException:
        ARM.unlink(missing_ok=True)
        raise


if __name__ == "__main__":
    main()
