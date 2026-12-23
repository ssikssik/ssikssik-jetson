# Jetson Orin NX·Orin Nano 8GB에 JetPack과 Jetlink 설치하기

**기존 ssikssik 서버만 업데이트할 때는** [기존 사용자 업데이트 가이드](upgrade.md)를 따르세요. JetPack 재설치와 SSD 초기화는 필요 없습니다.

재설치 기준은 **Yahboom Orin SUPER 캐리어보드, Orin NX 8GB, KIOXIA 256GB NVMe, JetPack 7.2.1 / Jetson Linux R39.2.1**입니다. 이 문서는 당시 구성의 재설치 절차입니다.

## 1. 보드별 JetPack 준비

### Orin Nano 8GB

- **NVIDIA Orin Nano Developer Kit**는 JetPack 7.2.1용 **R39.2.1 Jetson ISO**로 설치합니다. NVIDIA 절차에 따라 부팅 가능한 USB를 만들고, Jetson에서 부팅해 펌웨어 갱신과 OS 설치를 완료합니다. 이미 R39.2.1이 정상 부팅하면 바로 첫 부팅 확인으로 넘어가도 됩니다. [NVIDIA Orin Nano 설치 안내](https://docs.nvidia.com/jetson/orin-nano-devkit/user-guide/quick_start.html)
- **별도 캐리어보드**를 쓰는 Nano는 제조사가 안내한 BSP와 QSPI 플래시 절차를 따릅니다. 정품 P3768 캐리어보드용 프로필은 해당 보드 조합에 적용합니다. [NVIDIA Jetson 모듈 및 플래시 프로필](https://docs.nvidia.com/jetson/archives/r39.2/DeveloperGuide/IN/QuickStart.html)
- Orin NX와 Nano 8GB에서 동일한 ARM64 서버 설치 명령을 사용합니다. 설치기는 NX용 전력 모드를 강제하지 않습니다. Nano 실기에서 엔진 빌드, 프레임 속도, USB 절전 복귀는 아직 검증하지 않았습니다.

### Orin NX·Yahboom SUPER에서 QSPI와 NVMe 준비

1. Jetson 모듈과 캐리어보드 모델을 실물에서 확인합니다. 다른 NVMe나 외장 저장장치는 분리하고, 초기화할 NVMe의 모델과 용량을 확인합니다. 플래시 중 해당 NVMe의 기존 데이터는 지워집니다.
2. 이전 Carrot 이미지에서 처음 전환하거나 QSPI 버전이 불명확하면, Yahboom의 Orin NX SUPER용 JetPack 7.2.1 부트로더 갱신 절차를 먼저 따릅니다. [Yahboom 설치 안내](https://www.yahboom.net/study/Orin-NX-SUPER/21381)
3. Linux 플래시 호스트에서 R39.2.1 BSP `Jetson_Linux_R39.2.1_aarch64.tbz2`와 같은 버전의 샘플 루트 파일시스템을 준비합니다. 루트 파일시스템을 BSP의 `Linux_for_Tegra/rootfs`에 풀고, NVIDIA 가이드의 준비 및 외장 NVMe용 initrd 플래시 절차를 따릅니다. **보드 프로필과 QSPI 설정은 제조사의 해당 보드 지침**을 사용합니다. 이 장치에서 확인한 프로필은 P3768 SUPER였습니다. [NVIDIA R39.2.1 플래시 가이드](https://docs.nvidia.com/jetson/archives/r39.2.1/DeveloperGuide/SD/FlashingSupport.html)
4. DC 전원을 뺀 뒤 보드 설명서에 표시된 `FC REC`와 `GND`를 연결합니다. 복구 USB 포트를 호스트에 연결하고 DC 전원을 넣습니다. Linux에서 `lsusb -d 0955:`로 NVIDIA 복구 장치가 보이는지 확인합니다. QSPI와 NVMe 플래시가 끝나면 DC를 끄고 복구 점퍼를 뺀 뒤 정상 부팅합니다.

기존 맥 작업에서는 Linux 게스트와 USB 전달을 사용했습니다. USB 장치가 보이는데 첫 전송에서 멈춘 사례가 있어 복구 단계에서 USB 2.0 전달 경로도 사용했습니다. 보드 조회와 플래시를 반복해야 한다면 제조사 절차에 맞는 Linux 호스트를 사용하는 편이 재현하기 쉽습니다. [NVIDIA R39.2.1 플래시 가이드](https://docs.nvidia.com/jetson/archives/r39.2.1/DeveloperGuide/SD/FlashingSupport.html)

## 2. 첫 부팅 확인

첫 부팅에서 로컬 계정을 만들고 아래 명령을 실행합니다. `arm64`, `R39` 및 `REVISION: 2.1`, 대상 NVMe 모델을 확인합니다. 깊은 절전을 쓸 장치라면 `mem_sleep`에 `deep`이 있어야 합니다.

```sh
dpkg --print-architecture
head -n 1 /etc/nv_tegra_release
lsblk -d -o NAME,MODEL,SIZE
cat /sys/power/mem_sleep
lspci -nnk | grep -A3 -i 'network controller'
```

AX210을 쓰는 경우 출력에 `iwlwifi`가 잡히는지 확인합니다. 네트워크 설정 뒤 `ip -br addr`와 `nmcli device status`로 연결을 확인합니다.

## 3. Jetlink와 TensorRT 설치

### C-to-C 오프라인 설치와 SSH 설치

[Windows·macOS 설치 명령](README.md#2-설치-방법-선택)에서 연결 방식을 선택하세요. USB 방식은 젯슨에 Python 3와 USB 시리얼 로그인 콘솔이 필요합니다. PC에서 미리 준비한 서버 파일과 선택한 모델을 전송합니다. JetPack과 TensorRT 런타임은 사전에 준비하세요. 인증이 만료됐거나 전송 도중 연결이 끊겼다면 젯슨 콘솔이 다시 준비된 후 설치 명령부터 재실행하세요.

### Windows

Windows PowerShell 5.1 또는 PowerShell 7에서 [설치 스크립트](install-n16.ps1)를 내려받아 실행합니다. PC에서 젯슨으로 SSH 접속이 가능하고 젯슨에서 GitHub에 접속할 수 있어야 합니다. USB-C로 연결했다면 USB 네트워크에 할당된 젯슨 IP를 사용하세요.

1. Windows PowerShell에서 `Get-Command ssh.exe`로 OpenSSH 클라이언트를 확인하세요. 명령을 찾지 못하면 Windows 선택적 기능에서 OpenSSH 클라이언트를 설치하세요.
2. 차량을 정차하고 [README의 한 줄 명령](README.md#windows-ssh)을 실행하세요. 파일을 직접 내려받았다면 저장한 폴더에서 아래 예시의 계정과 IP를 바꿔 실행하세요. SSH 포트를 변경한 경우에만 `-Port 22`의 숫자를 바꿉니다.

```powershell
.\install-n16.ps1 -Jetson 'user@192.168.1.100' -Port 22 -Parked
```

3. 첫 연결 시 젯슨의 SSH 호스트 지문을 확인하세요. 로그인과 sudo 인증 요청이 나오면 터미널에 입력합니다.
4. 젯슨에서 설치 스크립트의 SHA-256을 검증한 다음 메뉴에서 설치 범위를 선택하세요. 서버 설치 후 선택한 모델을 자동으로 내려받고 TensorRT 엔진을 빌드합니다. 마지막에 `0.11.2-ssikssik-0.9.4e`(JetPack 7.2.2는 `0.11.2-ssikssik-0.9.4f`)와 `active`가 표시되면 [모델 준비](#4-모델-준비와-연결-확인)로 이동하세요.

### N16 서버 한 줄 설치

Orin NX와 Orin Nano 8GB 모두 JetPack 7.2.1과 TensorRT 런타임을 준비한 뒤 정차 상태에서 Jetson 터미널에서 실행합니다.

```sh
installer=$(mktemp) && curl -fsSL https://raw.githubusercontent.com/ssikssik/ssikssik-jetson/main/install-n16.sh -o "$installer" && sudo bash "$installer" --parked
```

스크립트는 공개 릴리스에서 ARM64 번들과 체크섬을 받아 일치 여부를 검증합니다. 기존 설치를 갱신하면 환경 설정과 이전 버전을 보존하고, 새 서버 시작 확인에 실패하면 이전 버전으로 복원합니다. 새 설치에서는 젯링크 서비스를 등록합니다. TensorRT 런타임과 모델 파일은 아래 절차로 준비합니다. 설치 중 서비스가 재시작됩니다.

### 런타임 준비와 수동 설치

1. 기반 설치에는 [ZoomPilot Jetlink](https://github.com/zoompilot/zoompilot) 계열의 Linux aarch64 서버를 사용했습니다. 기존 장치와 같은 N16 구성을 재현하려면 **ssikssik Jetlink 서버 번들** `jetlink-server-0.11.2-ssikssik-0.9.4e-linux-aarch64.tar.gz`(JetPack 7.2.1용)와 체크섬, 모델 레지스트리 및 사용할 모델 파일을 준비합니다. 서버 번들과 체크섬은 [공개 릴리스 v0.11.2-ssikssik-0.9.4e](https://github.com/ssikssik/ssikssik-jetson/releases/tag/v0.11.2-ssikssik-0.9.4e)에서 내려받을 수 있습니다.
2. 당시 최소 구성은 JetPack과 맞는 ARM64 TensorRT 10.16.2.10 / CUDA 13.2 계열 패키지 `libnvinfer10`, `libnvinfer-plugin10`, `libnvonnxparsers10` 세 가지였습니다. 일치하는 패키지 파일을 준비한 뒤 `sudo apt-get -s --no-remove --no-install-recommends install ./libnvinfer10_*.deb ./libnvinfer-plugin10_*.deb ./libnvonnxparsers10_*.deb`로 설치 계획을 확인합니다. 검토 후 같은 명령에서 `-s`를 빼고 설치합니다.
3. 번들이 있는 디렉터리에서 `sha256sum -c jetlink-server-0.11.2-ssikssik-0.9.4e-linux-aarch64.tar.gz.sha256`을 실행합니다. 새 버전 디렉터리에 풀고 `bin/jetlink-server --version`과 `bin/jetlink-server backends --backend trt`로 서버 버전과 `trt: usable` 여부를 확인합니다.
4. 서버 릴리스는 `/opt/jetlink/<버전>` 아래에 두고 `/opt/jetlink/current`로 활성 버전을 가리킵니다. 새 설치에서는 **기반 릴리스에 포함된** `share/jetlink/systemd/jetlink-server.service`, `share/jetlink/udev/99-jetlink-usb-wakeup.rules`, Jetson용 GPU 서비스 설정을 설치한 뒤 해당 릴리스의 서비스 환경 파일을 사용합니다. 기존 설치를 갱신할 때는 서비스 환경 파일과 이전 릴리스 디렉터리를 백업한 뒤 전환합니다.
5. 기존 환경은 `/etc/jetlink/server.env`에서 `JETLINK_CACHE_DIR=/mnt/data/jetlink`, `JETLINK_SLEEP_AFTER=300`을 사용합니다. 이 300초는 **USB 장치가 사라진 뒤**부터이며 시동 신호와 연동되지 않습니다. 서비스가 시작되기 전에 캐시 저장소가 마운트돼 있어야 합니다. 새로 설치한 udev 규칙과 서비스 파일을 반영한 뒤 아래 명령을 실행합니다.

```sh
sudo udevadm control --reload-rules
sudo systemctl daemon-reload
sudo systemctl enable --now jetlink-server
systemctl is-active jetlink-server
systemctl is-enabled jetlink-server
journalctl -u jetlink-server -n 40 --no-pager
```

## 4. 모델 준비와 연결 확인

USB 또는 SSH 설치 메뉴에서 모델을 선택했다면 수동 빌드는 건너뛰세요.

레지스트리 파일은 `/mnt/data/jetlink/registry/index.json`, 모델과 엔진은 각각 캐시 아래 `models/`와 `engines/`를 사용했습니다. 사용할 모델 파일을 확인한 다음 Jetson에서 TensorRT 엔진을 준비합니다. 아래 `MODEL_REF`는 레지스트리에 등록된 모델 참조로 바꿉니다.

```sh
SERVER=/opt/jetlink/current/bin/jetlink-server
CACHE=/mnt/data/jetlink
MODEL_REF='registry-model-reference'
"$SERVER" models resolve "$MODEL_REF" --cache "$CACHE" --json
"$SERVER" models prepare "$MODEL_REF" --backend trt --cache "$CACHE"
"$SERVER" models inventory --cache "$CACHE"
```

1. 정차한 상태에서 DC 전원을 유지하고 콤마와 Jetson을 C-to-C로 연결합니다. 콤마에서 Jetlink USB를 켜고 N16 KR v8을 선택합니다.
2. Jetson에서 `cat /sys/class/usb_role/*/role`의 `host`, `lsusb -d 1209:0001`의 장치 인식, 서비스 로그의 USB 장치 연결 및 추론 프레임을 확인합니다.
3. 경로 지도가 들어오는 상태에서 콤마의 `modeld`가 `invalid route map or server`를 기록하는지 확인합니다. 해당 오류 수정은 콤마 쪽 변경입니다. [ssikssik-pilot 수정 커밋](https://github.com/ssikssik/ssikssik-pilot/commit/f16823ee5)
4. 절전과 복귀는 [작업 기록의 재검증 순서](history.md#재검증-순서)대로 확인합니다. USB 인식과 모델 출력 재개를 각각 확인합니다.
