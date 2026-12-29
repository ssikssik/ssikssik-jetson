<a name="tensorrt-모델-39개-측정"></a>

# 씩씩 젯슨 · 모델 처리 시간

[설치 가능한 43개 모델](model-list.md) · [측정값 39개](#전체-측정값) · [시험 장치](history.md#하드웨어와-설치)

**39개 모델을 각각 101프레임씩** 실행한 당시 젯슨의 TensorRT 측정값입니다. USB 전송 시간은 포함하지 않습니다. 현 서버에서의 처리 시간과 실제 주행 성능은 별도 검증이 필요합니다.

![6개 모델의 프레임 처리 시간 비교. Springbok은 중앙값 21.6 ms, p99 21.9 ms이며 N16 KR v8은 23.8 ms와 24.4 ms](docs/overview/timing.png)

**p50은 중앙값**, **p99는 99번째 백분위수**입니다. 예를 들어 Export 350a47ea는 중앙값이 14.5 ms로 가장 짧았지만 p99는 33.4 ms였습니다. Springbok은 두 값의 차이가 0.3 ms였습니다.

## 전체 측정값

한 프레임을 처리한 시간으로 단위는 밀리초(ms)입니다. p50이 짧은 순서입니다. 최대 시간은 아래의 펼침 목록에서 확인하세요. [40~43번 모델](model-list.md#40번부터-43번)은 당시 시험에 포함되지 않았습니다.

| 모델 | p50 | p99 |
| --- | ---: | ---: |
| Export 350a47ea | 14.5 | 33.4 |
| Combined 471f3727 | 17.7 | 35.3 |
| Behavior Conditioning | 18.2 | 20.9 |
| Warthog | 18.3 | 21.6 |
| Queue 6fee5937 | 20.9 | 21.6 |
| Flip Flop | 21.1 | 21.9 |
| Fairy Tale v1.1 | 21.3 | 21.8 |
| Impala | 21.4 | 21.5 |
| Export c7b30008 | 21.4 | 21.6 |
| Fairy Tale | 21.4 | 21.6 |
| Light Speed 2 | 21.4 | 21.7 |
| Springbok | 21.6 | 21.9 |
| Mountain Dew | 22.1 | 22.8 |
| Fairy Tale 2 (PR) | 22.3 | 22.5 |
| Export 1cfd2c45 | 22.3 | 22.9 |
| Train Track | 22.4 | 23.3 |
| Light Speed v1.1 | 22.4 | 23.8 |
| ResAction | 22.8 | 22.9 |
| Export c392ba1a | 22.9 | 23.0 |
| Sad | 23.4 | 29.5 |
| TGC | 23.5 | 27.1 |
| Cinque Terre v2 | 23.5 | 27.2 |
| BMRLNAP v4 | 23.6 | 24.3 |
| Cinque Terre | 23.7 | 24.2 |
| Export 1855f69b | 23.7 | 24.4 |
| Cinque Terre v3 | 23.8 | 24.3 |
| N16 KR v8 | 23.8 | 24.4 |
| BMRLNAP v6 | 23.8 | 29.0 |
| N16 KR v5 | 23.9 | 24.3 |
| N16 Nav | 24.3 | 24.5 |
| I Desire | 37.3 | 37.7 |
| Tee Time | 37.3 | 37.9 |
| Be Right Here | 37.4 | 37.7 |
| TTTTFBRLM | 37.7 | 38.0 |
| Lebowski | 38.3 | 38.4 |
| BMRLNAP v2 | 40.4 | 40.6 |
| BMRLNAP | 40.4 | 40.8 |
| BMRLNAP v3 | 40.5 | 40.9 |
| Happy Birthday | 43.5 | 44.0 |

<details>
<summary>모델별 최대 시간과 파일의 SHA-256 앞 8자리</summary>

| 모델 | 최대 | SHA-256 |
| --- | ---: | --- |
| Export 350a47ea | 33.5 | `350a47ea` |
| Combined 471f3727 | 39.9 | `471f3727` |
| Behavior Conditioning | 21.0 | `8850f524` |
| Warthog | 21.6 | `4eca9a82` |
| Queue 6fee5937 | 21.7 | `6fee5937` |
| Flip Flop | 22.0 | `35976b11` |
| Fairy Tale v1.1 | 21.8 | `be6030a8` |
| Impala | 21.5 | `4372a461` |
| Export c7b30008 | 21.6 | `c7b30008` |
| Fairy Tale | 22.1 | `bc125a9a` |
| Light Speed 2 | 21.7 | `909a1400` |
| Springbok | 21.9 | `833d8f96` |
| Mountain Dew | 22.8 | `87fe86ca` |
| Fairy Tale 2 (PR) | 22.6 | `d2523a08` |
| Export 1cfd2c45 | 22.9 | `1cfd2c45` |
| Train Track | 23.4 | `ceb38c59` |
| Light Speed v1.1 | 23.8 | `6274eb4a` |
| ResAction | 23.0 | `1563b85f` |
| Export c392ba1a | 23.2 | `c392ba1a` |
| Sad | 29.6 | `39131097` |
| TGC | 29.0 | `1791d594` |
| Cinque Terre v2 | 28.7 | `09d080f3` |
| BMRLNAP v4 | 24.4 | `a086d524` |
| Cinque Terre | 24.3 | `e8d82173` |
| Export 1855f69b | 24.5 | `1855f69b` |
| Cinque Terre v3 | 24.3 | `404a18cf` |
| N16 KR v8 | 24.5 | `82c9330e` |
| BMRLNAP v6 | 29.8 | `f3669cb7` |
| N16 KR v5 | 24.4 | `479ab23e` |
| N16 Nav | 24.5 | `01effc67` |
| I Desire | 47.3 | `dcd96339` |
| Tee Time | 37.9 | `62345fa8` |
| Be Right Here | 37.7 | `10926f2c` |
| TTTTFBRLM | 38.3 | `1c90cac0` |
| Lebowski | 38.4 | `a501760a` |
| BMRLNAP v2 | 40.7 | `6afb28d5` |
| BMRLNAP | 40.8 | `57a3bf0c` |
| BMRLNAP v3 | 41.0 | `9ef28165` |
| Happy Birthday | 44.9 | `ae90227c` |

</details>

[첫 화면](README.md) · [모델 선택](model-list.md) · [기존 시험 기록](history.md)
