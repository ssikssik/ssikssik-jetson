# 기존 사용자의 Jetlink 서버 업데이트

**JetPack 7.2.1의 정식 서버는 0.9.4c**입니다. 전체 버전은 [0.11.2-ssikssik-0.9.4c](https://github.com/ssikssik/ssikssik-jetson/releases/tag/v0.11.2-ssikssik-0.9.4c)이며, 최신 ssikssik-pilot의 main과 ssikssik-rust가 같은 버전을 자동 업데이트 대상으로 사용합니다. 구형 수신기에는 중간 버전을 먼저 보낸 뒤 최종 버전을 설치합니다.

기존과 동일하게 페어링된 EV4의 [USB 주차 절전](usb-sc7/README.md)을 지원합니다. 기존 USB 방식으로 설정한 젯슨은 서버를 업데이트해도 페어링과 절전 서비스를 유지합니다. 새 기기는 별도 설정이 필요합니다. 일반 업데이트만으로는 자동 절전이 켜지지 않으며 부팅 설정도 바뀌지 않습니다. 절전 및 문 열림 복귀는 와이파이 없이 동작합니다. 업데이트 파일을 받을 때는 콤마에 인터넷 연결이 필요합니다.

**이미 ssikssik 서버를 쓰고 있다면 젯슨 SSD를 초기화하거나 JetPack을 다시 설치할 필요가 없습니다.** 기존 설정과 모델은 유지하며 호환되는 TensorRT 엔진은 그대로 사용합니다.

## JetPack 7.2.2에서 처음 사용하기

JetPack 7.2.2(L4T 39.2.2)와 NVIDIA TensorRT 11.4.1.31을 설치한 젯슨은 [0.9.4d 서버](https://github.com/ssikssik/ssikssik-jetson/releases/tag/v0.11.2-ssikssik-0.9.4d)를 사용합니다. 정차 상태에서 [젯슨 터미널 설치](README.md#jetson-터미널에서-서버만-직접-설치)를 한 번 실행하세요. 이후 호환되는 새 서버가 나오면 최신 콤마가 TensorRT 11용 번들을 USB로 보냅니다. JetPack 운영체제는 NVIDIA 또는 보드 제조사 절차로 설치합니다.

NOO v8을 켜면 TensorRT 11용 엔진을 새로 만들고 추론 검사를 진행합니다. 자세한 조건은 [NOO v8 안내](noo-v8/README.md)를 확인하세요.

## 내 버전에서 할 일

SSH 또는 USB 시리얼로 접속한 **젯슨 터미널**에서 확인하세요.

```bash
/opt/jetlink/current/bin/jetlink-server --version
systemctl is-active jetlink-server
```

| 서버 버전 끝부분 | 최신 콤마에서의 업데이트 경로 |
| --- | --- |
| `n16.1`~`n16.3` | 자동 수신 미지원. [서버만 한 번 설치](#서버만-한-번-설치)합니다. |
| `n16.4` | `n16.5 → 0.9 → 0.9.2 → 0.9.4 → 0.9.4c` |
| `n16.5`, `0.5`~`0.8` | `0.9 → 0.9.2 → 0.9.4 → 0.9.4c` |
| `0.9`, `0.9.1` | `0.9.2 → 0.9.4 → 0.9.4c` |
| `0.10.4-ssikssik-0.9.2`~`0.9.3` 계열 | `0.9.4 → 0.9.4c` |
| `0.11.2-ssikssik-0.9.3a` | `0.9.4c` |
| `0.9.4`, `0.9.4a`, `0.9.4b` | `0.9.4c` |
| `0.9.4c` | 현재 정식 버전. 서비스와 실제 모델 연결을 확인합니다. |

`0.9.4`는 구형 수신기가 읽을 수 있는 `0.10.4-ssikssik` 접두사를 사용합니다. 최종 `0.9.4c`는 `0.11.2-ssikssik` 접두사입니다. 콤마가 이 전환을 순서대로 처리하므로 중간 버전을 직접 고를 필요가 없습니다.

전체 버전의 앞부분은 기반 JetLink 버전이고, `0.9.4c`는 ssikssik 자체 버전입니다. 끝의 소문자는 소규모 수정 순서를 나타냅니다. N16 KR v8 같은 모델 이름과는 별개입니다.

서버 0.9.4c는 기존 V3 모델을 그대로 지원합니다. [Springbok NOO v8](noo-v8/README.md)은 기본으로 꺼져 있습니다. 젯슨 모델이 Springbok이고 NOO v8을 켠 경우에만 젯슨이 통합 모델 r2를 준비합니다. 기존 0.9에서 NOO v8을 사용했던 경우에도 새 모델을 약 802 MiB 내려받고 엔진을 다시 만듭니다. 젯슨의 데이터 파티션에 여유 공간 12 GiB 이상이 필요합니다. 젯슨에서 기본 TensorRT로 120초 추론 시험에 통과하면 기존 보조 서비스의 자동 시작을 해제합니다. 설치나 검증에 실패하면 옵션이 꺼지고 기존 V3로 돌아갑니다. 젯슨의 인터넷과 저장 공간을 확인한 뒤 다시 켜세요.

파일이 없거나 다른 배포판을 사용한다면 [설치 환경과 지원 기기](README.md#1-설치-준비)를 먼저 확인하세요. 다른 배포판의 설정과 엔진 호환성은 확인되지 않았습니다.

## 부팅할 때 전력 모드 적용이 실패하는 경우

서버가 먼저 GPU를 초기화하면 NVIDIA 전력 모드 설정이 실패할 수 있습니다. 최신 설치기는 부팅 시 `nvpmodel.service`가 끝난 다음 Jetlink를 시작합니다. 전력 모드 번호와 클럭 설정은 바꾸지 않습니다.

기존 설치에서 `journalctl -b -u nvpmodel.service`에 `Golden image context is already created`와 적용 실패가 함께 나타나면, 주차하고 시동을 끈 상태로 젯슨에서 아래 명령을 실행하세요. 최신 설치 파일을 푼 폴더에서 실행합니다. 기존 서버를 다시 설치하거나 모델을 재빌드하지 않습니다.

```bash
sudo bash install-n16.sh --parked --power-order-only
```

설정 성공 후 젯슨만 재부팅하고 아래 명령으로 확인하세요.

```bash
systemctl show nvpmodel.service -p Result
systemctl is-active jetlink-server.service
journalctl -b -o short-monotonic -u nvpmodel.service -u jetlink-server.service --no-pager
```

`nvpmodel` 결과가 `success`이고 전력 설정 완료 뒤에 Jetlink가 시작되는지 확인하세요. 이 설정은 `jetlink-server.service.d/30-ssikssik-nvpmodel.conf` 한 파일에 저장됩니다. 서버가 제공하는 자동 업데이트만으로는 기존 설치의 부팅 순서가 바뀌지 않습니다.

## 콤마로 자동 업데이트

1. 주차하고 시동을 끕니다. 콤마에 0.9.4c 전송을 지원하는 [ssikssik-pilot](https://github.com/ssikssik/ssikssik-pilot)의 최신 `main` 또는 `ssikssik-rust`를 적용하고 재부팅합니다. 이미 최신 버전으로 부팅했다면 이 단계는 건너뜁니다.
2. 콤마의 **Jetlink USB**를 켜고 콤마와 젯슨 사이의 C to C 데이터 케이블을 유지합니다. 콤마는 인터넷에 연결하고 젯슨 시계가 맞는지 확인합니다. 서버만 갱신할 때는 콤마를 통해 설치 정보와 체크섬을 확인합니다. NOO v8 통합 모델을 받을 때는 젯슨에도 인터넷 연결이 필요합니다.
3. **시동을 끈 상태로** 두 기기의 전원과 연결을 유지합니다. 최신 콤마 소프트웨어는 시동을 켠 채 P단에 완전히 정차하고 주행 보조를 해제한 상태에서도 서버를 업데이트합니다. 2026년 12월 23일 이전 소프트웨어는 시동 OFF에서만 진행합니다.
4. 콤마가 필요한 파일을 받아 검증한 뒤 USB로 전송합니다. 중간 버전과 최종 버전이 설치될 때 서버가 재시작되며 연결이 잠시 끊깁니다. 위 표의 경로가 끝나고 서버의 실제 버전이 `0.9.4c`로 확인될 때까지 전원과 연결을 유지하세요.

터미널을 사용하는 경우, 이미 ssikssik-pilot의 `main`을 쓰고 있고 로컬 변경이 없을 때만 **콤마에서** 다음 명령으로 첫 단계의 소스를 갱신할 수 있습니다. 완료 후 콤마를 재부팅하세요.

```bash
cd /data/openpilot && git pull --ff-only
```

## 서버만 한 번 설치

주차하고 시동을 끈 뒤 아래에서 한 가지 방법을 선택하세요. 이전에 받은 설치 파일 대신 [최신 설치 파일](https://github.com/ssikssik/ssikssik-jetson/archive/refs/heads/main.zip)을 사용하세요.

| 연결 환경 | Windows | Mac |
|---|---|---|
| 젯슨에 인터넷이 없음 | [USB 설치](README.md#windows-usb) | [USB 설치](README.md#macos-usb) |
| 젯슨에서 GitHub 접속 가능 | [SSH 설치](README.md#windows-ssh) | [SSH 설치](README.md#macos-ssh) |

- **USB**는 인터넷이 되는 컴퓨터에서 준비할 때 **1번 서버만 설치**를 고릅니다. 이전에 준비한 파일이 있어도 `--prepare`부터 다시 진행하세요. 설치할 때는 컴퓨터와 젯슨을 직접 연결하고, 완료 후 젯슨을 콤마에 다시 연결합니다.
- **SSH**는 젯슨 로그인과 관리자 인증 후 **1번 서버만 설치**를 고릅니다. 젯슨 터미널을 직접 사용할 수 있다면 [서버 설치 명령](README.md#jetson-터미널에서-서버만-직접-설치)으로도 가능합니다.

콤마도 최신 ssikssik-pilot `main` 또는 `ssikssik-rust`로 업데이트하고 재부팅한 뒤 **Jetlink USB**와 기존 모델 선택을 확인하세요.

## 완료 확인과 문제 해결

맨 위의 두 명령을 젯슨에서 다시 실행하세요. 이번 업데이트의 정상 결과는 다음과 같습니다.

```text
0.11.2-ssikssik-0.9.4c
active
```

이 결과는 설치된 버전과 서비스 상태를 보여 줍니다. 콤마에서 기존 모델 선택과 젯링크 연결 상태도 따로 확인하세요.

- **버전이 그대로이거나 중간에 멈춘 경우** 콤마의 서버 업데이트 목표가 0.9.4c인지 확인하세요. 이전 버전의 콤마 소프트웨어는 0.8 또는 0.9를 최신으로 표시할 수 있습니다. 콤마 인터넷, Jetlink USB, 시동 OFF 또는 P단 정차 상태도 확인하세요. 같은 버전의 전송을 시도하면 30분 동안 재시도가 제한됩니다. 30분이 지난 뒤 주차한 상태에서 다시 확인하세요. 전송이나 설치 중에는 케이블과 전원을 분리하지 마세요.
- **인증서 오류가 나는 경우** 젯슨에서 `date -u`로 UTC 시각을 확인하세요. 저장 공간은 `df -h /opt/jetlink /tmp`로 확인할 수 있습니다.
- **서비스가 시작되지 않는 경우** 설치기가 이전 서버로 복구를 시도합니다. 아래 명령으로 젯슨의 설치 기록과 서버 오류를 확인하고, 자동 전환이 계속 실패하면 [서버만 한 번 설치](#서버만-한-번-설치)하세요.

```bash
sudo journalctl -u ssikssik-jetlink-update.service -n 50 --no-pager
sudo journalctl -u jetlink-server.service -n 50 --no-pager
```
