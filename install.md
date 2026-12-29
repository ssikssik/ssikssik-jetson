<a name="jetson-orin-nxorin-nano-8gb에-jetpack과-jetlink-설치하기"></a>

# 씩씩 젯슨 · 처음 설치

[첫 화면](README.md) · [서버만 업데이트](upgrade.md) · [모델 선택](model-list.md) · [연결 확인](#4-모델-준비와-연결-확인)

**JetPack과 TensorRT가 이미 준비돼 있다면 [서버 설치](#3-jetlink와-tensorrt-설치)부터 시작하세요.** 기존 ssikssik 서버만 업데이트할 때는 SSD 초기화나 JetPack 재설치가 필요 없습니다.

| 환경 | 설치할 파일 |
| --- | --- |
| 젯슨에서 GitHub 접속 가능 | [SSH 설치기](#ssh로-설치) 또는 [젯슨 터미널](#n16-서버-한-줄-설치) |
| PC에서만 인터넷 사용 가능 | [Windows USB](#windows-usb) · [macOS USB](#macos-usb) · [USB 메모리](#usb-메모리로-설치) |

## 1. 보드별 JetPack 준비

대상은 Orin NX 8·16GB와 Orin Nano 8GB입니다. **보드 모델을 먼저 확인하고 설치할 저장장치를 백업하세요.** 아래 플래시 예시는 JetPack 7.2.1 기준입니다. 7.2.2로 부팅 중이라면 [현재 버전 확인](#2-첫-부팅-확인)으로 넘어가세요.

### Orin Nano 8GB

- **NVIDIA 개발 키트**는 먼저 JetPack 6.x 세대의 UEFI·QSPI 펌웨어를 확인하세요. 이전 펌웨어를 사용 중이면 [NVIDIA 초기 설정 안내](https://docs.nvidia.com/jetson/orin-nano-devkit/user-guide/quick_start.html)에 따라 먼저 갱신합니다. R39.2.1 Jetson ISO는 부팅용 USB 메모리에 기록하고, 해당 USB로 부팅한 뒤 설치할 저장장치를 고릅니다.
- **다른 캐리어보드**는 제조사의 보드 지원 패키지(BSP)와 QSPI 준비 절차를 따르세요. [NVIDIA 모듈과 보드 조합](https://docs.nvidia.com/jetson/archives/r39.2/DeveloperGuide/IN/QuickStart.html)에서 모듈 번호도 확인할 수 있습니다.
- Nano 8GB의 엔진 빌드, 처리 속도와 절전 복귀는 실기 검증 전입니다. 설치기는 Nano에 NX 전력 모드를 강제하지 않습니다.

### Orin NX·Yahboom SUPER에서 QSPI와 NVMe 준비

[기존 시험 장치](history.md#하드웨어와-설치)는 Yahboom Orin SUPER 캐리어보드, Orin NX 8GB, KIOXIA 256GB NVMe 조합이었습니다. 다른 보드에는 제조사가 안내한 프로필을 사용하세요.

1. 플래시 대상 NVMe의 모델과 용량을 확인하고 다른 외장 저장장치는 분리합니다. **대상 NVMe의 기존 데이터는 지워집니다.**
2. 기존 Carrot 이미지에서 전환하거나 QSPI 버전이 불분명하면 [Yahboom 보드 안내](https://www.yahboom.net/study/Orin-NX-SUPER/21381)에서 부트로더 갱신 순서를 먼저 확인합니다.
3. Linux 호스트에 R39.2.1 BSP와 같은 버전의 샘플 루트 파일시스템을 준비합니다. 루트 파일시스템을 `Linux_for_Tegra/rootfs`에 풀고 [NVIDIA R39.2.1 플래시 가이드](https://docs.nvidia.com/jetson/archives/r39.2.1/DeveloperGuide/SD/FlashingSupport.html)의 외장 NVMe용 initrd 절차를 확인합니다.
4. 보드 전원을 끈 상태에서 제조사 설명서에 따라 복구 모드로 설정합니다. 복구 USB를 호스트에 연결하고 전원을 넣은 뒤 `lsusb -d 0955:`로 장치가 보이는지 확인합니다. 플래시가 끝나면 전원을 끄고 복구 점퍼를 뺀 뒤 정상 부팅합니다.

Mac의 Linux 가상 머신에서 USB 전달이 첫 전송 중 멈춘 사례가 있습니다. USB 2.0 전달로 복구 단계를 진행한 기록이 있으나 반복 설치에는 보드 제조사가 안내한 Linux 호스트를 권합니다.

## 2. 첫 부팅 확인

젯슨에서 초기 계정을 만들고 터미널을 엽니다. 아키텍처는 `arm64`여야 합니다. 두 번째 명령으로 설치된 Jetson Linux(L4T) 패키지 버전을 확인하세요.

```bash
dpkg --print-architecture
dpkg-query -W nvidia-l4t-core
head -n 1 /etc/nv_tegra_release
lsblk -d -o NAME,MODEL,SIZE
```

| L4T | JetPack | TensorRT |
| --- | --- | --- |
| 39.2.1 | 7.2.1 | 10.16.2.10 |
| 39.2.2 | 7.2.2 | 11.4.1.31 |

다른 버전이면 설치를 멈추고 보드 지원 범위를 확인하세요. 설치기는 `nvidia-l4t-core` 버전으로 두 빌드를 구분합니다. 7.2.1은 `/etc/nv_tegra_release`의 `R39`와 `REVISION: 2.1`도 인식합니다.

<details>
<summary>무선 연결과 절전 지원 확인</summary>

```bash
ip -br addr
nmcli device status
lspci -nnk | grep -A3 -i 'network controller'
cat /sys/power/mem_sleep
```

AX210은 `iwlwifi` 드라이버를 확인합니다. 절전 목록에 `deep`이 있어도 [USB 주차 절전 SC7](usb-sc7/README.md#설치-조건)은 보드, 부팅 설정과 기기별 페어링 조건을 따로 확인해야 합니다.

</details>

## 3. JetLink와 TensorRT 설치

### 런타임 준비와 수동 설치

먼저 보드에 맞는 NVIDIA 패키지로 TensorRT 런타임을 준비하세요. 서버 설치기는 이미 설치된 런타임에서 추론 기능이 열리는지 확인합니다.

- **JetPack 7.2.1**은 `libnvinfer10`, `libnvinfer-plugin10`, `libnvonnxparsers10`을 확인합니다.
- **JetPack 7.2.2**는 `libnvinfer11`, `libnvinfer-plugin11`, `libnvonnxparsers11`을 확인합니다.

```bash
dpkg-query -W 'libnvinfer*' 'libnvonnxparsers*'
```

<details>
<summary>JetPack 7.2.1에서 보관한 ARM64 패키지로 설치하는 경우</summary>

기존 장치는 TensorRT 10.16.2.10과 CUDA 13.2 계열을 사용했습니다. 버전이 맞는 파일 세 개가 들어 있는 폴더에서 먼저 모의 설치 결과를 확인하세요.

```bash
sudo apt-get -s --no-remove --no-install-recommends install \
  ./libnvinfer10_*.deb ./libnvinfer-plugin10_*.deb \
  ./libnvonnxparsers10_*.deb
```

패키지 충돌이나 삭제가 없는지 확인한 뒤에만 `-s`를 빼고 설치합니다. 7.2.2의 TensorRT 11에는 위 예시를 사용하지 마세요.

</details>

### SSH로 설치

[최신 설치 파일](https://github.com/ssikssik/ssikssik-jetson/archive/refs/heads/main.zip)을 풀고 PC에서 터미널을 엽니다. 주차 후 젯슨에 전원을 공급하고 젯슨 IP와 계정을 확인하세요. 첫 연결에서는 SSH 호스트 지문을 확인합니다.

#### Windows

PowerShell 5.1 또는 7에서 `Get-Command ssh.exe`로 OpenSSH 클라이언트를 확인하세요. 포트를 바꾼 경우에만 아래의 `22`를 수정합니다.

```powershell
.\install-n16.ps1 -Jetson 'user@192.168.1.100' -Port 22 -Parked
```

#### macOS

```bash
bash install-ssh.sh --parked user@192.168.1.100
```

[Windows 설치기](install-n16.ps1)와 [macOS 설치기](install-ssh.sh)는 같은 버전의 서버 설치 스크립트, 모델 목록과 도구를 젯슨에서 내려받고 SHA-256을 검사합니다. 로그인과 `sudo` 인증 후 [설치할 모델](README.md#설치할-모델-선택)을 고르세요. 서버만 설치할 때는 **1번**입니다.

### N16 서버 한 줄 설치

젯슨 터미널에서 서버만 설치할 때 사용합니다. N16 외에 다른 모델을 선택할 때도 같은 설치기를 씁니다. [install-n16.sh](install-n16.sh)를 내려받은 폴더에서 실행하세요.

```bash
sudo bash install-n16.sh --parked
```

<details>
<summary>젯슨에서 설치 파일을 직접 내려받기</summary>

```bash
repo=https://raw.githubusercontent.com/ssikssik/ssikssik-jetson
installer=$(mktemp) &&
  curl -fsSL "$repo/main/install-n16.sh" -o "$installer" &&
  sudo bash "$installer" --parked
```

</details>

<a name="c-to-c-오프라인-설치와-ssh-설치"></a>

### 오프라인으로 서버 설치

**USB 케이블로 설치하면 PC가 젯슨의 JetPack 버전에 맞는 서버를 자동으로 보냅니다.** 젯슨에 [JetPack과 TensorRT](#2-첫-부팅-확인)가 설치돼 있고 USB 시리얼 로그인이 가능해야 합니다. 시리얼 콘솔을 쓸 수 없다면 [USB 메모리로 설치](#usb-메모리로-설치)하세요.

인터넷이 되는 PC에 Python 3.9 이상과 `curl`을 준비하세요. [최신 ZIP](https://github.com/ssikssik/ssikssik-jetson/archive/refs/heads/main.zip)을 풀고 [install-usb.py](install-usb.py)가 있는 폴더에서 실행합니다. 기존 설치기에 `최신 정식 릴리스` 표시가 없으면 이번에 한 번 새 설치기로 바꿔 주세요.

- **서버만 설치**하려면 아래 명령을 그대로 쓰세요. `--prepare`가 매번 [GitHub 최신 정식판](https://github.com/ssikssik/ssikssik-jetson/releases/latest)을 확인합니다. 젯슨 설치기와 7.2.1·7.2.2용 서버 두 개(현재 합계 약 51 MB), 검증 파일을 `offline`에 저장합니다.
- **모델도 함께 설치**하려면 준비 명령의 `--models server`를 빼고 [설치 메뉴](README.md#설치할-모델-선택)에서 고르세요. `--models n16`, `--models all`, `--models 3,9,11`처럼 지정해도 됩니다. 설치할 때는 저장된 선택을 사용합니다.

**다음 서버 업데이트부터는 같은 폴더에서 `--prepare` 명령만 다시 실행하세요.** 시험판은 건너뛰고 SHA-256이 일치하는 서버 파일은 재사용합니다. `--parked`는 인터넷 없이 마지막으로 준비한 파일을 다시 검증하고 설치합니다.

<details>
<summary>최신 버전을 확인하지 못하거나 검증이 실패할 때</summary>

PC에서 GitHub에 접속할 수 있는지 확인하세요. 정식판과 공식 젯슨 설치기가 가리키는 버전이나 SHA-256이 다르면 준비를 멈춥니다. 배포 직후에는 잠시 기다렸다가 `--prepare`를 다시 실행하세요. 손상된 서버 파일은 다시 받습니다.

조회나 다운로드가 실패하면 이전에 준비를 마친 설치본이 유지됩니다. `--parked`로 진행할 때는 `서버 확인 완료`에 표시된 파일의 버전을 확인하세요. 새 버전이 필요하면 `--prepare`에서 `SHA-256 확인 완료`가 나온 뒤 설치하세요.

</details>

#### Windows USB

PowerShell에서 파일을 준비합니다.

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install pyserial==3.5
.\.venv\Scripts\python.exe install-usb.py --prepare --models server
```

`SHA-256 확인 완료`가 나오면 [젯슨을 연결](#usb-연결과-로그인)하고 같은 폴더에서 실행합니다.

```powershell
.\.venv\Scripts\python.exe install-usb.py --parked
```

#### macOS USB

터미널에서 파일을 준비합니다.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install pyserial==3.5
.venv/bin/python install-usb.py --prepare --models server
```

`SHA-256 확인 완료`가 나오면 [젯슨을 연결](#usb-연결과-로그인)하고 같은 폴더에서 실행합니다.

```bash
.venv/bin/python install-usb.py --parked
```

#### USB 연결과 로그인

1. 주차 후 젯슨에 전원을 공급하고 정상 부팅합니다. 콤마를 분리하고 젯슨의 USB 장치 모드 지원 포트에 PC를 데이터 케이블로 연결하세요. 다른 시리얼 터미널은 닫습니다.
2. PC에서 위의 `--parked` 명령을 실행하고 Enter를 눌러 젯슨에 로그인합니다. `sudo -v`로 인증한 뒤 명령 프롬프트가 돌아오면 **Ctrl + ]** 를 누르세요.
3. `JetPack 7.2.1 감지` 또는 `JetPack 7.2.2 감지`를 확인하세요. 해당 서버와 검증 파일만 전송하고, 모델을 선택했다면 이어서 설치합니다. [서버 확인](README.md#3-설치-확인)이 끝날 때까지 전원과 USB 연결을 유지하세요. 모델이 많으면 수 시간이 걸릴 수 있으니 PC 자동 잠자기를 꺼 두세요.

**포트를 자동으로 찾지 못하면** Windows 장치 관리자에서 COM 번호를 확인하거나 macOS에서 `ls /dev/cu.usbmodem*`을 실행하세요. `--parked` 뒤에 실제 포트를 `--port COM5` 또는 `--port /dev/cu.usbmodem1234` 형식으로 지정합니다.

#### USB 메모리로 설치

서버만 설치할 때는 다음 세 파일을 USB 메모리로 옮겨도 됩니다.

1. PC에서 [0.9.8a용 install-n16.sh](https://raw.githubusercontent.com/ssikssik/ssikssik-jetson/2b7f2c5ca7878f8117821d6d89b5a8da4b00ef8b/install-n16.sh)를 저장합니다.
2. 아래 표에서 내 JetPack에 해당하는 **한 행의 파일 두 개**를 더 받습니다. 압축을 풀거나 파일 이름을 바꾸지 마세요.

| JetPack | 서버 압축 파일 | 검증 파일 |
| --- | --- | --- |
| 7.2.1 | [TensorRT 10](https://github.com/ssikssik/ssikssik-jetson/releases/download/v0.11.2-ssikssik-0.9.8a/jetlink-server-0.11.2-ssikssik-0.9.8a-linux-aarch64.tar.gz) | [SHA-256](https://github.com/ssikssik/ssikssik-jetson/releases/download/v0.11.2-ssikssik-0.9.8a/jetlink-server-0.11.2-ssikssik-0.9.8a-linux-aarch64.tar.gz.sha256) |
| 7.2.2 | [TensorRT 11](https://github.com/ssikssik/ssikssik-jetson/releases/download/v0.11.2-ssikssik-0.9.8a/jetlink-server-0.11.2-ssikssik-0.9.8a-linux-aarch64-trt11.tar.gz) | [SHA-256](https://github.com/ssikssik/ssikssik-jetson/releases/download/v0.11.2-ssikssik-0.9.8a/jetlink-server-0.11.2-ssikssik-0.9.8a-linux-aarch64-trt11.tar.gz.sha256) |

3. 세 파일을 젯슨의 빈 폴더에 복사합니다. 주차 상태에서 해당 폴더를 열고 아래 명령을 실행하세요. `OK`가 나오면 다음 줄에서 설치기가 고정된 SHA-256도 확인합니다.

```bash
sha256sum -c ./*.tar.gz.sha256 &&
  sudo bash install-n16.sh --parked --offline "$PWD"
```

4. [서버 버전과 서비스](README.md#3-설치-확인)를 확인합니다. 모델을 추가하려면 인터넷에 연결된 [콤마에서 선택](README.md#콤마에서-신규-모델-받기)하세요.

### 설치기가 하는 일

설치기는 서버 파일과 체크섬을 확인하고 `trt: usable`을 검사합니다. 새 설치에서는 서비스를 등록합니다. 기존 서버를 갱신할 때는 설정을 유지하며, 새 서비스가 안정적으로 시작하지 않으면 이전 버전으로 복구를 시도합니다.

<details>
<summary>설치 경로와 서비스 진단 명령</summary>

| 위치 | 역할 |
| --- | --- |
| `/opt/jetlink/current` | 현재 서버 디렉터리 |
| `/etc/jetlink/server.env` | 캐시 위치와 기본 절전 시간 |
| `/mnt/data/jetlink` | 새 설치의 기본 모델·엔진 저장소 |

캐시가 별도 드라이브에 있다면 서비스가 시작될 때 해당 드라이브가 마운트돼야 합니다. 새 설치의 `JETLINK_SLEEP_AFTER=300`은 콤마 USB 장치가 사라진 뒤부터 시간을 셉니다. USB-C 상대 장치가 계속 감지되면 절전이 보류될 수 있습니다. [기존 시험 기록](history.md#12월-20일-c-to-c-재연결)

```bash
/opt/jetlink/current/bin/jetlink-server backends --backend trt
systemctl is-enabled jetlink-server
systemctl is-active jetlink-server
journalctl -u jetlink-server -n 40 --no-pager
```

</details>

## 4. 모델 준비와 연결 확인

1. [씩씩웹에서 Jetlink USB를 켜고 모델을 선택](README.md#4-주행-모델-준비와-콤마-연결)합니다. 젯슨이 준비를 마칠 때까지 주차 상태로 기다립니다.
2. 젯슨에서 아래 명령으로 포트 역할, 콤마 인식과 연결 속도를 확인합니다.

```bash
cat /sys/class/usb_role/*/role
lsusb -d 1209:0001
lsusb -t
```

3. USB-C 역할이 `host`인지, 콤마 장치가 `1209:0001`로 보이는지 확인합니다. `lsusb -t`에서 **해당 장치**가 `5000M`이면 SuperSpeed입니다. `480M`이면 USB 3 데이터 케이블과 포트부터 확인하세요.
4. 씩씩웹의 **도구 → 모델 변경**에서 호스트가 실행 중인 모델을 확인하고 젯슨 서비스 로그에서 추론 프레임이 계속 들어오는지 확인하세요. `active`만으로는 모델 출력을 확인할 수 없습니다.

![씩씩웹에서 확인한 USB 연결과 서버 버전, 온도와 팬 속도 예시](docs/overview/server-status.png)

*예시 데이터를 사용한 화면입니다. 모델을 바꿨다면 원하는 모델 이름이 표시되는지도 확인하세요.*

<details>
<summary>젯슨 터미널에서 모델만 추가할 때</summary>

콤마나 설치 메뉴에서 이미 모델을 준비했다면 건너뛰세요. 젯슨에서 서버가 실행 중이고 모델을 받을 인터넷 연결이 있어야 합니다. 주차 후 [모델 준비 도구](model_setup.py)와 [모델 목록](models.json)을 같은 폴더에 두고 실행합니다. 준비 중 서버가 일시 중지됩니다.

아래 명령은 앞의 [체크 목록 예시](model-list.md)처럼 9번 N16 Nav와 11번 N16 KR v8만 받습니다.

```bash
sudo python3 -I -X utf8 -u model_setup.py --parked --models 9,11
```

`9,11` 대신 [모델 번호](model-list.md)를 쉼표로 구분해 넣을 수 있습니다. `--models 9,11`을 빼면 설치 메뉴가 열립니다. 준비가 끝난 뒤 실행할 모델은 콤마에서 선택합니다.

</details>

N16 KR v8로 연결한 뒤 `invalid route map or server`가 반복되면 [콤마의 지도 입력 수정 내역](https://github.com/ssikssik/ssikssik-pilot/commit/f16823ee5)도 확인하세요. 절전 후 복귀는 [기존 시험의 재검증 순서](history.md#재검증-순서)에 따라 USB 인식과 모델 출력 재개를 각각 확인하세요.

[처음으로](README.md) · [서버 업데이트](upgrade.md) · [모델 번호와 용량](model-list.md)
