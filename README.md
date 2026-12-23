<div align="center">

# ssikssik-jetson · 씩씩 젯슨

**JetLink V3 서버 · 모델 준비 · USB 연결과 주차 절전**

[설치 시작](#1-설치-준비) · [기존 사용자 업데이트](upgrade.md) · [배포본](https://github.com/ssikssik/ssikssik-jetson/releases) · [씩씩파일럿](https://github.com/ssikssik/ssikssik-pilot)

</div>

---

콤마에 연결하는 Jetson의 JetLink 서버와 모델 설치 도구입니다. **Jetson Orin NX 8GB·16GB, Orin Nano 8GB**를 위한 설치 경로를 제공합니다. 현재 정식 서버는 **0.9.4e**이며 전체 버전은 [0.11.2-ssikssik-0.9.4e](https://github.com/ssikssik/ssikssik-jetson/releases/tag/v0.11.2-ssikssik-0.9.4e)입니다. 앞부분은 기반 JetLink 버전이고 끝부분은 ssikssik 서버 버전입니다.

> **먼저 읽어 주세요**
> - 서버 설치, 모델 준비와 USB 절전은 조건이 각각 다릅니다. NOO v8과 SC7은 지원 환경을 확인한 뒤 고르는 선택 기능입니다.
> - 서버만 업데이트하면 기존 모델과 설정을 유지합니다. 자동 절전을 새로 켜지 않습니다.
> - 설치 중에는 JetLink가 재시작됩니다. 차량에 연결했다면 정차한 뒤 진행하세요.

## 처음 오셨다면

| 현재 상태 | 시작할 곳 |
| --- | --- |
| JetPack부터 설치해야 함 | [보드별 OS와 TensorRT 준비](install.md) |
| PC와 USB로 서버 설치 | [Windows](#windows-usb) · [macOS](#macos-usb) |
| SSH로 서버 설치 | [macOS](#macos-ssh) · [Windows](#windows-ssh) |
| 기존 서버를 업데이트 | [버전 확인과 단계별 갱신](upgrade.md) |
| 콤마에서 모델을 추가 | [신규 모델 받기](#콤마에서-신규-모델-받기) |

## 콤마와 젯슨은 이렇게 연결합니다

콤마의 **JetLink USB**를 켜고 외부 주행 모델을 선택합니다. 젯슨은 USB 호스트, 콤마는 USB 장치로 동작합니다. 콤마 앱과 젯슨 서버는 각각 업데이트하며, 엔진 준비와 모델 READY를 확인한 뒤 사용합니다.

- USB 3 데이터 연결에 맞는 케이블을 사용하고 연결 상태에서 **5Gbps / SuperSpeed**를 확인합니다. 케이블을 꽂은 것만으로 연결 속도를 판단하지 않습니다.
- 모델 파일을 받은 뒤 젯슨이 현재 TensorRT 환경에 맞는 엔진을 준비합니다. 모델 다운로드·엔진 빌드·실제 연결 완료는 서로 다른 단계입니다.
- 시동 OFF 상태나, 시동을 켠 채 P단에 완전히 정차하고 주행 보조를 해제한 상태에서 콤마가 서버 업데이트 파일을 검증하고 USB로 보냅니다. P단을 벗어나면 전송을 중단합니다.
- Wi-Fi·유선 LAN 주소는 USB를 통해 콤마에 보고합니다. 주소가 아직 없다는 표시와 서버 버전 업데이트 표시는 구분합니다.

## 선택 기능

| 기능 | 조건과 안내 |
| --- | --- |
| **JetLink V3 모델** | 기존 모델을 유지하거나 필요한 모델만 추가합니다. [모델 안내](models.md) |
| **Springbok NOO v8 r2** | 기본 꺼짐. 호환 Orin NX에서 통합 ONNX를 시스템 TensorRT로 준비합니다. 별도 TensorRT 10.3 보조 서비스가 필요하지 않습니다. [설치·검증 조건](noo-v8/README.md) |
| **USB 자동 복구** | 장치 역할과 연결 상태를 확인하고 복구합니다. [복구 안내](usb-recovery/README.md) |
| **USB 주차 절전 SC7** | 지원 보드·호스트 전용 부팅·기기별 페어링이 필요합니다. 문 닫힘과 P단·시동 OFF 확인 후 5분 대기, 문 열림 시 USB 복귀를 사용합니다. [설치 조건](usb-sc7/README.md) |
| **AX210 부팅 순서** | 해당 드라이버 문제가 확인된 기기의 선택 설정입니다. [안내](ax210-boot/README.md) |

SC7의 승인과 USB 깨우기는 Wi-Fi 없이 동작합니다. 현재 절전 설치기는 지정한 Orin NX·캐리어보드 조합만 지원하므로 Orin Nano와 다른 보드에 그대로 적용하지 마세요. [시험 기록과 적용 범위](history.md)

---

## 1. 설치 준비

- Jetson에 **JetPack 7.2.1**(Jetson Linux R39.2.1)과 **TensorRT 런타임**을 준비합니다. 처음 설치한다면 [보드별 JetPack 준비](install.md#1-보드별-jetpack-준비)와 [TensorRT 패키지 설치](install.md#런타임-준비와-수동-설치)를 먼저 확인하세요.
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
| 2 | N16 Nav, N16 KR v5, N16 KR v8, N16 KR T6w5 (v9) | 약 3.26 GB |
| 3 | N16을 포함한 빅모델 43개 전체 | 약 40.99 GB |
| 4 | 체크박스로 원하는 모델 선택 | 선택에 따라 다름 |

**4번을 고르면 체크 목록이 열립니다.** ↑·↓로 이동하고 스페이스바로 체크하거나 해제하세요. 여러 모델을 체크한 뒤 Enter로 확정합니다. A는 전체 선택·해제, Q는 취소입니다. 상단에서 선택 개수와 모델 용량 합계를 확인할 수 있습니다.

**N16 KR T6w5**(v9)는 직접 선택 **41번**이며 N16 묶음에도 포함됩니다. 기존 사용자는 콤마의 ssikssik-pilot을 업데이트한 뒤 **Jetlink 모델 → N16 → N16 KR T6w5**(v9)를 선택하세요. 콤마가 원본 ONNX를 검증하고 USB로 전송합니다. 젯슨에서 TensorRT 빌드가 끝날 때까지 정차 상태로 연결을 유지하세요. 이 모델의 실기 빌드와 주행은 아직 검증하지 않았습니다.

**LS2 Nav v2 A0**와 **LS2 Nav L10B**는 직접 선택 **42번**, **43번**입니다. 젯링크 carrot .94 APK에 들어 있는 지도 입력 내비 모델이며 N16 묶음에는 포함되지 않습니다. 콤마에서는 LS2가 포함된 ssikssik-pilot으로 업데이트한 뒤 **Jetlink 모델 → LS2 Nav**에서 선택하세요. N16과 같은 지도 프로토콜을 쓰므로 이 씩씩 젯링크 서버가 필요합니다. 콤마가 원본 ONNX를 검증하고 USB로 전송합니다. 젯슨 실기 빌드와 추론, 주행은 아직 검증하지 않았습니다.

**ETCW Driving**은 직접 선택 목록 40번입니다. 콤마에서는 ETCW가 포함된 ssikssik-pilot으로 업데이트한 뒤 **Jetlink 모델 → Nov - Dec → ETCW Driving**을 선택하세요. [써니파일럿 원본](https://huggingface.co/datasets/sunnypilot/sunnypilot_models_v1/tree/main/models/onnx)을 사용하며 젯슨 실기 빌드와 추론은 아직 검증하지 않았습니다.

#### 콤마 업데이트로 젯슨 서버도 갱신하기

최신 ssikssik-pilot의 main·ssikssik-rust는 서버 `0.9.4e`를 자동 업데이트 대상으로 사용합니다. 구형 수신기는 `n16.5`, `0.9`, `0.9.2`, `0.9.4` 중 필요한 중간 버전을 거칩니다. `n16.3` 이하는 설치 메뉴 **1번**으로 서버만 갱신하세요. [현재 버전별 경로와 문제 해결](upgrade.md)

#### SSD 여유 공간과 TensorRT 엔진 관리

`0.10.4-ssikssik-n16.3`부터 TensorRT 엔진 수에 고정 제한이 없습니다. 새 엔진을 빌드하기 직전에 캐시가 있는 디스크에서 **8GB + 해당 ONNX 파일 크기**만큼 여유 공간이 있는지 확인합니다. 예를 들어 ETCW Driving은 ONNX 저장 후 약 8.77GB가 필요합니다. 빌드 후 남는 공간은 실제 엔진 크기에 따라 달라집니다.

- 공간이 부족하면 현재 TensorRT 환경에서 쓰는 엔진 중 파일 수정 시각이 오래된 순서로 엔진과 해당 메타데이터를 정리합니다. 하나씩 지우고 여유 공간을 다시 확인합니다.
- 빌드 대상, 마지막으로 로드한 모델, 젯슨에 선택 정보가 저장된 모델의 엔진은 보호합니다. 원본 ONNX는 남아 있어 정리된 엔진을 다시 선택하면 재빌드할 수 있습니다.
- 정리 가능한 엔진을 모두 합쳐도 예상 공간이 부족하거나 여유 공간을 읽지 못하면 정리를 시작하지 않고 빌드를 중단합니다. 다운로드 자체에 필요한 공간은 미리 확보하세요. 이 정책은 주기적으로 파일을 지우지 않습니다.

예를 들어 N16 KR v8만 설치하려면 해당 줄에서 스페이스바를 눌러 `[x]`로 바꾼 뒤 Enter를 누르세요.

![N16 Nav와 N16 KR v8을 함께 선택한 예시](checklist.png)

[모델 목록과 파일 크기](model-list.md)를 참고하세요. 서버만 설치하면 기존 모델을 유지하며 엔진을 새로 빌드하지 않습니다.

- 전체 설치 시 USB 준비용 PC에는 42 GB 이상, 젯슨의 기본 캐시 경로 `/mnt/data/jetlink`에는 여유 공간 85 GB 이상을 권장합니다. 실제 엔진 크기는 장치와 런타임에 따라 달라집니다.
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

JetPack 7.2.2(L4T 39.2.2)에서는 NVIDIA TensorRT 11.4.1.31을 준비하고 아래 명령으로 최초 서버를 설치하세요. [JetPack 7.2.2 업데이트 안내](upgrade.md#jetpack-722에서-처음-사용하기)

```bash
installer=$(mktemp) && curl -fsSL https://raw.githubusercontent.com/ssikssik/ssikssik-jetson/main/install-n16.sh -o "$installer" && sudo bash "$installer" --parked
```

젯슨이 주행 모델을 실행하는 동안 최신 ssikssik-pilot 웹 설정의 **도구 → 주행 모델 선택 → 모델 적용 안내 아래**에서 온도, GPU 사용률, 전력, 팬 속도를 확인할 수 있습니다. 서버 `0.6`부터는 USB로 연결된 콤마가 요청하면 Wi-Fi와 유선 LAN의 IPv4 주소도 표시합니다. 네트워크에 연결하지 않아도 USB로 주행 모델을 실행할 수 있습니다.

[설치 스크립트](install-n16.sh)가 [Jetlink 서버 번들](https://github.com/ssikssik/ssikssik-jetson/releases/tag/v0.11.2-ssikssik-0.9.4e)의 SHA-256과 TensorRT 사용 가능 여부를 확인한 뒤 서비스를 시작합니다. 기존 설치를 업데이트할 때는 설정과 이전 서버 버전을 보존합니다.

## 3. 설치 확인

USB 및 SSH 설치기는 아래 확인까지 자동으로 실행합니다. 직접 확인할 때는 Jetson 터미널에서 실행하세요.

```bash
/opt/jetlink/current/bin/jetlink-server --version
systemctl is-active jetlink-server
```

각각 `0.11.2-ssikssik-0.9.4e`(JetPack 7.2.2는 `0.11.2-ssikssik-0.9.4f`)와 `active`가 나오면 서버가 실행 중입니다. 서비스가 시작되지 않으면 `journalctl -u jetlink-server -n 40 --no-pager`로 최근 오류를 확인하세요.

## 콤마에서 신규 모델 받기

[ssikssik-pilot](https://github.com/ssikssik/ssikssik-pilot)의 자동 목록 갱신을 지원하는 버전과 호환되는 젯링크 서버가 필요합니다. 젯슨에 인터넷이 없어도 콤마가 인터넷에 연결돼 있으면 됩니다.

1. 콤마와 젯슨을 C to C로 연결하고 **Jetlink USB**를 켜세요. 주차 중 콤마가 [공개 모델 목록](models.json)을 처음 확인한 뒤 6시간마다 갱신합니다. 갱신 실패 시 마지막 정상 목록을 유지하고 5분 후 재시도합니다.
2. 콤마의 **Jetlink 모델 → 신규 모델**이나 웹 설정에서 원하는 모델을 선택하세요. 기본 43개 외에 등록된 호환 모델이 있어야 신규 그룹이 표시됩니다. 목록만 갱신될 때는 모델 파일을 받지 않습니다.
3. 젯슨에 파일이 없으면 콤마가 선택한 모델을 다운로드하고 SHA-256 확인 후 USB로 보냅니다. 젯슨에서 TensorRT 엔진을 빌드하거나 기존 엔진을 로드합니다. 준비가 끝날 때까지 정차 상태로 연결과 전원을 유지하세요.

<details>
<summary>저장소 관리자를 위한 모델 등록 방법</summary>

기존 젯링크의 일반 주행 모델 입출력과 호환되는지 먼저 확인하세요. `main`의 `models.json` 배열 끝에 아래 필드를 가진 항목을 추가합니다. 이미 배포한 항목은 유지하세요.

| 필드 | 등록값 |
|---|---|
| `jetlink` | `standard-v1`로 명시한 신규 모델만 콤마에 표시 |
| `name` | 기존 이름과 다른 표시 이름, 최대 64자 |
| `sha` | 실제 ONNX 파일의 소문자 SHA-256 전체 64자리. 첫 16자리도 기존 항목과 달라야 함 |
| `size` | ONNX 파일의 정확한 바이트 수, 최대 4 GiB |
| `export` | 선택 사항. Hugging Face의 `commaai/openpilot_driving_models`에 있는 `UUID/스텝번호` 경로. 생략하면 기존 LFS에서 해시로 검색 |

신규 항목에는 직접 다운로드 URL을 넣지 마세요. 새 N16 해시나 입력·출력 구조가 바뀐 모델은 콤마와 젯슨의 별도 호환 작업이 필요합니다. 외부 저장소에 모델이 올라와도 이 목록에 등록하기 전에는 자동으로 노출되지 않습니다.

</details>

## 4. 주행 모델 준비와 콤마 연결

1. 2~4번을 선택했다면 `모델 …개 TensorRT 준비 완료`와 마지막 `active`를 확인하세요. 서버만 설치한 경우 같은 스크립트를 다시 실행해 모델을 추가하거나 [수동 빌드](install.md#4-모델-준비와-연결-확인)를 이용하세요.
2. Jetson과 콤마를 USB-C 데이터 케이블로 연결하고 콤마에서 Jetlink USB를 켠 뒤 준비한 모델을 선택하세요.
3. Jetson에서 `lsusb -d 1209:0001`로 콤마 인식을 확인하고, 콤마에서 선택한 모델의 출력이 계속 들어오는지 확인하세요.

새 설치의 기본 설정에서는 콤마 USB 장치가 5분 동안 보이지 않으면 Jetson이 절전을 시도합니다. 이 타이머는 USB 연결 상태를 기준으로 작동합니다.

Orin Nano 8GB에서 엔진 빌드, 처리 속도, 절전 복귀는 아직 실기 검증 전입니다.

[상세 설치 가이드](install.md) · [모델 39개 처리 시간](models.md) · [설치 및 절전 시험 기록](history.md)

## 기반 프로젝트와 크레딧

[Zeph Leggett와 zoompilot/jetlink 기여자](https://github.com/zoompilot/jetlink)의 JetLink를 바탕으로 ssikssik 서버·설치·업데이트와 USB 복구를 통합합니다. 콤마 측 화면과 설정은 [ssikssik-pilot](https://github.com/ssikssik/ssikssik-pilot)에서 관리합니다. 저장소 첫 화면의 구성은 [WIP-FR](https://github.com/leehyuk1108/carrotpilot/tree/WIP-FR)을 참고했습니다.

[설치 상세](install.md) · [업데이트](upgrade.md) · [모델](models.md) · [사용·시험 기록](history.md)
