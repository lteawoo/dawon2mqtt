# B530-W 2.01.58 수신 시험

[English](../en/local-trial.md) · [초기 연결](onboarding.md) · [HA 전환 점검](migration.md)

**이 버전의 Wi-Fi 초기 설정과 로컬 서버 등록 방법은 아직 확인 중입니다.** 아래 예제는 MQTT 연결 이후의 수신 과정을 점검합니다. 사용 중인 플러그를 초기화하거나 기존 서버 주소를 바꾸지 마세요.

## 확인된 범위

- [DawonWiFiOutletToHA](https://github.com/sugarkub/DawonWiFiOutletToHA)는 PM-B530-W 연결 사례를 소개합니다. 펌웨어 버전은 명시하지 않았습니다.
- [PowerManagerConfig 1.0.0](https://github.com/SeongSikChae/PowerManagerConfig/releases/tag/v1.0.0)의 2.01.58 시험 기기는 M130입니다. 모델마다 설정 방식과 서버 응답이 다를 수 있습니다.
- [공개 예제](https://github.com/sugarkub/DawonWiFiOutletToHA/blob/main/dawon_to_ha.py)의 B5X는 여러 모델에 쓰일 수 있습니다. 이 예제는 소비전력으로 전력량을 계산합니다. 기기에서 누적 kWh를 직접 보고하는지는 확인되지 않았습니다.

## 초기 설정 응답 점검

```sh
dawon2mqtt setup-check --device B530-W --firmware 2.01.58
```

`unverified`와 종료 코드 1은 이 모델과 펌웨어에 적용할 초기 설정 방법이 확인되지 않았다는 뜻입니다. [B540-W 1.01.24 사례](https://jjoon.net/2026/11/28/dawon-plug-local-mqtt/)에서 사용한 MQTT 직접 설정이나 M130의 설정 모드를 B530-W에 적용하지 않습니다.

아래는 기존에 알려진 응답 형식의 가상 예제입니다. 실제 B530-W에서 관측한 내용은 아닙니다. 오프라인에서 시험하려면 세 줄을 `local/replies.txt`에 저장하세요. 기기 주소는 응답마다 같은 가상 값으로 바꾸되, 서로 다른 기기에는 다른 값을 쓰세요. 요청 본문, 계정 정보, 비밀번호는 넣지 마세요.

```text
START_OK:000000000001#
{"response":"OK","mac":"000000000001"}
{"respone":"OK","mac":"000000000001"}
```

```sh
dawon2mqtt setup-check --device B530-W --firmware 2.01.58 --replies local/replies.txt
```

이 명령은 파일만 읽습니다. `greeting_only`는 첫 응답만, `settings_acknowledged`는 설정 응답까지 확인된 경우입니다. `connectap_acknowledged`가 나와도 Wi-Fi 연결 여부는 알 수 없습니다. B530-W 2.01.58은 계속 `pair_supported: false`이고 종료 코드는 1입니다. 기기 주소가 도중에 바뀌면 `identity_changed`가 표시됩니다. 응답 파일 형식이 잘못되면 종료 코드 2를 반환합니다.

## MQTT 연결 단계

`protocol-check` 결과에서 `stage`와 `session`을 확인하세요. 수신기가 브로커와 다시 연결될 때마다 메시지 종류별 횟수가 초기화됩니다. `notify_firmware`는 알림에 버전 필드가 있었던 횟수로, 버전 일치 여부는 등록 메시지에서 따로 검사합니다.

| 단계 | 확인할 내용 |
| --- | --- |
| `broker_disconnected` / `awaiting_input` | 수신기의 브로커 연결과 시험 토픽을 확인합니다. 기기 접속 여부는 이 값만으로 알 수 없습니다. |
| `notify_before_register` / `timesync_before_register` | 등록 전에 알림이나 시각 요청이 도착했습니다. 이전 값을 재사용하지 않습니다. |
| `invalid_registration` / `ambiguous_model` / `wrong_firmware` | 등록 메시지 형식과 기기의 정확한 모델·버전을 확인합니다. |
| `awaiting_readings` / `awaiting_power` / `awaiting_relay` | 등록 후 새 측정값이 모두 들어오지 않았습니다. |
| `stale_readings` / `receiving` | 두 값 중 하나 이상이 만료됐거나 두 값 모두 최신인 상태입니다. |

## 시험용 수신기

[빠른 시작](quickstart.md)에 따라 CLI를 설치한 뒤 독립된 Linux 시험 환경에서 저장소 루트로 이동하세요. 아래 식별자는 가상 값입니다. 기존 `trial` 디렉터리를 덮어쓰지 않습니다. 브로커는 기본적으로 로컬에서만 접속할 수 있습니다.

```sh
dawon2mqtt init-trial --device DAWONDNS-B530_W-000000000001 --firmware 2.01.58 --topic-model B5X
export D2M_UID=$(id -u) D2M_GID=$(id -g)
docker compose -f compose.trial.yaml up -d --build
docker compose -f compose.trial.yaml exec -T trial-adapter dawon2mqtt protocol-check --health /tmp/health.json
```

메시지가 없을 때 `receiving: false`와 종료 코드 1이 정상입니다. `--topic-model B5X`는 시험용 MQTT 사용자명과 토픽에만 적용됩니다. 이 옵션을 빼면 설정한 기기 키를 그대로 사용합니다. 실제 인증 방식은 따로 확인해야 합니다.

| 수신 단계 | 판정 기준 |
| --- | --- |
| `dwd.v1/<기기 키>/iot-server/register/json` | `msg.o=rg`, `msg.e` 안의 `/3/0/1` 모델과 `/3/0/3` 펌웨어를 대조합니다. `PM-B530-W` 또는 `B530_W`와 `2.01.58`을 기대하며 버전 앞의 V도 허용합니다. B5X만으로는 모델을 확정하지 않습니다. |
| `notify/json` | 같은 접두사에서 `msg.o=n`, `/100/0/31` 전원 상태와 `/100/0/11` 소비전력(W)을 확인합니다. 두 값이 모두 유효 기간 안에 있어야 합니다. `false`와 0W도 정상입니다. |
| 재연결 | 수신기가 브로커에 다시 연결되면 새 등록과 두 값이 필요합니다. 등록 정보가 바뀌면 이전 측정값을 무효로 처리합니다. |

이 기준은 시험용입니다. 실제 기기가 등록 때 펌웨어를 보내는지, 응답이나 조회 요청이 필요한지 확인되지 않았습니다. `protocol-check`는 버전을 지정한 기기만 확인합니다. 성공해도 전원 제어, 주기적 조회, 시각 동기화는 꺼져 있습니다. 시험이 끝나면 이 시험 환경의 임시 인증 정보를 정리하세요.

```sh
docker compose -f compose.trial.yaml down -v
```

## 누적 전력량 후보 점검

한 기기의 같은 필드와 별도로 확인한 누적 kWh를 시간순으로 비교합니다. 시각은 초 단위입니다. 아래는 가상 자료입니다.

```sh
dawon2mqtt counter-check <<'EOF'
{"unit":"Wh","value":1200,"at":1,"reference_kwh":1.2,"reference_at":1}
{"unit":"Wh","value":1201,"at":2,"reference_kwh":1.201,"reference_at":2}
{"unit":"Wh","value":1202,"at":3,"reference_kwh":1.202,"reference_at":3}
EOF
```

단위는 Wh 또는 kWh로 고정합니다. 두 측정 시각의 차이는 3초 이내, 오차는 0.1Wh 이내여야 합니다. 세 쌍 이상에서 두 번 이상 함께 증가하고 감소가 없어야 `consistent_sample`입니다. 값이 줄거나 자료가 부족하면 원인을 확인하세요. 결과에 따라 센서를 자동 등록하거나 통계를 수정하지 않습니다.
