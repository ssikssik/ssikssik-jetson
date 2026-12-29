"""Stage an N16 release on the host, then send it over the Jetson USB console."""
import argparse
import base64
from contextlib import ExitStack, nullcontext
import hashlib
import json
from pathlib import Path
import re
import secrets
import subprocess
import sys
import tempfile
import time
import zlib

import model_setup as models

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / "offline"
BLOCK = models.BLOCK
REPO = "ssikssik/ssikssik-jetson"
RAW = f"https://raw.githubusercontent.com/{REPO}"
API = f"https://api.github.com/repos/{REPO}/releases"
INSTALLER = "install-n16.sh"

# Executed by the Jetson's Python. Base64 keeps shell control bytes off the wire.
# Each block must be acknowledged before the host may send the next one.
RECEIVER = r"""
import base64, hashlib, os, select, subprocess, sys, tempfile, termios, tty
from pathlib import Path

def jetpack():
    # Match install-n16.sh, including its R39.2.1 fallback.
    try:
        l4t = subprocess.run(["dpkg-query", "-W", "-f=${Version}", "nvidia-l4t-core"],
                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).stdout
    except FileNotFoundError:
        l4t = b""
    if l4t.startswith(b"39.2.2-"):
        return "7.2.2"
    if l4t.startswith(b"39.2.1-"):
        return "7.2.1"
    try:
        if any(line.startswith(b"# R39 (release), REVISION: 2.1,")
               for line in Path("/etc/nv_tegra_release").read_bytes().splitlines()):
            return "7.2.1"
    except OSError:
        pass
    raise ValueError("JetPack 7.2.1 또는 7.2.2가 필요합니다.")

def receive(size):
    data = bytearray()
    while len(data) < size:
        if not select.select([0], [], [], 30)[0]:
            raise TimeoutError("USB transfer timed out")
        part = os.read(0, size - len(data))
        if not part:
            raise EOFError()
        data.extend(part)
    return base64.b64decode(data, validate=True)

target = jetpack()
if target not in manifests:
    raise ValueError("이 JetPack에 맞는 서버가 없습니다. 최신 설치기로 다시 준비하세요.")
with tempfile.TemporaryDirectory(prefix="ssikssik-") as folder:
    settings = termios.tcgetattr(0)
    try:
        tty.setraw(0)
        print(token, target, flush=True)
        for name, size, digest in manifests[target]:
            path = Path(folder, name)
            check = hashlib.sha256()
            with path.open("xb") as output:
                while size:
                    count = min(size, block)
                    print(token, "NEXT", flush=True)
                    data = receive(4 * ((count + 2) // 3))
                    if len(data) != count:
                        raise ValueError("USB size mismatch")
                    output.write(data)
                    check.update(data)
                    size -= count
            if check.hexdigest() != digest:
                raise ValueError("USB checksum mismatch")
    finally:
        termios.tcsetattr(0, termios.TCSAFLUSH, settings)
    print(token, "INSTALL", flush=True)
    subprocess.run(["sudo", "-n", "bash", folder + "/install-n16.sh",
                    "--parked", "--offline", folder], check=True)
    if choice:
        subprocess.run(["sudo", "-n", "python3", "-I", "-X", "utf8", "-u", folder + "/model_setup.py",
                        "--parked", "--models", choice, "--usb-token", token], check=True)
    subprocess.run(["/opt/jetlink/current/bin/jetlink-server", "--version"], check=True)
    subprocess.run(["systemctl", "is-active", "jetlink-server"], check=True)
"""


def releases(text):
    # latest_* is frozen for old receivers. Follow the fresh-install precedence.
    def present(channel):
        return re.search(rf"^readonly {channel}_(?:version|sha256)=", text, re.M)

    def pin(channel):
        versions = re.findall(rf"^readonly {channel}_version=(.*)$", text, re.M)
        hashes = re.findall(rf"^readonly {channel}_sha256=(.*)$", text, re.M)
        if (len(versions) != 1 or len(hashes) != 1 or
                not re.fullmatch(r"[0-9a-f]{64}", hashes[0]) or hashes[0] == "0" * 64):
            raise ValueError(f"{channel} 서버 버전과 SHA-256을 확인하세요.")
        match = re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+-ssikssik-0\."
                             r"([1-9][0-9]{0,5})(?:\.([1-9][0-9]{0,5})([a-z]?))?", versions[0])
        if not match:
            raise ValueError(f"{channel} 서버 버전 형식 오류")
        rank = (int(match[1]), int(match[2] or 0), match[3] or "")
        return versions[0], hashes[0], rank

    if present("next_prefix"):
        version, digest, _ = pin("next_prefix")
    elif present("letter"):
        version, digest, rank = pin("letter")
        if not rank[2] or rank <= pin("latest")[2]:
            raise ValueError("문자 패치가 현재 숫자 버전보다 최신이어야 합니다.")
    else:
        version, digest, _ = pin("latest")
    targets = [(version, digest, "")]
    if present("trt11"):
        version, digest, _ = pin("trt11")
        targets.append((version, digest, "-trt11"))
    return targets


def download(url, path, limit=1024 * 1024):
    try:
        subprocess.run(["curl", "-q", "--proto", "=https", "--proto-redir", "=https",
                        "--connect-timeout", "15", "--max-time", "600" if limit > 1024 * 1024 else "60",
                        "--max-filesize", str(limit), "--retry", "3", "-fLSs", "-o", str(path), url], check=True)
    except subprocess.CalledProcessError as error:
        raise RuntimeError(f"GitHub에서 {path.name} 다운로드 실패. 연결을 확인하고 --prepare를 다시 실행하세요.") from error
    if not 0 < path.stat().st_size <= limit:
        raise ValueError(f"다운로드 크기 오류 · {path.name}")
    return path.read_bytes()


def published_release(directory, ref):
    try:
        data = json.loads(download(f"{API}/{ref}", directory / "release.json"))
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        raise ValueError("GitHub 릴리스 응답을 읽을 수 없습니다. 잠시 후 --prepare를 다시 실행하세요.") from error
    if (not isinstance(data, dict) or data.get("prerelease") is not False or data.get("draft") is not False
            or not isinstance(data.get("tag_name"), str) or not isinstance(data.get("assets"), list)):
        raise ValueError("GitHub 정식 릴리스 정보를 확인할 수 없습니다.")
    return data


def verified_download(directory, name, url, digest, limit):
    cached = CACHE / name
    if cached.is_file() and not cached.is_symlink() and cached.stat().st_size <= limit:
        data = cached.read_bytes()
        if hashlib.sha256(data).hexdigest() == digest:
            print(f"기존 파일 확인 · {name}", flush=True)
            return data
    print(f"다운로드 중 · {name}", flush=True)
    data = download(url, directory / name, limit)
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"SHA-256 오류 · {name}")
    return data


def latest_installer(directory):
    # A release tag can predate promotion to the default install channel.
    # Read the SSH installer's pinned commit and digest as data. Never run it on the PC.
    text = download(f"{RAW}/main/install-ssh.sh", directory / "install-ssh.sh").decode().replace("\r\n", "\n")
    commits = re.findall(rf"^base={re.escape(RAW)}/([0-9a-f]{{40}})$", text, re.MULTILINE)
    hashes = re.findall(r"^echo ([0-9a-f]{64}) \$folder/install-n16\.sh \| sha256sum -c -$", text, re.MULTILINE)
    if len(commits) != 1 or len(hashes) != 1 or "0" * 64 in hashes:
        raise ValueError("공식 설치기의 배포 커밋과 SHA-256을 확인할 수 없습니다.")
    installer = verified_download(directory, INSTALLER, f"{RAW}/{commits[0]}/{INSTALLER}", hashes[0], 1024 * 1024)
    (directory / (INSTALLER + ".sha256")).write_bytes(f"{hashes[0]}  {INSTALLER}\n".encode())
    return installer


def release_assets(directory, targets):
    latest = published_release(directory, "latest")
    versions = {version for version, _, _ in targets}
    if len(targets) != 2 or latest["tag_name"] not in {"v" + version for version in versions}:
        raise ValueError("최신 정식 릴리스와 젯슨 설치기의 버전이 다릅니다. 잠시 후 --prepare를 다시 실행하세요.")
    print(f"최신 정식 릴리스 · {latest['tag_name']}", flush=True)
    checked = {}
    for version, digest, suffix in targets:
        tag = "v" + version
        release = latest if tag == latest["tag_name"] else published_release(directory, "tags/" + tag)
        if release["tag_name"] != tag:
            raise ValueError(f"릴리스 태그 불일치 · {tag}")
        archive = f"jetlink-server-{version}-linux-aarch64{suffix}.tar.gz"
        for name in (archive, archive + ".sha256"):
            matches = [a for a in release["assets"] if isinstance(a, dict) and a.get("name") == name]
            if len(matches) != 1 or matches[0].get("state") != "uploaded":
                raise ValueError(f"정식 릴리스 파일을 확인할 수 없습니다 · {name}")
            value = matches[0].get("digest")
            if not isinstance(value, str) or not re.fullmatch(r"sha256:[0-9a-f]{64}", value):
                raise ValueError(f"릴리스 SHA-256 형식 오류 · {name}")
            checked[name] = value[7:]
        if checked[archive] != digest:
            raise ValueError(f"공식 설치기와 릴리스의 SHA-256 불일치 · {archive}")
    return checked


def offline_file(name):
    path = CACHE / name
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"{name} 파일을 확인할 수 없습니다. 인터넷 연결 후 --prepare를 다시 실행하세요.")
    return path.read_bytes()


def save_prepared(directory, files, rows):
    # Models use content-addressed paths. Do not replace a ready set on download failure.
    if rows:
        models.check_space(CACHE / "models", rows, False)
        for row in rows:
            models.ensure_model(CACHE / "models", row)
    saved = CACHE / "selection.txt"
    choice = directory / "selection.txt"
    choice.write_text(selection(rows), encoding="ascii")
    pending = directory / "incomplete"
    pending.write_text("incomplete", encoding="ascii")
    pending.replace(saved)
    for name in (*files, INSTALLER + ".sha256"):
        path = directory / name
        if path.exists():
            path.replace(CACHE / name)
    choice.replace(saved)


def package(prepare, rows=()):
    if prepare:
        CACHE.mkdir(exist_ok=True)
    staging = tempfile.TemporaryDirectory(dir=CACHE) if prepare else nullcontext(CACHE)
    with staging as folder:
        directory = Path(folder)
        if prepare:
            installer = latest_installer(directory)
        else:
            installer = offline_file(INSTALLER)
            expected = [hashlib.sha256(installer).hexdigest().encode(), INSTALLER.encode()]
            if offline_file(INSTALLER + ".sha256").split() != expected:
                raise ValueError("저장한 설치기 SHA-256 오류. --prepare를 다시 실행하세요.")
        targets = releases(installer.decode())
        assets = release_assets(directory, targets) if prepare else {}
        files = {INSTALLER: installer}
        for version, digest, suffix in targets:
            archive = f"jetlink-server-{version}-linux-aarch64{suffix}.tar.gz"
            checksum = archive + ".sha256"
            for name in (checksum, archive):
                if prepare:
                    url = f"https://github.com/{REPO}/releases/download/v{version}/{name}"
                    limit = 256 * 1024 * 1024 if name == archive else 4096
                    files[name] = verified_download(directory, name, url, assets[name], limit)
                else:
                    files[name] = offline_file(name)
            if files[checksum].split() != [digest.encode(), archive.encode()]:
                raise ValueError(f"릴리스 체크섬 오류 · {checksum}")
            if hashlib.sha256(files[archive]).hexdigest() != digest:
                raise ValueError(f"서버 번들 SHA-256 오류 · {archive}")
        if prepare:
            save_prepared(directory, files, rows)
        return files


def login(port):
    from serial.tools.miniterm import Miniterm

    print("Enter를 눌러 젯슨에 로그인하고 sudo -v 를 실행하세요.")
    print("명령 프롬프트가 돌아오면 Ctrl+] 를 눌러 설치를 시작하세요.", flush=True)
    terminal = Miniterm(port, eol="cr")
    terminal.set_rx_encoding("UTF-8")
    terminal.set_tx_encoding("UTF-8")
    terminal.start()
    try:
        terminal.join(True)
    finally:
        terminal.stop()
        terminal.join()
        terminal.console.cleanup()


def selection(rows):
    return ",".join(str(models.CATALOG.index(row) + 1) for row in rows) or "server"


def transfer_manifests(files):
    common, bundles = [], {}
    for name, data in files.items():
        entry = (name, len(data), hashlib.sha256(data).hexdigest())
        if name.startswith("jetlink-server-"):
            target = "7.2.2" if "-trt11.tar.gz" in name else "7.2.1"
            bundles.setdefault(target, []).append(entry)
        else:
            common.append(entry)
    return {target: common + pair for target, pair in bundles.items()}


def transfer(port, files, rows=()):
    choice = selection(rows) if rows else ""
    if rows:
        files = dict(files)
        for name in ("models.json", "model_setup.py"):
            files[name] = (ROOT / name).read_bytes()
    token = secrets.token_hex(8)
    manifests = transfer_manifests(files)
    source = f"choice={choice!r}\ntoken={token!r}\nmanifests={manifests!r}\nblock={BLOCK}\n" + RECEIVER
    encoded = base64.b64encode(zlib.compress(source.encode())).decode()
    command = (f"""sudo -n -v && python3 -I -c "import base64,zlib;exec(zlib.decompress(base64.b64decode('{encoded}')))" """
               f"""&& printf '\\n%s OK\\n' {token} || printf '\\n%s FAIL\\n' {token}\r""")
    if len(command) >= 4000:
        raise ValueError("USB 초기화 명령이 너무 깁니다.")
    if port.write(command.encode()) != len(command):
        raise IOError("USB 초기화 명령 전송 실패")

    allowed = {row["sha"][:16]: row for row in rows}
    streams = {}

    def expect(*events, timeout=30):
        replies = {token + " " + event: event for event in events}
        deadline = time.monotonic() + timeout
        pending = bytearray()
        while time.monotonic() < deadline:
            pending.extend(port.read_until(b"\n", 8192))
            if not pending.endswith(b"\n"):
                continue
            line = pending.decode(errors="replace").strip()
            pending.clear()
            if line in replies:
                return replies[line]
            if "OK" in events and line:
                deadline = time.monotonic() + timeout
                if line.startswith(token + " READ "):
                    key = line.split()[-1]
                    if key not in allowed:
                        raise ValueError("선택하지 않은 모델 요청")
                    row = allowed[key]
                    if key not in streams:
                        path = models.model_path(CACHE / "models", row)
                        streams[key] = stack.enter_context(path.open("rb"))
                    stream = streams[key]
                    if stream.tell() % (BLOCK * 1024) == 0:
                        print(f"{row['name']} 전송 {stream.tell()*100//row['size']}%", flush=True)
                    packet = base64.b64encode(stream.read(BLOCK))
                    if not packet or port.write(packet) != len(packet):
                        raise IOError("USB 모델 전송 실패")
                    continue
            if line == token + " FAIL":
                raise RuntimeError("젯슨 명령 실패. 로그인과 sudo 인증, 위 오류를 확인하세요.")
            if line and ("OK" in events or line.startswith(("sudo:", "bash:", "python3:", "ValueError:", "TimeoutError:"))):
                print(line)
        raise TimeoutError(f"젯슨 응답 대기 시간 초과 ({', '.join(events)})")

    target = expect(*manifests)
    print(f"JetPack {target} 감지", flush=True)
    for name, _, _ in manifests[target]:
        data = files[name]
        print(f"전송 중 · {name}", flush=True)
        for offset in range(0, len(data), BLOCK):
            if offset and offset % (BLOCK * 64) == 0:
                print(f"  {offset * 100 // len(data)}%", flush=True)
            expect("NEXT")
            packet = base64.b64encode(data[offset:offset + BLOCK])
            if port.write(packet) != len(packet):
                raise IOError("USB 전송이 중단됐습니다.")
    expect("INSTALL")
    print("USB 전송 검증 완료. 서버를 설치합니다.", flush=True)
    with ExitStack() as stack:
        expect("OK", timeout=3900 if rows else 300)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--prepare", action="store_true", help="GitHub 최신 정식 서버 확인 후 설치 파일과 선택한 모델 준비")
    mode.add_argument("--parked", action="store_true", help="정차 상태에서 USB로 설치")
    parser.add_argument("--port", help="COM5 또는 /dev/cu.usbmodem…")
    parser.add_argument("--models", help="server, n16, all 또는 쉼표로 구분한 모델 번호")
    args = parser.parse_args()
    saved = CACHE / "selection.txt"
    if args.prepare:
        rows = models.select(args.models or "menu")
        print("GitHub에서 최신 정식 서버를 확인합니다.", flush=True)
    else:
        choice = saved.read_text(encoding="ascii").strip() if saved.exists() else ""
        if not choice or choice == "incomplete":
            raise ValueError("준비가 중단됐습니다. --prepare를 다시 실행하세요.")
        rows = models.select(args.models or choice)
    print(f"선택한 모델 {len(rows)}개 · {sum(r['size'] for r in rows)/1e9:.2f} GB")
    files = package(args.prepare, rows)
    if args.prepare:
        print(f"SHA-256 확인 완료 · {CACHE}")
        return
    targets = releases(files[INSTALLER].decode())
    versions = dict.fromkeys(version for version, _, _ in targets)
    print("서버 확인 완료 · " + ", ".join(versions))
    for row in rows:
        models.verify(models.model_path(CACHE / "models", row), row)
    import serial
    from serial.tools import list_ports

    device = args.port
    if not device:
        ports = [p.device for p in list_ports.comports() if (p.vid, p.pid) == (0x0955, 0x7020)]
        if len(ports) != 1:
            raise RuntimeError(f"젯슨 USB 콘솔을 확인하고 --port 로 지정하세요. 감지된 포트 {ports}")
        device = ports[0]
    print(f"USB 콘솔 · {device}")
    with serial.Serial(device, 115200, timeout=0.5, write_timeout=20) as port:
        login(port)
        transfer(port, files, rows)
        port.write(b"exit\r")
    print("N16 서버 설치 및 서비스 확인 완료")


if __name__ == "__main__":
    try:
        main()
    except (ImportError, OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as error:
        sys.exit(str(error))
