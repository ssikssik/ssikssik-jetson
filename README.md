<a name="ssikssik-jetson--씩씩-젯슨"></a>

# 씩씩 젯슨 · JetLink V3

![별이 뜬 동해안에서 등대와 항구의 불빛을 따라 해안 도로를 달리는 흰 차](docs/overview/lighthouse.webp)

**ssikssik-jetson**은 [씩씩파일럿](https://github.com/ssikssik/ssikssik-pilot)의 젯슨용 서버와 설치 도구입니다. 콤마가 USB로 카메라 입력을 보내면 젯슨이 주행 모델을 실행하고 결과를 돌려줍니다.

[처음 설치](#1-설치-준비) · [업데이트](upgrade.md) · [모델 43개](model-list.md) · [USB 연결](#4-주행-모델-준비와-콤마-연결) · [배포본](https://github.com/ssikssik/ssikssik-jetson/releases/tag/v0.11.2-ssikssik-0.9.8a)

> **설치와 모델 변경은 주차 후 진행하세요.** 서버가 재시작되는 동안 전원과 케이블을 유지하세요. 주행 중에는 운전자가 항상 직접 조향·제동할 수 있어야 합니다.

<a name="콤마-업데이트로-젯슨-서버도-갱신하기"></a>

## 이미 젯슨을 쓰고 있다면

[현재 서버 0.9.8a](https://github.com/ssikssik/ssikssik-jetson/releases/tag/v0.11.2-ssikssik-0.9.8a)는 JetPack 7.2.1과 7.2.2에서 사용합니다. 기존 서버만 업데이트할 때는 SSD와 JetPack을 그대로 두세요. 모델 파일과 설정도 유지됩니다.

**씩씩웹 → 도구 → 모델 변경**을 열고 아래쪽의 **젯슨 서버**를 확인하세요. 왼쪽이 현재 버전, 화살표 오른쪽이 업데이트할 버전입니다.

![젯슨 서버 0.9.8에서 0.9.8a로 자동 업데이트를 기다리는 화면](docs/overview/update-pending.png)

- **자동 업데이트 대기**가 보이면 콤마를 인터넷에 연결하고 Jetlink USB를 켠 채로 주차하세요. [내 버전에서 할 일](upgrade.md#내-버전에서-할-일)
- **이미 0.9.8a를 사용 중이라면** [모델을 선택하고 실행 상태를 확인](#4-주행-모델-준비와-콤마-연결)하세요. 모델을 추가할 때마다 서버를 다시 설치할 필요는 없습니다.

*이 안내의 화면은 설치기와 씩씩웹에 예시 데이터를 넣어 만든 미리보기입니다. 시간과 장치 수치는 실제 측정값이 아닙니다.*

<a name="처음-오셨다면"></a>

## 1. 설치 준비

대상은 **Jetson Orin NX 8GB·16GB와 Orin Nano 8GB**입니다. Nano 4GB는 설치 대상에서 제외됩니다. Nano 8GB의 엔진 빌드, 처리 속도와 절전 복귀는 실기 검증 전입니다.

| 젯슨에 설치된 OS | 필요한 TensorRT |
| --- | --- |
| JetPack 7.2.1 · R39.2.1 | 10.16.2.10 |
| JetPack 7.2.2 · R39.2.2 | 11.4.1.31 |

[보드별 OS 준비와 버전 확인](install.md) 후 젯슨에서 `sudo`를 쓸 수 있는 계정을 준비하세요. 서버 설치기는 현재 OS에 맞는 파일을 고릅니다. JetPack 자체를 바꾸는 절차는 [별도 안내](upgrade.md#jetpack-722에서-처음-사용하기)를 확인하세요.

## 2. 설치 방법 선택

SSH와 젯슨 터미널 설치에는 젯슨의 인터넷 연결이 필요합니다.

| 현재 환경 | 설치 방법 |
| --- | --- |
| PC에서 원격 설치 | [Windows SSH](#windows-ssh) · [macOS SSH](#macos-ssh) |
| 젯슨에서 실행 | [터미널에서 서버만 설치](#젯슨-터미널에서-서버만-설치) |
| 젯슨에 인터넷 없음 | [USB 케이블](#젯슨에-인터넷이-없을-때) · [USB 메모리](install.md#usb-메모리로-설치) |

### SSH 온라인 설치

[저장소 ZIP](https://github.com/ssikssik/ssikssik-jetson/archive/refs/heads/main.zip)을 풀고 그 폴더에서 실행합니다. `user@192.168.1.100`을 내 젯슨 계정과 IP로 바꾸세요. 젯슨에서 GitHub와 선택한 모델의 배포 사이트에 접속할 수 있어야 합니다.

#### Windows SSH

OpenSSH 클라이언트가 있는 PowerShell에서 실행하세요. [포트와 연결 설정](install.md#windows)

```powershell
.\install-n16.ps1 -Jetson 'user@192.168.1.100' -Parked
```

#### macOS SSH

터미널에서 [SSH 설치기](install-ssh.sh)를 실행하세요.

```bash
bash install-ssh.sh --parked user@192.168.1.100
```

### 설치할 모델 선택

SSH로 로그인하면 설치 메뉴가 열립니다. **기존 서버만 갱신하려면 1번**을 고르세요. 모델은 나중에 콤마에서도 추가할 수 있습니다.

| 번호 | 설치 항목 | 모델 용량 |
| :---: | --- | ---: |
| 1 | 서버만 | 0 GB |
| 2 | N16 4개 | 3.26 GB |
| 3 | 전체 43개 | 40.99 GB |
| 4 | 직접 선택 | 선택한 만큼 |

![설치 메뉴 4번에서 N16 Nav와 N16 KR v8을 체크한 화면. 43개 중 2개, 합계 1.63 GB](checklist.png)

**4번 직접 선택**에서는 ↑·↓로 이동하고 Space로 체크한 뒤 Enter로 확정합니다. A는 전체 선택·해제, Q는 취소입니다. 위 예시처럼 두 개만 골라도 됩니다.

<a name="ssd-여유-공간과-tensorrt-엔진-관리"></a>

[모델별 번호와 용량](model-list.md) · [SSD 여유 공간과 엔진 관리](model-list.md#ssd-여유-공간과-tensorrt-엔진-관리) · [39개 모델의 이전 측정 기록](models.md)

<a name="jetson-터미널에서-서버만-직접-설치"></a>

### 젯슨 터미널에서 서버만 설치

젯슨이 인터넷에 연결돼 있다면 [설치 파일](https://raw.githubusercontent.com/ssikssik/ssikssik-jetson/main/install-n16.sh)을 내려받은 폴더에서 실행하세요.

```bash
sudo bash install-n16.sh --parked
```

<a name="windows-usb"></a>
<a name="macos-usb"></a>

<a name="c-to-c-오프라인-설치"></a>

### 젯슨에 인터넷이 없을 때

**PC에서 미리 받아 두면 젯슨과 PC 모두 인터넷 없이 설치할 수 있습니다.** [Windows USB](install.md#windows-usb) 또는 [macOS USB](install.md#macos-usb) 안내를 따라 진행하세요.

1. 처음에는 [최신 ZIP](https://github.com/ssikssik/ssikssik-jetson/archive/refs/heads/main.zip)을 풀어 주세요. 이전 USB 설치기를 쓰고 있다면 이번에 한 번 교체하세요.
2. 인터넷이 되는 PC에서 `--prepare --models server`를 실행합니다. 매번 [최신 정식판](https://github.com/ssikssik/ssikssik-jetson/releases/latest)을 확인해 젯슨 설치기와 두 JetPack용 서버를 준비합니다. 이미 받은 파일은 SHA-256이 같으면 재사용합니다.
3. 주차 후 PC와 젯슨을 USB 데이터 케이블로 연결하고 `--parked`를 실행합니다. 인터넷을 조회하지 않고 젯슨의 JetPack에 맞는 서버 한 개만 전송합니다.

[모델까지 함께 준비하기](install.md#오프라인으로-서버-설치) · [USB 콘솔이 없을 때 메모리로 옮기기](install.md#usb-메모리로-설치)

## 3. 설치 확인

젯슨 터미널에서 아래 명령을 차례로 실행하세요.

```bash
/opt/jetlink/current/bin/jetlink-server --version
systemctl is-active jetlink-server
```

준비한 서버 버전(예시 `0.11.2-ssikssik-0.9.8a`)과 `active`가 나오면 서버가 실행 중입니다. SSH나 USB로 모델까지 설치했다면 `모델 …개 TensorRT 준비 완료`도 확인하세요. [버전이 그대로이거나 서비스가 시작되지 않을 때](upgrade.md#완료-확인과-문제-해결)

<a name="콤마와-젯슨은-이렇게-연결합니다"></a>

## 4. 주행 모델 준비와 콤마 연결

### USB 연결

1. 젯슨과 콤마를 USB 3 데이터 케이블로 연결하세요. 젯슨은 호스트, 콤마는 USB 장치입니다. 연결 속도가 **5 Gbps**(SuperSpeed)인지 확인하세요.
2. 콤마와 휴대폰을 신뢰할 수 있는 같은 네트워크에 연결하고 `http://콤마-IP:7000`을 엽니다. `콤마-IP` 자리에 콤마의 IP 주소를 넣으세요.
3. **설정 → 디바이스 → 젯슨**에서 **Jetlink USB**를 켜세요. 콤마 4 본체에서는 **설정 → device → Jetlink**에서 엽니다.

![Jetlink USB는 켜져 있고 젯슨 Wi-Fi 공유는 꺼져 있는 씩씩웹 설정](docs/overview/jetlink-usb.png)

**젯슨 Wi-Fi 공유는 선택 사항**입니다. 이미 준비된 모델은 인터넷 없이 USB로 실행할 수 있습니다. 공유를 승인하면 콤마가 연결된 Wi-Fi의 비밀번호를 젯슨에 전달하므로 기기 식별값을 먼저 확인하세요.

### 모델 선택과 실행 확인

**도구 → 모델 변경 → 젯슨 모델 → 변경**에서 모델을 고릅니다. 아래 예시는 Springbok을 선택하고 같은 이름이 **Jetlink 호스트 실행 중**에 표시된 상태입니다.

![젯슨 모델에서 Springbok을 선택하고 실행 중인 모델도 Springbok인 화면](docs/overview/model-choice.png)

같은 창 아래에서 **연결됨**과 서버 버전을 확인하세요. 최신 상태가 들어오면 온도, GPU 사용률, 전력과 팬 속도도 표시됩니다. **호스트 IP**는 젯슨의 주소입니다.

![젯슨 서버 0.9.8a 자동 업데이트 완료와 Springbok 연결 상태, 온도와 전력을 보여 주는 예시](docs/overview/server-status.png)

[USB 속도와 모델 출력 확인](install.md#4-모델-준비와-연결-확인) · [씩씩파일럿 브랜치 비교](https://github.com/ssikssik/ssikssik-pilot/blob/main/docs/branches.md)

### 콤마에서 신규 모델 받기

콤마가 주차 중 [모델 목록](models.json)을 확인합니다. 기본 목록 밖에 호환 모델이 추가되면 **신규 모델** 그룹이 나타납니다. 목록은 6시간마다 갱신하며, 실패하면 마지막 정상 목록을 유지하고 5분 뒤 다시 확인합니다.

젯슨에 없는 모델을 고르면 콤마가 원본 파일을 내려받고 SHA-256을 검사해 USB로 보냅니다. 젯슨이 TensorRT 엔진을 만들거나 호환 엔진을 불러올 때까지 주차 상태로 연결을 유지하세요. [모델 추가와 등록 기준](model-list.md#신규-모델-등록)

## 선택 기능

- [Springbok NOO v8과 S2b](noo-v8/README.md)는 기본 꺼짐입니다. 호환 Orin NX와 별도 검증이 필요합니다. S2b는 원본 모델도 직접 준비해야 합니다.
- [USB 주차 절전 SC7](usb-sc7/README.md)은 지정된 Orin NX 보드와 페어링이 필요합니다. 새 설치에서 USB 장치가 사라진 뒤 5분이 지나면 절전을 시도하는 기본 타이머와 구분하세요.
- [USB-C 복귀 도구](usb-recovery/README.md)와 [AX210 부팅 순서](ax210-boot/README.md)는 해당 보드에서 같은 문제가 확인된 경우에만 검토하세요.

## 기반 프로젝트와 크레딧

[Zeph Leggett와 zoompilot/jetlink 기여자](https://github.com/zoompilot/jetlink)가 개발한 JetLink를 바탕으로 ssikssik 서버와 설치·업데이트·USB 복구 도구를 제공합니다. 콤마 화면과 설정은 [ssikssik-pilot](https://github.com/ssikssik/ssikssik-pilot)에서 관리합니다. 첫 화면 구성은 [WIP-FR](https://github.com/leehyuk1108/carrotpilot/tree/WIP-FR)을 참고했습니다.

[설치 상세](install.md) · [업데이트](upgrade.md) · [모델 목록](model-list.md) · [시험 기록](history.md) · [버전별 배포 기록](https://github.com/ssikssik/ssikssik-jetson/releases)
