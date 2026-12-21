"""Owner's JetLink USB-C controller. Consumes a short-lived local approval issued over JetLink USB."""

import fcntl
import json
import os
import re
import stat
import subprocess as sp
import sys
import time
from contextlib import ExitStack
from pathlib import Path as P

now = time.monotonic
base = P("/sys/bus/usb/devices")
dev = base / "2-2"
bt = base / "1-3"
ctl = bt / "power/control"
xc = P("/sys/bus/platform/devices/3610000.usb")
roots = [base / "usb1", base / "usb2"]
paths = roots + [xc, base / "1-2", base / "2-1"]
clocks = [P("/sys/class/rtc/rtc0"), P("/sys/class/rtc/rtc1")]
state = P("/run/ssikssik-sc7-state")
awake = P("/run/jetlink-awake.lock")
boot = P("/proc/sys/kernel/random/boot_id")


def read(p):
    try:
        return P(p).read_text().strip()
    except OSError:
        return ""


def put(p, s):
    P(p).write_text(str(s) + "\n")


def log(*args):
    print(round(now(), 3), *args, flush=True)


def check(c, s):
    if not c:
        raise RuntimeError(s)


def run(*cmd):
    return sp.check_output(cmd, timeout=6, text=True).strip()


def mainpid(unit):
    return int(run("systemctl", "show", "-p", "MainPID", "--value", unit))


def btok():
    return (
        read(bt / "idVendor") == "8087"
        and read(bt / "idProduct") == "0032"
        and (base / "1-3:1.0/driver").resolve().name == "btusb"
    )


def stats():
    return tuple(int(read("/sys/power/suspend_stats/" + k)) for k in ("success", "fail"))


def host():
    return (
        read("/sys/class/usb_role/usb2-0-role-switch/role") == "host"
        and read("/sys/bus/i2c/devices/1-0025/fusb301/ftype") == "SINK(16)"
    )


def valid():
    return (
        not P("/sys/module/tegra_xudc").exists()
        and "module_blacklist=tegra_xudc" in read("/proc/cmdline").split()
        and "systemd.mask=nv-l4t-usb-device-mode.service" in read("/proc/cmdline").split()
        and "nvidia,p3768-0000+p3767-0001-super" in read("/proc/device-tree/compatible").split("\0")
        and read("/etc/nv_tegra_release").startswith("# R39 (release), REVISION: 2.1,")
        and all(p.resolve().parent == xc.resolve() for p in roots)
        and (xc / "driver").resolve().name == "tegra-xusb"
    )


def empty():
    return not dev.exists() and not (base / "1-1").exists() and host()


def idle():
    return (
        empty()
        and all(read(p / "power/runtime_status") == "suspended" for p in paths + [bt])
        and all(read(p / "power/wakeup") == "enabled" for p in paths)
    )


def unsafe():
    text = run("journalctl", "-k", "-b", "--no-pager", "-o", "cat", "-q")
    return next(
        (
            l[:150]
            for l in text.splitlines()
            if re.search(
                "PWRDOWN_ERR|CBB.*(ERR|fault)|failed to suspend|cannot enable|unable to enumerate|device descriptor read.*error|watchdog.*(lockup|reset)|early wake event|tegra-xudc.*underflow|usb2-port2.*attempt power cycle|WARNING: CPU|BUG: |(?<![a-z])Oops:|xHCI host not responding",
                l,
                re.IGNORECASE,
            )
        ),
        None,
    )


def guards(server):
    check(valid() and empty() and btok(), "USB changed")
    check(
        "[deep]" in read("/sys/power/mem_sleep")
        and "mem" in read("/sys/power/state").split()
        and stats()[1] == 0,
        "power",
    )
    check(all(read(d / "device/power/wakeup") == "enabled" for d in clocks), "RTC wake")
    check(all(read(p / "power/wakeup") == "enabled" for p in paths), "USB wake")
    check(not run("bluetoothctl", "devices", "Connected"), "BT in use")
    check(server > 1 and mainpid("jetlink-server") == server, "server")
    check(
        not run(
            "systemctl",
            "list-units",
            "--no-legend",
            "--state=active,activating",
            "ssikssik-jetlink-update*",
            "jetlink-web-awake*",
        ),
        "update or hold",
    )
    check(not run("systemctl", "--failed", "--no-legend", "--no-pager"), "service failure")
    check(
        not any(
            re.search(r"\bsleep\b.*\bblock$", x)
            for x in run("systemd-inhibit", "--list", "--no-pager").splitlines()
        ),
        "inhibitor",
    )
    bad = unsafe()
    check(not bad, bad)
    guard = mainpid("jetlink-usbc-awake")
    check(guard > 1, "guard")
    st = awake.stat()
    key = f"{os.major(st.st_dev):02x}:{os.minor(st.st_dev):02x}:{st.st_ino}"
    holders = {
        int(x[4]) for l in read("/proc/locks").splitlines() if len(x := l.split()) >= 6 and x[5] == key
    }
    check(holders == {os.getpid(), guard}, "awake hold")


def save(s):
    tmp = state.with_suffix(".new")
    tmp.write_text(json.dumps(s))
    os.replace(tmp, state)


def cleanup():
    if not state.exists():
        return
    s = json.loads(state.read_text())
    try:
        if s["bt"] == "on" and btok() and read(ctl) == "auto":
            put(ctl, "on")
    except OSError as e:
        log("BT restore failed", repr(e))
    for d, t in zip(clocks, s["alarms"]):
        p = d / "wakealarm"
        try:
            if p.read_text().strip() == str(t):
                put(p, 0)
        except OSError as e:
            log("alarm restore failed", repr(e))
    check(
        all((d / "wakealarm").read_text().strip() != str(t) for d, t in zip(clocks, s["alarms"])),
        "alarm cleanup",
    )
    check(not btok() or read(ctl) == "on", "bt cleanup")
    state.unlink()


armed = P("/run/ssikssik-sc7-usb-armed")


def consume(server, n):
    # The authenticated USB receiver publishes atomically in root-owned /run.
    fd = os.open(armed, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    try:
        st = os.fstat(fd)
        check(
            stat.S_ISREG(st.st_mode)
            and stat.S_IMODE(st.st_mode) == 0o600
            and st.st_nlink == 1
            and st.st_uid == 0,
            "permission file",
        )
        check(os.path.samestat(st, armed.lstat()), "permission replaced")
        armed.unlink()
        check(os.fstat(fd).st_nlink == 0 and 0 < st.st_size <= 512, "permission file changed")
        data = os.read(fd, 513)
    finally:
        os.close(fd)
    check(len(data) == st.st_size, "permission incomplete")
    a = json.loads(data)
    check(isinstance(a, dict) and set(a) == {"boot", "pid", "dev", "at"}, "permission format")
    check(
        a["boot"] and a["boot"] == read(boot) and type(a["pid"]) is int and a["pid"] == server and server > 1,
        "permission boot/server",
    )
    check(n.isdecimal() and a["dev"] == n, "permission devnum")
    check(type(a["at"]) in (float, int) and 0 <= now() - a["at"] <= 2.5, "permission age")
    return a


def confirm(a, server):
    check(
        0 <= now() - a["at"] <= 16 and a["boot"] == read(boot) and a["pid"] == server and not armed.exists(),
        "park confirmation expired",
    )
    # Also catch a short re-enumeration entirely between two sysfs polls.
    text = run("journalctl", "-k", "-b", "--no-pager", "-o", "short-monotonic", "-q", "--grep=usb (2-2|1-1):")
    removed = False
    for line in text.splitlines():
        m = re.match(r"^\[\s*([0-9.]+)\].*?\busb (2-2|1-1): (.*)$", line)
        if not m or float(m[1]) + 0.005 < a["at"]:
            continue
        check(
            not removed and m[2] == "2-2" and m[3] == "USB disconnect, device number " + a["dev"],
            "unexpected USB event",
        )
        removed = True
    check(removed, "no matching USB disconnect")


def sleep(server, approval):
    with ExitStack() as stack:
        for f in ["/run/lock/ssikssik-n16-install.lock", "/run/ssikssik-noo-v8.lock"]:
            lock = stack.enter_context(
                os.fdopen(
                    os.open(
                        f, os.O_WRONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC | os.O_CREAT, 0o600
                    ),
                    "a",
                )
            )
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        guards(server)
        check(read(ctl) == "on" and not state.exists(), "bt state")
        check(not any((d / "wakealarm").read_text().strip() for d in clocks), "user alarm")
        s = {"bt": "on", "alarms": []}
        save(s)
        try:
            put(ctl, "auto")
            t = now()
            since = None
            while True:
                check(empty() and now() - t < 10, "link back/active")
                if idle():
                    if since is None:
                        since = now()
                    if now() - since >= 4.15:
                        break
                else:
                    since = None
                time.sleep(0.12)
            guards(server)
            check(idle() and not any((d / "wakealarm").read_text().strip() for d in clocks), "idle/RTC")
            delays = (43200, 43320)
            for d, delay in zip(clocks, delays):
                a = d / "wakealarm"
                target = int(read(d / "since_epoch")) + delay
                check(not a.read_text().strip(), "existing alarm")
                s["alarms"].append(target)
                save(s)
                check(not a.read_text().strip(), "RTC busy")
                put(a, target)
                check(a.read_text().strip() == str(target), "rtc readback")
            check(
                all(
                    (d / "wakealarm").read_text().strip() == str(v)
                    and delay - 5 <= v - int(read(d / "since_epoch")) <= delay
                    for d, v, delay in zip(clocks, s["alarms"], delays)
                ),
                "alarm verify",
            )
            pre = stats()
            bid = read(boot)
            check(
                not unsafe() and now() - t < 13 and idle() and mainpid("jetlink-server") == server,
                "final check",
            )
            confirm(approval, server)
            log("SC7 enter", pre, round(now() - since, 2), "RTC", delays)
            start = now()
            delta = time.clock_gettime(time.CLOCK_BOOTTIME) - start
            check(
                mainpid("jetlink-server") == server
                and 0 <= now() - approval["at"] <= 16
                and stats() == pre
                and btok()
                and read(ctl) == "auto"
                and all((d / "wakealarm").read_text().strip() == str(v) for d, v in zip(clocks, s["alarms"]))
                and idle(),
                "wake pending",
            )
            sp.run(["systemctl", "suspend"], timeout=15, check=True)
            while now() - start < 13 and stats() == pre:
                time.sleep(0.08)
            duration = time.clock_gettime(time.CLOCK_BOOTTIME) - now() - delta
            pmc = "/sys/bus/platform/devices/c360000.pmc/reset_"
            log(
                "resume",
                stats(),
                round(duration, 3),
                read(pmc + "reason"),
                read(pmc + "level"),
                mainpid("jetlink-server"),
            )
            check(
                stats() == (pre[0] + 1, 0)
                and read(boot) == bid
                and read(pmc + "reason") == "SC7"
                and read(pmc + "level") == "WARM",
                "resume",
            )
        finally:
            cleanup()
    log("RTC deadline reached", duration >= delays[0] - 5)
    log("restore", read(ctl), [(d / "wakealarm").read_text().strip() for d in clocks])
    end = now() + 25
    while now() < end:
        speed = read(dev / "speed")
        if speed == "5000" and read(dev / "idVendor") == "1209" and read(dev / "idProduct") == "0001":
            break
        if speed == "480" or (base / "1-1/speed").exists():
            log("USB 480 after resume")
        time.sleep(0.35)
    log(
        "USB after resume",
        read(dev / "speed") or "missing",
        "server PID retained",
        mainpid("jetlink-server") == server,
    )


def main():
    cleanup()
    with open(awake, "a") as fd:
        fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
        check(valid(), "host only required")
        log("armed", read(boot))
        server = 0
        last = None
        start = 0
        lastusb = -100
        failed = False
        while True:
            time.sleep(0.35 if last else 0.8)
            if failed:
                continue
            if not dev.exists():
                if last:
                    try:
                        a = consume(server, last)
                        check(now() - lastusb < 1.5 and now() - start >= 15 and empty(), "USB dwell or role")
                        log("park approved via USB", last, round(now() - a["at"], 3))
                        sleep(server, a)
                    except (OSError, ValueError, RuntimeError, sp.SubprocessError) as e:
                        log("skipped", repr(e))
                        if state.exists():
                            cleanup()
                        if stats()[1] or unsafe():
                            failed = True
                last = None
                server = 0
                continue
            ident = (read(dev / "idVendor"), read(dev / "idProduct"), read(dev / "speed"))
            if ident == ("1209", "0001", "5000") and host():
                n = read(dev / "devnum")
                if not n.isdecimal():
                    if dev.exists():
                        last = None
                        server = 0
                    continue
                if last != n or now() - lastusb >= 1.5:
                    log("JetLink 5000", n)
                    start = now()
                    last = n
                    server = 0
                if now() - start > 3 and not server:
                    server = mainpid("jetlink-server")
                lastusb = now()
            elif dev.exists():
                last = None
                server = 0


if __name__ == "__main__":
    if sys.argv[1:] == ["cleanup"]:
        cleanup()
    else:
        main()
