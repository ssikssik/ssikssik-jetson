# JetLink V3에서 Springbok NOO v8 r2 사용하기

Orin NX에서 JetPack 7.2.1(TensorRT 10.16.2.10) 또는 JetPack 7.2.2(TensorRT 11.4.1.31)가 필요합니다. 서버 0.9.2a부터 Springbok 카메라와 회전·연석 보정을 통합 ONNX 한 개로 처리합니다. 시스템 TensorRT만 사용하며 별도 TensorRT 10.3, CUDA 12.6이나 보조 서비스를 설치하지 않습니다. 기존 V3와 다른 모델 선택은 그대로 유지합니다. NOO v8은 기본으로 꺼진 실험 기능이며 실제 도로에서의 동작은 검증하지 않았습니다.

0.9 서버에서 사용한 기존 엔진과 r2 엔진은 별도로 보관합니다. 기존 검증 기록 `2`가 있어도 r2를 처음 사용할 때 다시 검증합니다. JetPack 7.2.1과 7.2.2는 같은 서버 0.9.8a를 사용하고, 설치 파일만 다릅니다. TensorRT 11 엔진과 검증 기록은 별도로 관리합니다. 구형 수신기의 중간 버전과 최종 버전은 [업데이트 안내](../upgrade.md)를 확인하세요.

## 자동 준비

1. P단 정차와 시동 꺼짐을 유지하세요. 콤마와 젯슨을 인터넷에 연결하고 JetLink USB를 켜세요. [서버 업데이트 안내](../upgrade.md)에서 JetPack 버전에 맞는 서버를 준비합니다.
2. **젯슨 모델**에서 **Springbok**을 선택하고 **크루즈·차간 → 씩씩 크루즈 → JetLink V3 · Springbok NOO v8**(실험)을 켭니다. 일반 좌우회전 안내에는 **내비 모델 안내 명령** 1이 필요합니다. 정차 상태에서 콤마를 재시작하세요.
3. 젯슨이 통합 모델 약 802 MiB를 받아 해시를 확인하고 별도 캐시에서 엔진을 빌드합니다. 데이터 파티션에 12 GiB 이상의 여유 공간이 있어야 합니다. 기존 0.7 또는 0.8 보조 서비스는 준비 중 일시 중지하고, 검증에 성공하면 자동 시작을 해제합니다. 이전 파일은 복구를 위해 보관합니다.
   인터넷이 끊기면 받은 부분부터 이어받습니다. 시간이 부족해 옵션이 꺼졌다면 다시 켜세요. 이미 받은 부분은 다시 받지 않습니다. `ssikssik-rust` 콤마는 모델 선택 창에 현재 단계와 퍼센트를 표시합니다. 검사 단계의 퍼센트는 경과 시간으로 계산합니다.
4. 젯슨이 네 프레임 예열 후 합성 입력으로 120초간 20 Hz 추론을 검사합니다. 프레임당 45 ms 한도를 적용합니다. 검사에 통과한 모델·엔진은 파일과 검증 기록이 유지되면 다음 연결부터 재사용합니다. 작업 중에는 외부 추론이 일시 중지됩니다.
5. **모델 상태**에서 Springbok NOO v8 연결을 확인하세요. ‘요청됨’은 설정값입니다. 시동이 켜지거나 주차 확인이 끊기면 작업을 취소합니다. GPU가 사용 중이거나 저장 공간이 부족해 준비를 보류하거나 검증에 실패하면 실험 옵션이 꺼지고 일반 V3로 복귀합니다. 원인을 해결한 뒤 옵션을 다시 켜세요.

## 젯슨에서 확인하기

주차 상태에서 아래 명령으로 버전과 검증 기록을 확인하세요. 서버 0.9.2a 이상에서 통합 모델이 검증되면 검증 기록은 `3`입니다. 이 기록만으로 콤마와의 실시간 연결을 확인할 수는 없습니다.

```sh
/opt/jetlink/current/bin/jetlink-server --version
sudo cat /opt/ssikssik-noo-v8/verified-version
sudo journalctl -u jetlink-server.service -n 40 --no-pager
```

JetPack 7.2.2의 검증 기록 파일은 `/opt/ssikssik-noo-v8/verified-version-trt11`입니다.

인터넷에 연결할 수 없는 젯슨에서는 주차 상태에서 원본 `springbock_noo_v8_r2.onnx`를 젯슨으로 복사한 뒤 다음 명령으로 모델만 미리 준비할 수 있습니다. 기존 캐시에 같은 이름의 파일이 있으면 덮어쓰지 않습니다. 이후 위 자동 준비 절차를 따르세요.

```sh
sha=0e42a00ec008efcce119cbafecf3f4924102316671b2625ca919a4bf8f5ba030
echo "$sha  springbock_noo_v8_r2.onnx" | sha256sum -c - &&
  sudo install -d -m 755 /mnt/data/jetlink/models &&
  sudo cp -n -- springbock_noo_v8_r2.onnx /mnt/data/jetlink/models/0e42a00ec008efcc.onnx
```

## 원래대로 복구

정차 상태에서 실험 옵션을 끄고 콤마를 재시작하면 기존 V3를 사용합니다. 통합 모델과 일반 모델의 엔진 캐시는 별도입니다.

JetPack 7.2.1에서 서버까지 0.8로 되돌려야 할 때만 다음 명령을 ssikssik-jetson 저장소 루트에서 실행하세요. P단 정차와 시동 꺼짐을 유지하세요. 서버가 0.8로 전환된 뒤 이전 보조 서비스의 활성 상태와 검증 기록을 복구합니다. 콤마의 자동 업데이트 조건을 만족하면 다시 0.9.8a로 업데이트될 수 있습니다.

```sh
gh release download v0.10.4-ssikssik-0.8 -R ssikssik/ssikssik-jetson -p 'jetlink-server-0.10.4-ssikssik-0.8-linux-aarch64.tar.gz*' -D rollback
sudo bash install-n16.sh --parked --rollback-noo-v8 --offline rollback
```

`install-helper.sh`와 전용 TensorRT 10.3 설치 파일은 0.7·0.8 복구용입니다. 0.9.2a 이상에서는 실행하지 마세요.


## S2b 실험 옵션

S2b는 기존과 같은 카메라당 512×256 입력을 사용하는 조향 평가 모델입니다. 아래 절차는 JetPack 7.2.1 또는 7.2.2에서 진행합니다. 차량에 연결된 경우 P단에 정차하고 시동을 끈 상태에서 진행하세요.

1. 콤마 자동 업데이트로 서버를 [0.9.8a](https://github.com/ssikssik/ssikssik-jetson/releases/tag/v0.11.2-ssikssik-0.9.8a)로 올리거나, 젯슨에서 최신 `install-n16.sh`를 받아 `sudo bash install-n16.sh --parked` (또는 `--parked --s2b`)로 설치합니다.
2. 원본 S2b ONNX를 젯슨에 복사한 후 아래 명령으로 엔진을 준비합니다. SHA-256, 엔진 생성, 120초 합성 입력 검사가 성공하면 해당 TensorRT용 엔진과 검증 기록을 등록합니다. 명령은 `/mnt/data`에 임시 작업 공간을 사용합니다.

```sh
sudo env TMPDIR=/mnt/data /opt/jetlink/current/bin/noo-v8/bench-noo-s2b.sh \
  --parked /path/to/springbock_noo_v8_S2b.onnx --prepare
```

3. 최신 ssikssik-pilot을 적용한 콤마에서 Springbok을 선택하고 **JetLink V3 · Springbok NOO v8**과 **JetLink V3 · NOO v8 S2b**를 켠 뒤 재시작합니다. 다음 USB 연결에서 젯슨이 검증된 엔진을 확인하면 S2b를 선택합니다. 확인에 실패하면 기존 NOO v8 경로로 연결합니다. S2b만 끄면 기존 NOO v8을 사용할 수 있습니다.

120초 검사는 합성 입력 추론과 처리 시간 확인입니다. 실제 영상 정확도와 실차 조향은 별도로 검증해야 합니다.
