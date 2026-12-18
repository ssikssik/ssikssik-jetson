# ssikssik Jetson 작업 기록

2026년 12월 13일 기준. Jetson 설치, Jetlink 연동, 모델 빌드, USB-C 절전 시험을 기록합니다.

[Orin NX·Orin Nano 8GB용 JetPack 및 Jetlink 설치 방법](install.md)

## 하드웨어와 설치

- NVIDIA Jetson Orin NX 8GB, Yahboom Jetson Orin SUPER 캐리어보드, KIOXIA 256GB NVMe, Intel AX210, Comma 4.
- 기존 Carrot SSD 대신 JetPack 7.2.1 / Jetson Linux R39.2.1 환경으로 전환한 작업입니다. 복구 모드에서 보드 정보 조회와 임시 부팅을 거쳐 P3768 SUPER 설정과 설치 대상 NVMe를 확인했습니다. 초기 설정 완료 뒤 정상 부팅과 SSH 로그인을 확인했습니다.
- 초기 복구 USB 전송은 첫 8KB에서 멈춘 적이 있습니다. 정상 부팅과 복구 모드의 USB 상태를 구분해 진단했습니다. 다른 캐리어보드에는 해당 제조사의 설정 확인이 필요합니다.
- Jetson에서 Jetlink 서버와 TensorRT 모델 실행에 필요한 구성 위주로 설치했습니다. 장치 로그에서 확인한 서버 경로의 버전은 `0.10.4-ssikssik-n16.2`입니다.

## Jetlink와 모델

- 모델 선택은 콤마 측에서 하며, Jetson에서 TensorRT 엔진을 사용합니다. N16 KR v8 선택과 모델 응답을 기기에서 확인했습니다.
- TensorRT 배치 결과는 [39개 모델 측정표](models.md)에 기록했습니다. 빌드 작업은 종료 코드 0이었고 기존 엔진 4개를 재사용했습니다.
- AX210 인터페이스가 활성화됐고 Jetlink Wi-Fi 프로필로 연결된 뒤 Jetson SSH가 응답했습니다. 이 결과는 해당 연결 시점의 관측입니다.

## USB-C와 전원

- C-to-C 연결에서 Jetson은 USB 호스트, Comma 4는 Jetlink USB 장치(`1209:0001`)로 인식됩니다.
- 현재 확인된 Jetson 설정은 `JETLINK_SLEEP_AFTER=300`입니다. USB 장치를 300초 동안 보지 못하면 깊은 절전을 시도합니다. 저전압 완전 종료 대신 절전과 복귀를 시험했습니다.
- 재부팅 전후 저널을 비교했습니다. 초기 시험에는 복귀 뒤 콤마 재인식 실패가 있었고, XUSB 드라이버 분리·재연결 시험은 펌웨어 로드 오류 `-5`로 실패했습니다. 후속 로그는 동일 부팅에서 절전 성공 카운터 14회, 실패 0회, 복귀 직후 콤마 USB 재인식 사례와 `host` 상태를 보여줍니다. 이 결과는 USB 재연결까지 검증합니다.
- 시동이 켜져 있는 동안 절전 금지, 시동이 꺼진 뒤 5분 절전은 **미적용**입니다. ACC 감지선은 없고 USB 장치 유무를 시동 상태처럼 사용 중입니다. 별도의 시동 상태 전달 및 확인 절차가 필요합니다.
- 핀 헤더 LED를 절전 때 끄는 동작은 적용·검증 기록이 없습니다.
- 2026-12-18 실기 검증: Orin NX SUPER(R39.2.1, `fusb301`)의 USB-C OTG(`usb2-0`+`usb3-1`)는 `SC7` 복귀 시 `tegra-xudc: Runtime PM usage count underflow!`와 함께 `fusb301`이 `DRP+ACC(32)`로 남아 `5000 Mb/s`(`usb 2-2`) 재열거에 실패합니다(`freset=1`은 USB 2.0 `1-1`까지만 복귀). 이를 해결하기 위해 `install-n16.sh`에 `jetlink-usbc-awake.service`를 추가했습니다. USB-C OTG에 콤마(`SINK`)가 연결돼 있을 때만 `jetlink-server`의 `/run/jetlink-awake.lock`(`LOCK_SH`)을 잡아 `SC7` 진입을 막아 `5000 Mb/s`를 유지하고, USB-A 포트(VIA Labs 3.1 허브 `2-1`)를 쓸 때는 락을 풀어 기존 5분 `SC7` 절전과 자동 기상을 그대로 사용합니다.

## N16 KR v8 세션 끊김

- 19:03:49와 19:04:49에 Jetson이 각각 1프레임과 4프레임을 처리한 직후 콤마에서 세션을 종료했습니다. 같은 시각 콤마 `modeld`는 `invalid route map or server`를 기록했습니다.
- 지도 입력이 256×256 `uint8` NumPy 배열인데 Jetlink 전송부는 65,536바이트를 요구했습니다. 콤마 쪽에서 배열을 바이트로 변환하도록 수정했습니다. 관련 테스트 49개가 통과했습니다. [코드 변경](https://github.com/ssikssik/ssikssik-pilot/commit/f16823ee5)
- 콤마에 해당 변경을 설치하고 C-to-C에서 지도 입력과 함께 출력이 안정적으로 유지되는지 확인하는 작업은 남아 있습니다.

## 재검증 순서

1. 정차 상태에서 콤마와 Jetson을 C-to-C로 연결합니다. Jetson의 USB 역할, 장치 인식, Jetlink 서비스, 콤마에 들어오는 모델 프레임을 확인합니다.
2. 시동을 끈 뒤 5분 이상 기다리고, 절전 성공 카운터와 커널의 절전 진입·종료를 확인합니다.
3. 케이블과 Jetson DC 전원을 유지한 채 시동을 켭니다. USB 재인식과 N16 출력 재개를 각각 확인합니다.
4. 경로 지도가 들어오는 구간에서는 양쪽 로그 시각을 맞춰, 프레임이 연속해서 들어오는지와 세션 오류가 재발하는지를 확인합니다.

이 저장소에는 정리 문서와 측정표를 보관합니다. 원본 로그, 접속 정보, 펌웨어 이미지, APK, 모델 및 엔진 바이너리는 포함하지 않습니다.
