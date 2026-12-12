# ssikssik Jetson · N16 Jetlink 서버 설치

**Jetson Orin NX 8GB·16GB와 Orin Nano 8GB**에서 같은 명령으로 Jetlink 서버를 설치하거나 업데이트할 수 있습니다.

## 1. 설치 준비

- Jetson에 **JetPack 7.2.1 (Jetson Linux R39.2.1)**과 **TensorRT 런타임**을 준비합니다. 처음 설치한다면 [보드별 JetPack 준비](install.md#1-보드별-jetpack-준비)와 [TensorRT 패키지 설치](install.md#런타임-준비와-수동-설치)를 먼저 확인하세요.
- Jetson에서 인터넷에 연결하고 `curl`과 `sudo`를 사용할 수 있는지 확인하세요.
- 설치 중 Jetlink 서비스가 재시작됩니다. 차량에 연결된 경우 정차한 뒤 실행하세요.

## 2. 한 줄 설치

### Windows PowerShell에서 SSH로 설치

정차한 상태에서 `user@192.168.1.100`을 젯슨 계정과 IP 주소로 바꿔 실행하세요. Windows에 OpenSSH 클라이언트가 필요합니다.

```powershell
$file = Join-Path $env:TEMP ('ssikssik-' + [guid]::NewGuid() + '.ps1'); try { Invoke-WebRequest -UseBasicParsing -ErrorAction Stop https://raw.githubusercontent.com/ssikssik/ssikssik-jetson/main/install-n16.ps1 -OutFile $file; & $file -Jetson 'user@192.168.1.100' -Parked } finally { Remove-Item -LiteralPath $file -ErrorAction SilentlyContinue }
```

[Windows 설치 방법](install.md#windows) · [PowerShell 스크립트](install-n16.ps1)

### Jetson 터미널에서 직접 설치

```bash
installer=$(mktemp) && curl -fsSL https://raw.githubusercontent.com/ssikssik/ssikssik-jetson/main/install-n16.sh -o "$installer" && sudo bash "$installer" --parked
```

[설치 스크립트](install-n16.sh)가 [N16 서버 번들](https://github.com/ssikssik/ssikssik-jetson/releases/tag/v0.10.4-ssikssik-n16.2)을 내려받아 SHA-256과 TensorRT 사용 가능 여부를 확인한 뒤 서비스를 시작합니다. 기존 설치를 업데이트할 때는 설정과 이전 서버 버전을 보존합니다.

## 3. 설치 확인

Windows 설치기는 아래 확인까지 자동으로 실행합니다. 직접 확인할 때는 Jetson 터미널에서 실행하세요.

```bash
/opt/jetlink/current/bin/jetlink-server --version
systemctl is-active jetlink-server
```

각각 `0.10.4-ssikssik-n16.2`와 `active`가 나오면 서버가 실행 중입니다. 서비스가 시작되지 않으면 `journalctl -u jetlink-server -n 40 --no-pager`로 최근 오류를 확인하세요.

## 4. 주행 모델 준비와 콤마 연결

1. **모델 파일과 TensorRT 엔진은 별도로 준비합니다.** [모델 준비와 연결 확인](install.md#4-모델-준비와-연결-확인)에 따라 Jetson에서 사용할 모델의 엔진을 빌드하세요.
2. Jetson과 콤마를 USB-C 데이터 케이블로 연결하고 콤마에서 Jetlink USB를 켠 뒤 준비한 모델을 선택하세요.
3. Jetson에서 `lsusb -d 1209:0001`로 콤마 인식을 확인하고, 콤마에서 선택한 모델의 출력이 계속 들어오는지 확인하세요.

새 설치의 기본 설정에서는 콤마 USB 장치가 5분 동안 보이지 않으면 Jetson이 절전을 시도합니다. 이 타이머는 USB 연결 상태를 기준으로 작동합니다.

Orin Nano 8GB에서 엔진 빌드, 처리 속도, 절전 복귀는 아직 실기 검증 전입니다.

[상세 설치 가이드](install.md) · [모델 39개 처리 시간](models.md) · [설치 및 절전 시험 기록](history.md)
