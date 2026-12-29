<a name="기존-사용자의-jetlink-서버-업데이트"></a>

# 씩씩 젯슨 · 서버 업데이트

[첫 화면](README.md) · [내 버전에서 할 일](#내-버전에서-할-일) · [수동 설치](#서버만-한-번-설치) · [문제 해결](#완료-확인과-문제-해결)

**현재 서버는 [0.11.2-ssikssik-0.9.8a](https://github.com/ssikssik/ssikssik-jetson/releases/tag/v0.11.2-ssikssik-0.9.8a)입니다.** 앞의 `0.11.2`는 기반 JetLink 버전이고 마지막 `0.9.8a`가 씩씩 젯슨의 버전입니다. 콤마의 [main](https://github.com/ssikssik/ssikssik-pilot/blob/main/openpilot/jetlink_update.py)과 [ssikssik-rust](https://github.com/ssikssik/ssikssik-pilot/blob/ssikssik-rust/rust/crates/ssikssik/src/jetson_version.rs)가 같은 버전을 보냅니다.

기존 모델 파일, 설정과 호환 엔진은 유지합니다. 서버만 업데이트하면 JetPack, [USB 주차 절전](usb-sc7/README.md) 페어링, [NOO v8·S2b](noo-v8/README.md) 설정도 그대로입니다. 새로 절전을 켜거나 부팅 설정을 바꾸지 않습니다.

## 콤마로 자동 업데이트

1. 콤마에 최신 [씩씩파일럿](https://github.com/ssikssik/ssikssik-pilot)을 적용하고 재부팅합니다. 최신 버전으로 부팅했다면 이 단계는 건너뜁니다.
2. 콤마를 인터넷에 연결하고 젯슨과 USB 3 데이터 케이블로 연결합니다. 씩씩웹의 **설정 → 디바이스 → 젯슨**에서 **Jetlink USB**를 켭니다. 서버만 갱신할 때는 콤마가 파일을 받습니다.
3. **주차하고 시동을 끄세요.** 최신 콤마는 시동을 켠 채 P단에 완전히 정차하고 주행 보조를 해제한 상태에서도 서버를 갱신할 수 있습니다. P단을 벗어나면 전송이 중단됩니다.
4. **도구 → 모델 변경**을 열고 아래쪽의 **젯슨 서버**를 확인합니다. 콤마가 파일을 검증해 USB로 보내고, 서버가 다시 시작되면서 잠시 연결이 끊어질 수 있습니다. 완료를 확인할 때까지 전원과 케이블을 유지하세요.

### 화면에서 진행 상태 읽기

![0.9.8에서 0.9.8a로 자동 업데이트 대기 중인 예시](docs/overview/update-pending.png)

**자동 업데이트 대기**일 때 화살표 오른쪽은 목표 버전입니다. **설치 확인 대기**가 표시되면 서버가 재시작한 뒤 새 버전을 알려 줄 때까지 기다리세요.

![자동 업데이트 완료 후 젯슨에서 0.9.8a를 다시 확인한 예시](docs/overview/update-done.png)

**자동 업데이트 완료** 또는 **설치 확인**과 `0.9.8a`를 확인하세요. 이 줄은 USB로 마지막에 받은 정보입니다. 아래의 **마지막 확인** 시각과 [실제로 실행 중인 모델](README.md#모델-선택과-실행-확인)도 확인하세요.

*이 페이지는 씩씩웹에 예시 버전과 시각을 넣어 만든 화면을 사용합니다. 두 시각의 차이는 실제 업데이트 소요 시간이 아닙니다.*

## 내 버전에서 할 일

버전이 화면에 안 보이면 젯슨 터미널에서 확인하세요.

```bash
/opt/jetlink/current/bin/jetlink-server --version
systemctl is-active jetlink-server
```

### JetPack 7.2.1 · TensorRT 10

왼쪽은 현재 서버 버전의 끝부분입니다. 콤마가 중간 버전을 순서대로 보내므로 직접 하나씩 받지 않아도 됩니다.

| 현재 버전 | 다음 단계 |
| --- | --- |
| `n16.1`~`n16.3` | [서버만 한 번 설치](#서버만-한-번-설치) |
| `n16.4` | `n16.5` → `0.9` → `0.9.4` → `0.9.8a` |
| `n16.5`, `0.5`~`0.8` | `0.9` → `0.9.4` → `0.9.8a` |
| `0.10.4` 기반 `0.9`~`0.9.3` 계열 | `0.9.4` → `0.9.8a` |
| `0.11.2` 기반 `0.9.3a`, `0.9.4`~`0.9.8` 계열 | `0.9.8a` |
| `0.9.8a` | 서버와 모델 연결 확인 |

구형 수신기용 `0.9.4`의 전체 버전은 `0.10.4-ssikssik-0.9.4`입니다. 이 단계를 거치면 `0.11.2`로 시작하는 새 버전을 받을 수 있습니다.

### JetPack 7.2.2 · TensorRT 11

서버가 TensorRT 11 사용을 알리고 현재 버전이 `0.9.4c` 이상, `0.9.8a` 미만이면 콤마가 **TensorRT 11용 0.9.8a**를 바로 보냅니다. 서버가 없거나 **수동 업데이트 필요**가 보이면 [서버만 한 번 설치](#서버만-한-번-설치)하세요.

<details>
<summary>릴리스 설명에 0.9.8이 보이거나 시험판 0.9.9를 설치한 경우</summary>

릴리스 본문에 적힌 일반 업데이트 대상 `0.9.8`은 시험판 공개 당시의 기준입니다. 이후 [일반 배포 대상을 0.9.8a로 변경](https://github.com/ssikssik/ssikssik-jetson/commit/2b7f2c5ca7878f8117821d6d89b5a8da4b00ef8b)했습니다. S2b 사용은 별도 선택입니다.

예전에 `0.11.2-ssikssik-0.9.9` 시험판을 설치한 경우 콤마는 **상위 버전 설치됨**으로 표시하며 자동으로 낮추지 않습니다. 이 시험판에서 `0.9.8a`로 바꿀 때만 [S2b 설치 절차](noo-v8/README.md#s2b-실험-옵션)의 `--s2b` 옵션으로 전환할 수 있습니다.

</details>

## 서버만 한 번 설치

주차하고 시동을 끈 뒤 [최신 설치 파일](https://github.com/ssikssik/ssikssik-jetson/archive/refs/heads/main.zip)을 사용하세요. 아래 방법 중 하나를 고릅니다.

- **PC에서 SSH 접속 가능** · [Windows](README.md#windows-ssh) 또는 [macOS](README.md#macos-ssh)에서 접속하고 **1번 서버만**을 고르세요. 젯슨에서 GitHub 접속이 가능해야 합니다.
- **인터넷이 되는 젯슨에서 직접 설치** · [젯슨 터미널 명령](install.md#n16-서버-한-줄-설치)을 실행하세요.
- **젯슨에 인터넷이 없는 경우** · [Windows USB](install.md#windows-usb) 또는 [macOS USB](install.md#macos-usb) 안내에 따라 PC에서 `--prepare --models server`를 실행하세요. 매번 최신 정식판을 확인합니다. `SHA-256 확인 완료`가 나오면 `--parked`로 오프라인 설치합니다. [USB 메모리로 파일 세 개를 옮기는 방법](install.md#usb-메모리로-설치)도 있습니다.

설치 후 콤마와 젯슨을 다시 연결하고 기존 모델 선택을 확인하세요. 다른 배포판에서 처음 전환한다면 [지원 환경](README.md#1-설치-준비)을 먼저 확인하세요. 다른 배포판과의 설정·엔진 호환성은 확인되지 않았습니다.

## 완료 확인과 문제 해결

[버전 확인 명령](#내-버전에서-할-일)의 정상 출력은 아래와 같습니다.

```text
0.11.2-ssikssik-0.9.8a
active
```

- **버전 확인 대기**가 계속되면 Jetlink USB가 켜졌는지, 두 기기가 연결됐는지, 마지막 확인 시각이 바뀌는지 봅니다. [USB 장치 인식과 속도 확인](install.md#4-모델-준비와-연결-확인)
- **같은 버전에서 멈춘 경우** 콤마의 인터넷 연결과 주차 상태를 확인합니다. 같은 버전의 전송을 다시 시도하기까지 최대 30분간 대기할 수 있습니다. 파일을 보내거나 설치하는 중에는 케이블을 뽑지 마세요.
- **인증서 오류**가 나면 젯슨에서 `date -u`로 시간을 확인합니다. **저장 공간**은 `df -h /opt/jetlink /tmp`로 확인합니다.
- **서비스가 시작되지 않는 경우** 아래 기록을 확인합니다. 기존 서버에서 전환에 실패하면 설치기가 복구를 시도합니다. 실패가 반복되면 [서버만 수동으로 설치](#서버만-한-번-설치)하세요.

```bash
sudo journalctl -u ssikssik-jetlink-update.service -n 50 --no-pager
sudo journalctl -u jetlink-server.service -n 50 --no-pager
```

## JetPack 7.2.2에서 처음 사용하기

이미 JetPack 7.2.2를 설치했다면 `nvidia-l4t-core`가 `39.2.2-…`이고 TensorRT가 `11.4.1.31`인지 확인합니다. [설치기](install.md#3-jetlink와-tensorrt-설치)는 이름이 `-trt11.tar.gz`로 끝나는 파일을 씁니다. 이후 콤마가 호환 서버를 USB로 보냅니다. 모델 엔진과 NOO v8 검증 기록은 TensorRT 11용으로 다시 준비해야 합니다.

## 콤마 버튼으로 JetPack 7.2.2 올리기 (시험 기능)

![Rust 씩씩웹에서 젯슨 서버 0.9.8a 업데이트는 완료됐지만 JetPack은 7.2.1로 남아 있는 예시](docs/overview/jetpack.png)

**서버만 갱신할 때는 JetPack 버튼을 누를 필요가 없습니다.** 위 화면에서 서버는 이미 `0.9.8a`입니다. 아래 **7.2.2로 업데이트** 버튼은 젯슨의 운영체제와 TensorRT를 바꿉니다.

> **실제 젯슨의 펌웨어 갱신과 재부팅은 검증 전입니다.** 콤마에서 이전 버전으로 되돌릴 수 없고, 부팅에 실패하면 PC로 재설치해야 할 수 있습니다. 보드 제조사의 지원 여부와 복구 방법을 먼저 확인하세요.

<details>
<summary>JetPack도 변경할 때 확인할 사항</summary>

1. JetPack 7.2.1과 서버 `0.9.8a`가 있는 젯슨, 최신 `ssikssik-rust` 콤마를 준비합니다. 젯슨에 10 GB 이상 여유 공간을 확보하고 P단에 정차하세요. 젯슨 전원과 USB 연결을 끝까지 유지합니다.
2. 씩씩웹의 **도구 → 모델 변경 → JetPack**에서 **7.2.2로 업데이트**를 선택하고 확인 화면을 읽습니다. 젯슨의 인터넷을 먼저 사용하고, 필요하면 콤마가 대신 받아 USB로 보냅니다. 콤마 LTE를 사용할 때는 예상 용량을 보고 별도로 승인합니다.
3. 젯슨이 패키지를 설치하고 재부팅한 뒤 같은 서버 버전의 TensorRT 11용 파일로 전환합니다. 이어서 모델 엔진을 다시 준비합니다. 진행 기록은 `journalctl -u ssikssik-jetpack --no-pager`로 확인합니다.
4. TensorRT 11 엔진을 불러온 뒤 다음 서버 시작 때 사용하지 않는 TensorRT 10 패키지 정리를 시도합니다. 다른 프로그램이 사용 중이면 남겨 둡니다. `journalctl -u ssikssik-trt-clean --no-pager`에서 결과를 확인하세요.

</details>

## 부팅할 때 전력 모드 적용이 실패하는 경우

부팅 기록에 `Golden image context is already created`와 전력 모드 적용 실패가 함께 나타나는 기기만 해당합니다. JetLink가 GPU를 먼저 초기화하면 생길 수 있습니다. 신규 설치기는 `nvpmodel.service`가 끝난 뒤 JetLink를 시작합니다.

<details>
<summary>기존 설치에서 부팅 순서만 수정하고 확인하기</summary>

주차 후 시동을 끄고 젯슨의 최신 설치 파일 폴더에서 실행합니다. 전력 모드 번호와 클럭은 유지하고 서버 재설치와 모델 재빌드는 건너뜁니다.

```bash
sudo bash install-n16.sh --parked --power-order-only
```

젯슨만 재부팅한 뒤 아래 명령으로 `Result=success`와 서비스 시작 순서를 확인합니다.

```bash
systemctl show nvpmodel.service -p Result
systemctl is-active jetlink-server.service
journalctl -b -o short-monotonic -u nvpmodel.service -u jetlink-server.service --no-pager
```

설정은 `jetlink-server.service.d/30-ssikssik-nvpmodel.conf`에 저장됩니다. 콤마의 서버 자동 업데이트만으로는 기존 부팅 순서가 바뀌지 않습니다.

</details>

[처음으로](README.md) · [설치 환경](install.md) · [NOO v8과 S2b](noo-v8/README.md)
