# ssikssik Jetson · N16 Jetlink 서버 및 주행 모델 설치

**Jetson Orin NX 8GB·16GB와 Orin Nano 8GB**에서 Jetlink 서버를 설치하거나 업데이트할 수 있습니다.

## 1. 설치 준비

- Jetson에 **JetPack 7.2.1 (Jetson Linux R39.2.1)**과 **TensorRT 런타임**을 준비합니다. 처음 설치한다면 [보드별 JetPack 준비](install.md#1-보드별-jetpack-준비)와 [TensorRT 패키지 설치](install.md#런타임-준비와-수동-설치)를 먼저 확인하세요.
- **젯슨에 인터넷이 없으면** Windows PC 또는 Mac과 USB-C 데이터 케이블로 연결하세요. **SSH로 설치하려면** 젯슨에서 GitHub와 선택한 모델 배포 사이트에 접속할 수 있어야 합니다.
- 두 방식 모두 젯슨의 초기 계정 설정을 마치고 `sudo` 권한을 준비하세요.
- 설치 중 Jetlink 서비스가 재시작됩니다. 차량에 연결된 경우 정차한 뒤 실행하세요.

## 2. 설치 방법 선택

| PC | C-to-C 오프라인 설치 | SSH 온라인 설치 |
|---|---|---|
| Windows | [PowerShell에서 USB 연결](#windows-usb) | [PowerShell에서 SSH 연결](#windows-ssh) |
| macOS | [터미널에서 USB 연결](#macos-usb) | [터미널에서 SSH 연결](#macos-ssh) |

### 설치할 모델 선택

Windows와 Mac에서 같은 메뉴를 사용합니다. **USB는 PC에서 준비할 때**, **SSH는 젯슨 로그인과 sudo 인증 후** 번호를 입력하세요. 어느 쪽이든 서버를 설치하고 선택한 모델의 SHA-256을 검사한 뒤 젯슨에서 TensorRT 엔진을 하나씩 빌드하고 로드합니다.

| 번호 | 설치 항목 | 모델 다운로드 용량 |
|---|---|---:|
| 1 | 서버만 설치 또는 업데이트 | 0 GB |
| 2 | N16 Nav, N16 KR v5, N16 KR v8 | 약 2.44 GB |
| 3 | N16을 포함한 빅모델 39개 전체 | 약 37.81 GB |
| 4 | 체크박스로 원하는 모델 선택 | 선택에 따라 다름 |

**4번을 고르면 체크 목록이 열립니다.** ↑·↓로 이동하고 스페이스바로 체크하거나 해제하세요. 여러 모델을 체크한 뒤 Enter로 확정합니다. A는 전체 선택·해제, Q는 취소입니다. 상단에서 선택 개수와 모델 용량 합계를 확인할 수 있습니다.

예를 들어 N16 KR v8만 설치하려면 해당 줄에서 스페이스바를 눌러 `[x]`로 바꾼 뒤 Enter를 누르세요.

![N16 Nav와 N16 KR v8을 함께 선택한 예시](checklist.png)

[모델 목록과 파일 크기](model-list.md)를 참고하세요. 서버만 설치하면 기존 모델을 유지하며 엔진을 새로 빌드하지 않습니다.

- 전체 설치 시 USB 준비용 PC에는 40 GB 이상, 젯슨의 기본 캐시 경로 `/mnt/data/jetlink`에는 여유 공간 85 GB 이상을 권장합니다. 실제 엔진 크기는 장치와 런타임에 따라 달라집니다.
- 모델 전송과 빌드 동안 Jetlink 서비스가 중지됩니다. USB 시리얼로 전체 모델을 전송하면 여러 시간이 걸릴 수 있습니다. 완료할 때까지 차량을 운행하지 말고 전원과 연결을 유지하세요. PC 자동 잠자기도 꺼 두세요.
- 중단되면 같은 선택으로 다시 실행하세요. 완료된 모델은 체크섬을 확인해 재사용하고 호환되는 엔진은 다시 로드합니다. 전송 중이던 파일은 처음부터 다시 받습니다. 기존 모델 선택은 유지합니다.

### C-to-C 오프라인 설치

PC에 Python 3.9 이상과 `curl`을 준비하세요. [저장소 ZIP](https://github.com/ssikssik/ssikssik-jetson/archive/refs/heads/main.zip)을 받아 압축을 풀고 **install-usb.py가 있는 폴더**에서 터미널을 엽니다. Windows와 macOS 모두 [같은 USB 설치 스크립트](install-usb.py)를 사용합니다.

1. PC에 인터넷이 연결돼 있을 때 아래의 **준비 명령**을 실행합니다. `--prepare`가 서버 번들, 체크섬, 선택한 모델과 선택 내역을 `offline` 폴더에 저장합니다. 준비를 마치면 PC와 젯슨 모두 인터넷 없이 설치할 수 있습니다.
2. 젯슨에 DC 전원을 공급하고 복구 점퍼를 뺀 상태로 정상 부팅합니다. 콤마 대신 PC를 젯슨의 USB 장치 모드 지원 포트에 C-to-C로 연결합니다. 열려 있는 시리얼 터미널은 닫습니다.
3. 아래의 **설치 명령**을 실행하고 Enter를 눌러 젯슨에 직접 로그인합니다. `sudo -v`로 인증하고 명령 프롬프트가 돌아오면 **Ctrl + ]** 를 누르세요. 파일 전송, SHA-256 검증, 설치 및 서비스 확인이 이어집니다.

메뉴를 생략하려면 준비 명령 끝에 `--models server`, `--models n16`, `--models all` 또는 `--models 3,9,11`을 붙이세요. 설치 명령은 저장한 선택을 그대로 사용합니다. 준비 중 오류가 나면 `--prepare`부터 다시 실행하세요.

#### Windows USB

PowerShell에서 준비합니다.

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install pyserial==3.5
.\.venv\Scripts\python.exe install-usb.py --prepare
```

설치 명령

```powershell
.\.venv\Scripts\python.exe install-usb.py --parked
```

#### macOS USB

터미널에서 준비합니다.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install pyserial==3.5
.venv/bin/python install-usb.py --prepare
```

설치 명령

```bash
.venv/bin/python install-usb.py --parked
```

**포트가 자동으로 잡히지 않으면** Windows 장치 관리자에서 COM 번호를 확인하거나 Mac에서 `ls /dev/cu.usbmodem*`을 실행하세요. 설치 명령 끝에 실제 포트를 지정합니다. 예시는 `--port COM5` 또는 `--port /dev/cu.usbmodem1234`입니다. USB 시리얼 로그인 콘솔이 활성화된 젯슨에서 사용할 수 있습니다.

### SSH 온라인 설치

#### macOS SSH

저장소 폴더에서 [macOS SSH 스크립트](install-ssh.sh)를 실행하세요. 예시의 계정과 IP 주소를 젯슨에 맞게 바꾸세요.

```bash
bash install-ssh.sh --parked user@192.168.1.100
```

#### Windows SSH

정차한 상태에서 `user@192.168.1.100`을 젯슨 계정과 IP 주소로 바꿔 실행하세요. Windows에 OpenSSH 클라이언트가 필요합니다.

```powershell
$file = Join-Path $env:TEMP ('ssikssik-' + [guid]::NewGuid() + '.ps1'); try { Invoke-WebRequest -UseBasicParsing -ErrorAction Stop https://raw.githubusercontent.com/ssikssik/ssikssik-jetson/main/install-n16.ps1 -OutFile $file; & $file -Jetson 'user@192.168.1.100' -Parked } finally { Remove-Item -LiteralPath $file -ErrorAction SilentlyContinue }
```

[Windows 설치 방법](install.md#windows) · [PowerShell 스크립트](install-n16.ps1)

### Jetson 터미널에서 서버만 직접 설치

```bash
installer=$(mktemp) && curl -fsSL https://raw.githubusercontent.com/ssikssik/ssikssik-jetson/main/install-n16.sh -o "$installer" && sudo bash "$installer" --parked
```

[설치 스크립트](install-n16.sh)가 [N16 서버 번들](https://github.com/ssikssik/ssikssik-jetson/releases/tag/v0.10.4-ssikssik-n16.2)의 SHA-256과 TensorRT 사용 가능 여부를 확인한 뒤 서비스를 시작합니다. 기존 설치를 업데이트할 때는 설정과 이전 서버 버전을 보존합니다.

## 3. 설치 확인

USB 및 SSH 설치기는 아래 확인까지 자동으로 실행합니다. 직접 확인할 때는 Jetson 터미널에서 실행하세요.

```bash
/opt/jetlink/current/bin/jetlink-server --version
systemctl is-active jetlink-server
```

각각 `0.10.4-ssikssik-n16.2`와 `active`가 나오면 서버가 실행 중입니다. 서비스가 시작되지 않으면 `journalctl -u jetlink-server -n 40 --no-pager`로 최근 오류를 확인하세요.

## 4. 주행 모델 준비와 콤마 연결

1. 2~4번을 선택했다면 `모델 …개 TensorRT 준비 완료`와 마지막 `active`를 확인하세요. 서버만 설치한 경우 같은 스크립트를 다시 실행해 모델을 추가하거나 [수동 빌드](install.md#4-모델-준비와-연결-확인)를 이용하세요.
2. Jetson과 콤마를 USB-C 데이터 케이블로 연결하고 콤마에서 Jetlink USB를 켠 뒤 준비한 모델을 선택하세요.
3. Jetson에서 `lsusb -d 1209:0001`로 콤마 인식을 확인하고, 콤마에서 선택한 모델의 출력이 계속 들어오는지 확인하세요.

새 설치의 기본 설정에서는 콤마 USB 장치가 5분 동안 보이지 않으면 Jetson이 절전을 시도합니다. 이 타이머는 USB 연결 상태를 기준으로 작동합니다.

Orin Nano 8GB에서 엔진 빌드, 처리 속도, 절전 복귀는 아직 실기 검증 전입니다.

[상세 설치 가이드](install.md) · [모델 39개 처리 시간](models.md) · [설치 및 절전 시험 기록](history.md)
