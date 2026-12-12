"""Model selection and verified downloads on PC or Jetson. Build only on Jetson."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import tempfile
import time


CATALOG = json.loads(Path(__file__).with_name("models.json").read_text(encoding="utf-8"))
SERVER = "/opt/jetlink/current/bin/jetlink-server"
SERVICE = "jetlink-server.service"
LOCK = "/run/lock/ssikssik-n16-install.lock"
BLOCK = 48 * 1024
BEHAVIOR_SOURCE = "ef60867c007aae2da342f84fb5689e2801a1ff9affacecb32acd9f0a89614332"


def select(choice):
    if choice == "menu":
        print("1. 서버만   2. N16 3개   3. 전체 39개   4. 직접 선택")
        choice = input("설치 방식 [1-4] ").strip()
        if choice == "4":
            for number, row in enumerate(CATALOG, 1):
                print(f"{number:2}. {row['name']}  ({row['size'] / 1e9:.2f} GB)")
            choice = input("모델 번호를 쉼표로 구분하세요 ").strip()
        else:
            choice = {"1": "server", "2": "n16", "3": "all"}.get(choice, "")
    if choice == "server":
        return []
    if choice == "n16":
        return [row for row in CATALOG if row["name"].startswith("N16 ")]
    if choice == "all":
        return CATALOG
    numbers = choice.split(",")
    if not all(n.strip().isdigit() and 1 <= int(n) <= len(CATALOG) for n in numbers):
        raise ValueError("모델 번호는 1~39 사이에서 선택하세요.")
    return [CATALOG[i-1] for i in dict.fromkeys(map(int, numbers))]


def digest(path):
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(4 << 20), b""):
            result.update(chunk)
    return result.hexdigest()


def model_path(directory, row):
    return directory / (row["sha"][:16] + ".onnx")


def verify(path, row):
    if path.is_symlink() or path.stat().st_size != row["size"] or digest(path) != row["sha"]:
        raise ValueError(f"{row['name']} 파일 검증 실패 · {path}")


def sources(row, oid):
    if "export" in row:
        yield ("https://huggingface.co/commaai/openpilot_driving_models/resolve/main/"
               + row["export"] + "/big_driving_supercombo.onnx")
    if "url" in row:
        yield row["url"]
    yield "https://huggingface.co/buckets/commaai/openpilot-lfs/resolve/sha256/" + oid
    body = json.dumps({"operation": "download", "transfers": ["basic"],
                       "objects": [{"oid": oid, "size": row["size"]}]}).encode()
    media = "application/vnd.git-lfs+json"
    for repo in ("gitlab.com/commaai/openpilot-lfs", "huggingface.co/commaai/openpilot-lfs",
                 "huggingface.co/commaai/openpilot_driving_models"):
        batch = subprocess.run(["curl", "-fsL", "--max-time", "30", "-H", "Accept: " + media,
                                "-H", "Content-Type: " + media, "--data-binary", "@-",
                                f"https://{repo}.git/info/lfs/objects/batch"],
                               input=body, stdout=subprocess.PIPE)
        if batch.returncode:
            continue
        try:
            for item in json.loads(batch.stdout)["objects"]:
                if item.get("oid") == oid and "actions" in item:
                    yield item["actions"]["download"]["href"]
        except (ValueError, KeyError, TypeError):
            continue


def bind_behavior(path):
    # Match ssikssik-pilot's fixed behavior_cond=1.0 export, with both hashes pinned.
    initializer = (b'*\xd8\x01\x08\x01\x08\x01\x10\x01"\x04\x00\x00\x80?B\rbehavior_condb\xba\x01'
                   + b'ssikssik-pilot: behavior_cond fixed at the upstream default 1.0 for Jetlink.'.ljust(186))
    with path.open("r+b") as stream:
        stream.seek(767063594)
        if stream.read(18) != b'Z\xd8\x01\n\rbehavior_cond':
            raise ValueError("Behavior Conditioning 원본 형식 오류")
        stream.seek(767063594)
        stream.write(initializer)


def download(path, row):
    print("다운로드 중", row["name"], flush=True)
    behavior = row["name"] == "Behavior Conditioning"
    oid = BEHAVIOR_SOURCE if behavior else row["sha"]
    for url in sources(row, oid):
        if not url.startswith("https://"):
            continue
        result = subprocess.run(["curl", "--proto", "=https", "--proto-redir", "=https",
                                 "-fsSL", "--retry", "2", "--connect-timeout", "20",
                                 "--speed-limit", "1024", "--speed-time", "90",
                                 "--max-filesize", str(row["size"]), "-o", str(path), url])
        if result.returncode or path.stat().st_size != row["size"]:
            continue
        if digest(path) == oid:
            if behavior:
                bind_behavior(path)
            return
    raise RuntimeError(f"{row['name']} 다운로드 실패. 원본 서버와 네트워크를 확인하세요.")


def receive_usb(path, row, token):
    import select as io_select
    import termios
    import tty

    remaining = row["size"]
    settings = termios.tcgetattr(0)
    try:
        tty.setraw(0)
        with path.open("wb") as output:
            while remaining:
                size = min(BLOCK, remaining)
                print(token, "READ", row["sha"][:16], flush=True)
                encoded = bytearray()
                length = 4 * ((size + 2) // 3)
                while len(encoded) < length:
                    if not io_select.select([0], [], [], 45)[0]:
                        raise TimeoutError("USB 모델 전송 시간 초과")
                    data = os.read(0, length - len(encoded))
                    if not data:
                        raise OSError("USB 연결이 끊겼습니다.")
                    encoded.extend(data)
                output.write(base64.b64decode(encoded, validate=True))
                remaining -= size
    finally:
        termios.tcsetattr(0, termios.TCSAFLUSH, settings)


def ensure_model(directory, row, token=None):
    path = model_path(directory, row)
    if path.exists():
        verify(path, row)
        print("기존 모델 확인", row["name"], flush=True)
        return path
    with tempfile.TemporaryDirectory(dir=directory) as folder:
        pending = Path(folder) / "download.onnx"
        if token:
            receive_usb(pending, row, token)
        else:
            download(pending, row)
        verify(pending, row)
        pending.replace(path)
    return path


def check_space(directory, rows, build):
    directory.mkdir(parents=True, exist_ok=True)
    missing = sum(r["size"] for r in rows if not model_path(directory, r).exists())
    needed = missing + (8_000_000_000 + missing if build else 0)
    free = shutil.disk_usage(directory).free
    if free < needed:
        raise OSError(f"{directory} 여유 공간 {free/1e9:.1f} GB, 예상 필요량 {needed/1e9:.1f} GB")


def cache_root():
    text = Path("/etc/jetlink/server.env").read_text()
    values = re.findall(r'^JETLINK_CACHE_DIR=(.+)$', text, re.M)
    if len(values) != 1:
        raise ValueError("JETLINK_CACHE_DIR 설정을 확인하세요.")
    cache = Path(values[0].strip().strip('"\''))
    if not cache.is_absolute() or not cache.is_dir():
        raise ValueError("Jetlink 캐시 경로를 확인하세요.")
    return cache


def build_engine(cache, row, model):
    # The server imports by SHA, reuses compatible plans, and loads the result.
    # A named link gives local registry entries the same name as the selector.
    with tempfile.TemporaryDirectory(dir=model.parent) as folder:
        source = Path(folder) / (row["name"] + ".onnx")
        os.link(model, source)
        subprocess.run([SERVER, "build", str(source), "--backend", "trt", "--cache", str(cache),
                        "--frame-skip", "4"], check=True, timeout=3600, stdin=subprocess.DEVNULL)
    for sidecar in (cache / "engines").glob(row["sha"][:16] + ".trt*.json"):
        plan = sidecar.with_suffix(".plan")
        if not plan.is_file() or plan.stat().st_size == 0:
            continue
        meta = json.loads(sidecar.read_text())
        spec = meta["spec"]
        if (meta["backend"] == "trt" and spec["sha256"] == row["sha"]
                and spec["nbytes"] == row["size"] and spec["frame_skip"] == 4):
            return
    raise RuntimeError(f"{row['name']} TensorRT 엔진 검증 실패")


def interrupted(signum, frame):
    raise InterruptedError("설치가 중단됐습니다.")


def install(rows, token):
    import fcntl

    cache = cache_root()
    models = cache / "models"
    with open(LOCK, "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        check_space(models, rows, True)
        for sig in (signal.SIGHUP, signal.SIGTERM):
            signal.signal(sig, interrupted)
        subprocess.run(["systemctl", "is-active", "--quiet", SERVICE], check=True)
        saved = {}
        try:
            subprocess.run(["systemctl", "stop", SERVICE], check=True)
            for name in ("pick.json", "last-loaded.json"):
                path = cache / name
                saved[path] = path.read_bytes() if path.exists() else None
            for index, row in enumerate(rows, 1):
                print(f"[{index}/{len(rows)}] {row['name']}", flush=True)
                check_space(models, [row], True)
                model = ensure_model(models, row, token)
                print("TensorRT 빌드 및 로드 확인", row["name"], flush=True)
                build_engine(cache, row, model)
        finally:
            try:
                for path, data in saved.items():
                    if data is None:
                        path.unlink(missing_ok=True)
                    else:
                        with tempfile.NamedTemporaryFile(dir=cache, delete=False) as tmp:
                            tmp.write(data)
                        os.replace(tmp.name, path)
            finally:
                subprocess.run(["systemctl", "start", SERVICE], check=True)
        time.sleep(3)
        subprocess.run(["systemctl", "is-active", SERVICE], check=True)
    print(f"모델 {len(rows)}개 TensorRT 준비 완료", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--parked", action="store_true", required=True)
    parser.add_argument("--models", default="menu")
    parser.add_argument("--usb-token")
    parser.add_argument("--install-server", action="store_true")
    args = parser.parse_args()
    selected = select(args.models)
    if args.install_server:
        subprocess.run(["bash", str(Path(__file__).with_name("install-n16.sh")), "--parked"], check=True)
    if selected:
        install(selected, args.usb_token)
