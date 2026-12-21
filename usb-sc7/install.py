"""Explicit, parked-only install of USB SC7 for an already paired, host-only Jetson."""

import argparse
import fcntl
import hashlib
import json
import os
import runpy
import stat
import subprocess
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
LIB = Path("/usr/local/lib/ssikssik-sc7")
UNIT = "ssikssik-sc7.service"
SYSTEM = Path("/etc/systemd/system")
HELPER = Path("/opt/jetlink/current/bin/ssikssik_update.py")
RUN = Path("/run")
LOCK = RUN / "lock/ssikssik-n16-install.lock"
MODES = {"approve.py": 0o600, "jet.py": 0o644, UNIT: 0o644}
# Only adopt the exact deployed USB prototype. Do not overwrite Wi-Fi or custom versions.
PROTOTYPE = {
    "approve.py": "82d21527d90735b976bd1412c84ecf92d78579070f010ff57272a4732ead2ad8",
    "jet.py": "44a03986a370683a0157467ea49b42b4a609e05d19b475c7d8193c58965d0497",
    UNIT: "18b2f82e8f6be75a7e3aee42c114331074ac1e84f7b29a7c3b70e2f2a7b432f6",
}


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def control(*args):
    subprocess.run(["/usr/bin/systemctl", *args], timeout=30, check=True)


def secure_dir(path):
    st = path.lstat()
    require(
        stat.S_ISDIR(st.st_mode) and st.st_uid == os.geteuid() and not st.st_mode & 0o022,
        f"디렉터리 권한 확인 필요 {path}",
    )


def verify_file(path, modes):
    st = path.lstat()
    require(
        stat.S_ISREG(st.st_mode)
        and st.st_uid == os.geteuid()
        and st.st_nlink == 1
        and stat.S_IMODE(st.st_mode) in modes,
        f"파일 권한 확인 필요 {path}",
    )
    return st


def read(path, mode):
    try:
        verify_file(path, (mode,))
    except FileNotFoundError:
        return None
    return path.read_text()


def replace(path, mode, before, after):
    require(read(path, mode) == before, f"동시 변경 감지 {path}")
    if after is None:
        path.unlink()
        return
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=".usb-sc7-")
    try:
        with os.fdopen(fd, "w") as f:
            f.write(after)
            f.flush()
            os.fchmod(f.fileno(), mode)
            os.fsync(f.fileno())
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def preflight():
    require(verify_file(LIB / "pair", (0o600, 0o400)).st_size == 32, "기존 페어링 확인 필요")
    helper = HELPER.read_bytes()
    require(
        b"ssikssik-sc7-v1" in helper and b"/usr/local/lib/ssikssik-sc7/approve.py" in helper,
        "USB 절전 승인 지원 서버로 먼저 갱신하세요",
    )
    j = runpy.run_path(str(HERE / "jet.py"))
    require(j["valid"]() and j["host"]() and j["btok"](), "호스트 전용 설정과 USB 구성 확인 필요")
    require(
        [j["read"](j["dev"] / k) for k in ("idVendor", "idProduct", "speed")] == ["1209", "0001", "5000"],
        "JetLink 5Gbps 연결 필요",
    )
    require(
        "[deep]" in j["read"]("/sys/power/mem_sleep") and j["stats"]()[1] == 0 and not j["unsafe"](),
        "절전 실패 또는 커널 기록 확인 필요",
    )
    for unit in ("jetlink-server", "jetlink-usbc-awake"):
        control("is-active", "--quiet", unit)
        require(j["mainpid"](unit) > 1, f"서비스 확인 필요 {unit}")


def hashes(files):
    return {k: hashlib.sha256(v.encode()).hexdigest() for k, v in files.items() if v is not None}


def apply(action):
    for folder in (LIB, SYSTEM):
        secure_dir(folder)
    # Caller holds the installation lock also held throughout SC7 and RTC cleanup.
    require(
        not any((RUN / ("ssikssik-sc7-" + name)).exists() for name in ("state", "usb-trial", "usb-armed")),
        "기존 절전 동작 확인 필요",
    )
    paths = {name: (SYSTEM if name == UNIT else LIB) / name for name in MODES}
    files = {k: read(p, MODES[k]) for k, p in paths.items()}
    backup = LIB / ".usb-sc7-install.json"
    previous = read(backup, 0o600)
    original = files
    if previous is not None:
        saved = json.loads(previous)
        require(hashes(files) == saved["installed"], "설치 이후 파일 변경 감지")
        original = saved["original"]
    require(set(original) == set(MODES) and hashes(original) in ({}, PROTOTYPE), "알 수 없는 기존 절전 파일")
    if action == "install":
        preflight()
        wanted = {k: (HERE / k).read_text() for k in MODES}
        for k, code in wanted.items():
            if k.endswith(".py"):
                compile(code, k, "exec")
        new_backup = json.dumps({"original": original, "installed": hashes(wanted)})
    else:
        require(previous is not None, "이 설치기로 만든 백업 없음")
        wanted, new_backup = original, None

    if files[UNIT]:
        control("is-enabled", "--quiet", UNIT)
        if files == wanted:
            control("is-active", "--quiet", UNIT)
            return
    else:
        name = subprocess.check_output(
            ["/usr/bin/systemctl", "show", UNIT, "-p", "LoadState", "--value"], timeout=10, text=True
        ).strip()
        require(name == "not-found", "동일한 이름의 서비스가 존재합니다")

    changed = []
    try:
        if files[UNIT]:
            control("stop", UNIT)
            if not wanted[UNIT]:
                control("disable", UNIT)
        for key, path in paths.items():
            if files[key] != wanted[key]:
                replace(path, MODES[key], files[key], wanted[key])
                changed.append(key)
        control("daemon-reload")
        if wanted[UNIT]:
            control("enable", "--now", UNIT)
            time.sleep(2)
            control("is-active", "--quiet", UNIT)
            control("is-enabled", "--quiet", UNIT)
        replace(backup, 0o600, previous, new_backup)
    except BaseException:
        if UNIT in changed and not files[UNIT]:
            subprocess.run(["/usr/bin/systemctl", "disable", "--now", UNIT], timeout=30, check=False)
        for key in reversed(changed):
            replace(paths[key], MODES[key], wanted[key], files[key])
        control("daemon-reload")
        if files[UNIT]:
            control("enable", UNIT)
            control("restart", UNIT)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["install", "rollback"])
    parser.add_argument(
        "--parked", action="store_true", required=True, help="P단 정차, 시동 꺼짐, 주행 보조 미실행 확인"
    )
    args = parser.parse_args()
    require(os.geteuid() == 0, "관리자 권한 필요")
    os.environ["PATH"] = "/usr/sbin:/usr/bin:/sbin:/bin"
    fd = os.open(LOCK, os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        apply(args.action)
    finally:
        os.close(fd)
    print("USB SC7 작업 완료", args.action)


if __name__ == "__main__":
    main()
