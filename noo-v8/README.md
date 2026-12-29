<a name="jetlink-v3에서-springbok-noo-v8-r2-사용하기"></a>

# 씩씩 젯슨 · Springbok NOO v8

[첫 화면](../README.md) · [서버 업데이트](../upgrade.md) · [S2b 실험 옵션](#s2b-실험-옵션) · [원래대로 복구](#원래대로-복구)

**NOO v8과 S2b는 모두 기본 꺼짐입니다.** Springbok에 내비게이션 경로에 따른 보정을 요청하는 실험 기능입니다. 조향이 달라질 수 있으며 실제 도로에서의 동작은 검증 전입니다. 차량에 연결했다면 P단에 정차하고 시동을 끈 상태에서만 설정하세요.

![씩씩웹의 Springbok NOO v8과 NOO v8 S2b 실험 설정이 모두 꺼진 예시](../docs/overview/noo-options.png)

| 선택 | 필요한 준비 |
| --- | --- |
| 기본 Springbok | 두 옵션을 끄고 [일반 모델 연결](../README.md#모델-선택과-실행-확인) |
| NOO v8 r2 | 첫 번째 옵션을 켜고 [통합 모델 자동 준비](#자동-준비) |
| NOO v8 S2b | [S2b 엔진을 별도로 검증](#s2b-실험-옵션)하고 두 옵션 모두 켜기 |

이 안내는 **Orin NX와 JetLink V3 서버 0.9.8a** 기준입니다. [JetPack 7.2.1과 7.2.2](../install.md#2-첫-부팅-확인)는 각각 TensorRT 10.16.2.10과 11.4.1.31용 엔진을 씁니다. 서버 0.9.2a부터 r2는 카메라와 회전·연석 보정을 통합 ONNX 하나로 처리합니다. 별도 TensorRT 10.3 보조 서비스나 CUDA 12.6 설치는 필요 없습니다.

## 자동 준비

1. 젯슨 데이터 파티션에 **12 GiB 이상** 여유 공간을 확보합니다. 콤마와 젯슨을 인터넷에 연결하고 [Jetlink USB](../README.md#usb-연결)를 켭니다.
2. 씩씩웹의 **도구 → 모델 변경 → 젯슨 모델**에서 **Springbok**을 선택합니다. **주행 제어 → 크루즈·차간 → 씩씩 크루즈**에서 **JetLink V3 · Springbok NOO v8**을 켜고 콤마를 재시작합니다. 일반 좌우회전 안내를 전달하려면 **내비 모델 안내 명령**이 `1`이어야 합니다.
3. 젯슨이 약 802 MiB의 통합 모델을 받고 파일을 검증한 뒤 엔진을 만듭니다. 기존 0.9 서버의 검증 기록이 `2`여도 r2는 다시 검증합니다. 준비 중에는 외부 추론이 일시 중단됩니다.
4. 예열 4프레임을 제외하고 합성 입력을 **120초간 20 Hz**로 검사합니다. 프레임당 한도는 45 ms입니다. 시동을 끄고 두 기기의 전원과 USB 연결을 유지하세요. 엔진과 검증 기록이 유효하면 다음 연결부터 재사용합니다.

다운로드가 끊기면 받은 부분부터 이어받을 수 있습니다. `ssikssik-rust` 콤마는 현재 단계와 진행률을 보여 줍니다. 추론 검사 단계는 경과 시간 기준입니다.

### 요청과 실행 구분하기

![Springbok과 Parallax가 표시되지만 NOO v8은 요청됨이고 호스트는 재연결을 기다리는 예시](../docs/overview/noo-request.png)

**NOO v8 요청됨**은 옵션을 켰다는 뜻입니다. 다음 USB 연결에서 젯슨이 실제로 어떤 모델을 실행하는지 확인하세요.

![NOO v8 동작 중과 Jetlink 호스트 실행 중 문구를 함께 보여 주는 예시](../docs/overview/noo-active.png)

**NOO v8 동작 중**은 연결된 호스트의 응답을 확인한 상태입니다. 이 표시만으로 S2b까지 선택됐는지는 알 수 없습니다.

*화면은 씩씩웹에 예시 데이터를 넣어 만들었습니다. 콤마에 Springbok + Parallax 항목이 추가로 나타나면 모델 수가 [설치 메뉴의 43개](../model-list.md)보다 하나 많을 수 있습니다.*

주차 조건이 깨지면 준비가 중단될 수 있습니다. GPU 사용 중이거나 저장 공간이 부족해 준비가 보류되면 옵션이 꺼질 수 있습니다. 검증에 실패하면 일반 V3로 복귀합니다. 인터넷, 여유 공간과 서비스 기록을 확인한 뒤 다시 켜세요.

## 젯슨에서 확인하기

r2의 검증 기록은 `3`입니다. **설치된 JetPack에 해당하는 경로 하나만** 확인하세요. 검증 기록은 이전 검사의 결과이며 실시간 연결 상태는 씩씩웹에서 확인합니다.

```bash
# JetPack 7.2.1
sudo cat /opt/ssikssik-noo-v8/verified-version
```

```bash
# JetPack 7.2.2
sudo cat /opt/ssikssik-noo-v8/verified-version-trt11
```

```bash
/opt/jetlink/current/bin/jetlink-server --version
sudo journalctl -u jetlink-server.service -n 40 --no-pager
```

<details>
<summary>r2 원본 파일을 미리 복사하는 경우</summary>

인터넷에 연결할 수 없는 젯슨으로 원본 `springbock_noo_v8_r2.onnx`를 옮겨 아래 명령을 실행합니다. 같은 이름의 캐시 파일은 덮어쓰지 않습니다. 파일을 옮긴 후에도 엔진 빌드와 검증은 [자동 준비](#자동-준비) 절차를 따릅니다.

```bash
sha=0e42a00ec008efcce119cbafecf3f4924102316671b2625ca919a4bf8f5ba030
echo "$sha  springbock_noo_v8_r2.onnx" | sha256sum -c - &&
  sudo install -d -m 755 /mnt/data/jetlink/models &&
  sudo cp -n -- springbock_noo_v8_r2.onnx /mnt/data/jetlink/models/0e42a00ec008efcc.onnx
```

</details>

## S2b 실험 옵션

S2b는 카메라당 512×256 입력을 사용하는 조향 평가 모델입니다. **원본 S2b ONNX 파일을 직접 준비해야 합니다.** 서버 업데이트만으로는 S2b가 켜지지 않습니다.

1. [서버를 0.9.8a로 갱신](../upgrade.md)합니다. 이전 `0.11.2-ssikssik-0.9.9` 시험판에서 전환할 때는 젯슨에서 최신 설치기와 `sudo bash install-n16.sh --parked --s2b`를 사용합니다.
2. S2b 원본을 젯슨에 복사합니다. 아래의 `/path/to/`를 실제 파일이 있는 경로로 바꾸고, 주차 후 시동을 끈 상태에서 실행합니다.

```bash
sudo env TMPDIR=/mnt/data /opt/jetlink/current/bin/noo-v8/bench-noo-s2b.sh \
  --parked /path/to/springbock_noo_v8_S2b.onnx --prepare
```

3. SHA-256 확인, 엔진 생성과 120초 합성 입력 검사가 끝나면 **S2b 검증 엔진을 등록했습니다**라는 메시지를 확인합니다. 작업 중 `/mnt/data`에 임시 공간을 씁니다. TensorRT 버전이 바뀌면 다시 준비해야 합니다.
4. 콤마에서 Springbok을 선택하고 **JetLink V3 · Springbok NOO v8**과 **JetLink V3 · NOO v8 S2b**를 모두 켠 뒤 콤마를 재시작합니다. 다음 USB 연결에서 젯슨이 해당 TensorRT용 엔진과 검증 기록을 확인해야 S2b가 선택됩니다. 확인되지 않으면 기존 NOO v8 경로를 사용합니다.

120초 검사는 합성 입력의 처리 결과와 소요 시간을 확인합니다. 실제 영상 정확도와 차량 조향은 별도 검증이 필요합니다.

## 원래대로 복구

S2b만 끄면 기존 NOO v8을 사용할 수 있습니다. 일반 V3로 돌아가려면 주차 후 두 옵션을 끄고 콤마를 재시작하세요. 통합 모델과 일반 모델의 엔진 캐시는 별도로 관리합니다.

<details>
<summary>JetPack 7.2.1에서 구형 서버 0.8까지 복구할 때만</summary>

P단에 정차하고 시동을 끈 상태에서 `ssikssik-jetson` 저장소 루트에서 실행하세요. JetPack 7.2.2에는 적용할 수 없습니다.

```bash
gh release download v0.10.4-ssikssik-0.8 \
  -R ssikssik/ssikssik-jetson \
  -p 'jetlink-server-0.10.4-ssikssik-0.8-linux-aarch64.tar.gz*' \
  -D rollback
sudo bash install-n16.sh --parked --rollback-noo-v8 --offline rollback
```

서버가 0.8로 전환되면 이전 보조 서비스의 활성 상태와 검증 기록을 복구합니다. 자동 업데이트 조건이 충족되면 콤마가 다시 0.9.8a를 보낼 수 있습니다.

0.7·0.8 보조 서비스는 r2 준비 중 일시 중지되고 검증에 성공하면 자동 시작이 해제됩니다. 이전 파일은 복구용으로 남습니다. `install-helper.sh`와 전용 TensorRT 10.3 설치 파일은 0.7·0.8 복구용입니다. 0.9.2a 이상에서는 실행하지 마세요.

</details>

[첫 화면](../README.md) · [모델 선택과 용량](../model-list.md) · [업데이트 문제 해결](../upgrade.md#완료-확인과-문제-해결)
