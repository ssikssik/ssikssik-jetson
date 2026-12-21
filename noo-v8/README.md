# JetLink V3에서 Springbok NOO v8 시험하기

Jetson Orin NX의 Jetson Linux R39.2.1과 TensorRT 10.16.2.10 조합을 대상으로 합니다. V3 서버 0.7은 [콤마 자동 업데이트](../upgrade.md#콤마로-자동-업데이트)로 받을 수 있습니다. NOO v8은 기본으로 꺼져 있습니다. 보조 서비스는 별도로 설치해야 합니다. 다른 모델이나 기존 V2 방식에는 이 절차가 필요하지 않습니다.

카메라는 기본 TensorRT로 실행합니다. 별도 프로세스가 전용 폴더의 TensorRT 10.3.0.30과 CUDA 12.6으로 원본 turn.plan과 curb.plan을 실행합니다. 시스템 Python과 NVIDIA 패키지를 교체하지 않습니다. 두 프로세스는 GPU와 메모리를 공유합니다. TensorRT가 다른 기기에서 만든 엔진에 대해 호환성 경고를 낼 수 있습니다. 정차 중 합성 입력으로 측정한 결과만으로 실차 동작을 판단할 수 없습니다.

## 준비

모든 단계에서 P단 정차와 시동 꺼짐을 유지하세요. 젯슨과 콤마가 추론 중일 때는 작업하지 마세요. 설치 중에는 JetLink가 잠시 끊깁니다. 서버 버전은 `/opt/jetlink/current/bin/jetlink-server --version`으로 확인하세요.

* ssikssik-jetson 저장소 루트에서 실행합니다. 먼저 기존 V3로 Springbok + Parallax 카메라 엔진을 준비하세요. 카메라 ONNX의 SHA-256은 `74830595ed4276e9b897b3a38bb214f93fa58e684e1d1ccd3ee47241813e8be9`입니다. 프레임 간격은 4입니다. 첫 빌드 때는 메모리 사용량이 크므로 보조 서비스를 시작하기 전에 완료하세요.
* 이미 0.7을 사용 중이라면 아래 오프라인 설치 절차를 건너뛰세요. 오프라인 설치용 서버와 체크섬은 다음 명령으로 받습니다. 설치 스크립트가 고정 해시를 확인합니다.

```sh
gh release download v0.10.4-ssikssik-0.7 -R ssikssik/ssikssik-jetson -p 'jetlink-server-0.10.4-ssikssik-0.7-linux-aarch64.tar.gz*' -D server
sudo bash install-n16.sh --parked --offline server
```

## 설치와 확인

보조 서비스 설치 시 artifacts.json에 지정된 배포 파일만 내려받고 크기와 SHA-256을 확인합니다. 미리 받아 둔 경우 첫 명령 끝에 `--cache DIR`을 붙이세요. 보조 서비스 설치와 동시 추론 시험은 젯슨의 GPU 사용률이 2초간 5% 미만일 때만 시작합니다. 이 검사는 차량 상태를 판단하지 않습니다. 별도 설치 폴더는 `/opt/ssikssik-noo-v8`입니다. 서비스가 활성화돼 있으면 콤마에서 옵션을 꺼도 메모리를 씁니다.

```sh
sudo bash noo-v8/install-helper.sh --parked
systemctl is-active jetlink-server.service ssikssik-noo-v8.service
/opt/jetlink/current/bin/jetlink-server --version
```

두 서비스가 모두 active이고 서버 버전이 0.10.4-ssikssik-0.7인지 확인하세요. 콤마에서 NOO v8을 요청하기 전에 두 엔진을 함께 시험하세요. 아래 명령은 카메라 엔진이 이미 준비되어 있고 보조 소켓을 다른 세션이 사용하지 않을 때 실행합니다. 별도 캐시에서 합성 입력으로 측정합니다. 카메라 엔진과 모델을 복사할 여유 공간이 필요합니다.

```sh
sudo bash noo-v8/check-inference.sh --parked
```

네 프레임을 미리 실행하고 입력 이력을 초기화한 뒤 측정합니다. 한 프레임 전체 45ms, 보조 추론 20ms의 제한을 적용합니다. 실패하거나 서비스가 재시작되면 옵션을 켜지 마세요. 서버 로그와 `journalctl -u ssikssik-noo-v8.service`를 확인하세요.

정차 상태에서 해당 기능을 지원하는 ssikssik-pilot의 JetLink USB와 **Springbok**을 선택합니다. **크루즈·차간 → 씩씩 크루즈 → JetLink V3 · Springbok NOO v8 (실험)**을 켭니다. 일반 좌우회전 안내에는 내비 모델 안내 명령 1이 필요합니다. 재시작 후 ‘요청됨’ 표시는 설정값입니다. 실제 연결과 응답은 따로 확인하세요. 모델 식별자가 다르거나 보조 추론이 실패하면 해당 연결의 외부 추론을 중단합니다.

## 원래대로 복구

정차 상태에서 콤마의 실험 옵션을 끄고 재시작하세요. 0.7에서도 기존 V3를 사용할 수 있습니다. 보조 서비스를 설치했다면 아래 명령으로 중지하고 자동 시작을 해제할 수 있습니다. 모델과 보조 설치 폴더는 유지됩니다.

```sh
sudo bash noo-v8/install-helper.sh --parked --disable
```

서버까지 0.6으로 복원해야 하는 경우에만 다음 명령을 사용하세요. 콤마의 JetLink USB를 켜고 자동 업데이트 조건을 만족하면 다시 0.7로 업데이트될 수 있습니다.

```sh
gh release download v0.10.4-ssikssik-0.6 -R ssikssik/ssikssik-jetson -p 'jetlink-server-0.10.4-ssikssik-0.6-linux-aarch64.tar.gz*' -D rollback
sudo bash install-n16.sh --parked --rollback-noo-v8 --offline rollback
```
