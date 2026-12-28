# Dawon2MQTT

[English](README.md) · [빠른 시작](docs/ko/quickstart.md) · [구조](docs/architecture/README.md) · [보안](SECURITY.md)

**시험 버전입니다.** 현재 검증 범위는 모의 플러그와 격리한 Home Assistant 환경입니다. 실물 플러그의 최초 연결, 계측값, 제어는 검증하지 않았습니다. 제조사와 무관한 독립 프로젝트입니다.

기기용 MQTT와 Home Assistant용 MQTT를 분리해 사용하는 로컬 어댑터입니다. 운영 MQTT와 SmartThings에 이미 연결된 기기를 자동으로 가져오지는 않습니다.

## 지원 범위

| 프로필 | 가능한 기능 | 제한 |
|---|---|---|
| B530-W, B530-WE, B540-WE | 호환 MQTT 보고를 이미 보내는 기기의 수동 수신 | B530-W 2.01.58의 최초 등록과 실물 메시지는 미검증. 기기 설정과 명령 전송은 지원하지 않습니다. |
| B540-W | 수동 수신. 등록 메시지에서 모델과 1.01.24가 일치하면 선택적으로 읽기, 시간 응답, 릴레이 제어 | 최초 설정과 제어는 시험 기능입니다. 실물 검증 전에는 전기 부하를 연결하지 마세요. |
| 그 밖의 모델 | 지원하지 않음 | 모델 불일치 시 갱신 중지. 자동 펌웨어 변경은 없습니다. |

수신 항목은 전원, 소비전력(W), 전압(V), 전류(A), 역률(0~1 입력을 %로 표시)입니다. 단위와 배율은 각 모델에서 검증해야 합니다. 누적량인지 읽기 간 차이인지 확인되지 않은 항목은 진단 횟수만 세며 에너지 통계에 등록하지 않습니다.

## 설치 전 확인

- 별도 시험용 Wi-Fi 플러그를 준비합니다. 멀티탭, Zigbee 및 Matter 기기는 이 프로그램의 대상이 아닙니다.
- 사용 중인 기기는 초기화하지 마세요. 서버를 바꾸면 기존 앱, 기기 ID, 루틴 및 이력이 유지되지 않을 수 있습니다. 원상 복구는 제조사 앱 재등록이 필요할 수 있습니다.
- Python 3.11 이상에서 `python -m pip install .`로 설치합니다. 설치 패키지를 받은 경우 해당 whl 경로로 설치할 수 있습니다.
- `dawon2mqtt check -c examples/config.json`은 형식만 검사합니다. 예제 주소와 장치 키는 가상 값입니다.

## 독립 시험망

이미 설정 모드인 여분 기기와 연결된 PC에서 `dawon2mqtt identify`로 설정 AP 주소를 읽을 수 있습니다. 기본 호스트는 192.168.43.1입니다. 필요하면 `--host 192.168.4.1`을 사용합니다. 설정값을 쓰지 않습니다. 이 응답은 펌웨어 호환성을 보증하지 않습니다.

별도 Linux 시험 서버의 프로젝트 폴더에서 다음 명령을 실행합니다. 키는 실제 모델과 12자리 소문자 설정 AP MAC에 맞춰야 합니다.

```sh
dawon2mqtt init-trial --device DAWONDNS-B540_W-000000000002
export D2M_UID=$(id -u) D2M_GID=$(id -g)
docker compose -f compose.trial.yaml up -d --build
docker compose -f compose.trial.yaml exec trial-adapter dawon2mqtt status --health /tmp/health.json
```

기본 시험 브로커는 서버의 127.0.0.1:21886에서만 열립니다. 실물 시험은 개인 시험망에서만 진행하며, 브로커에 대한 접근을 시험 기기로 제한한 뒤 D2M_BIND에 시험망 인터페이스 IP를 지정하고 다시 기동합니다. 시험 브로커는 평문 MQTT를 사용합니다. 인터넷에 노출하지 마세요. 기존 브로커의 인증 설정은 변경할 필요가 없습니다. trial 폴더의 비밀 파일은 공유하지 마세요.

Linux 시험 브로커는 암호를 tmpfs에서 생성합니다. 예전 trial 폴더는 재사용하지 마세요. 브로커를 중지하면 플러그와 관찰자 암호가 바뀌어 플러그를 다시 설정해야 할 수 있습니다. 수집기 인증 파일은 공유 tmpfs가 마운트된 동안만 유지됩니다.

B540_W 1.01.24에 한해 설정 AP에 연결한 PC에서 아래 시험 명령을 사용할 수 있습니다. 실험 장치 이외에는 실행하지 마세요. 브로커 이름은 시험 Wi-Fi의 DNS에서 해석돼야 합니다. 기기 키를 재입력한 후 2.4 GHz SSID, Wi-Fi 암호, 시험 브로커 컨테이너 내부 /run/d2m/plug.txt의 전용 암호를 로컬 프롬프트에 입력합니다. AP 설정 통신은 암호화되지 않으므로 분리된 시험망을 사용합니다.

```sh
dawon2mqtt pair --device DAWONDNS-B540_W-000000000002 --firmware 1.01.24 --broker meter.lan --port 21886
```

설정 응답 이후 서버에서 status의 devices → plug → firmware, current, age_s를 확인합니다. 브로커 연결 표시만으로 기기 수신을 판정하지 마세요. 시험 구성은 전원 제어와 주기 조회가 꺼져 있습니다. 종료 시 `docker compose -f compose.trial.yaml down`을 실행합니다. 이 명령은 실물 플러그의 연결 대상을 복원하지 않습니다.

## 별도 HA 연동

기기 보고 수신이 확인된 뒤 local/config.json에 예제를 복사하여 두 브로커와 확인한 기기만 설정합니다. local 폴더는 컨테이너의 /config에 읽기 전용으로 연결합니다. 인증 파일은 컨테이너 사용자가 읽을 수 있어야 합니다. MQTT 5를 지원하는 브로커와 HA MQTT 통합이 필요합니다. 원격은 TLS와 전용 계정을 권장합니다.

- source는 설정된 기기의 dwd.v1/<장치 키>/iot-server/ 아래 register/json, notify/json, timesync/json만 읽습니다. 선택 기능 사용 시에만 dwd.v1/iot-server/<장치 키>에 쓰기 권한을 줍니다.
- destination은 homeassistant/status를 읽고, HA Discovery와 dawon2mqtt/<instance>/ 하위 상태를 발행합니다. control이 켜진 경우에만 해당 기기의 set 토픽을 읽습니다. 장치 계정에는 이 토픽의 쓰기 권한을 주지 마세요.
- instance와 alias는 등록 후 유지하세요. 바꾸면 기존 Discovery 항목이 남을 수 있습니다. 기존 HA 엔티티나 통계의 승계가 필요한 경우 먼저 중복 여부를 검토합니다.
- ttl은 마지막 유효 측정의 만료 시간(초)입니다. 기기 시각이 없으면 수신 시각을 기준으로 합니다. 만료 시 unavailable이며 0 W와 구분합니다. poll은 읽기 요청 주기로, 0이면 꺼집니다. 플러그의 내부 보고 조건은 변경하지 않습니다.
- control 및 sync_clock은 기본 꺼짐입니다. 일치하는 등록 보고와 최신 전원 상태가 없으면 제어가 차단됩니다. 명령은 재시도하지 않습니다. 10초 이내 장치 확인이 없으면 unconfirmed가 증가합니다. 제어를 허용하면 HA 스위치는 별도 확인창 없이 동작합니다.
- `docker compose up -d --build` 후 `docker compose exec adapter dawon2mqtt status --health /tmp/health.json`으로 확인합니다. 현재 측정값은 HA에서 확인합니다. 상태 파일에는 별칭, 모델, 펌웨어, 최신 측정값과 진단 요약이 포함됩니다. 외부에 공유하지 마세요.

## 로컬 진단과 설정 준비

설치한 환경에서 다음 명령을 실행합니다.

```sh
dawon2mqtt dashboard --demo
dawon2mqtt profile --device B530W --firmware 2.01.58
dawon2mqtt simulate --seconds 259200 --size 2
```

첫 명령은 127.0.0.1의 8766 포트에서 가상 기기를 표시합니다. 종료하려면 Ctrl+C를 누릅니다. 설정 준비에서 읽기 전용 MQTT 구성 예제를 만들 수 있습니다. 입력한 식별자는 브라우저 안에서만 처리합니다. 실제 적용 전 파일을 별도로 저장하고 check로 검사하세요. M130은 지원하지 않습니다.

실행 중인 수집기는 별도 터미널에서 `dawon2mqtt dashboard --health health.json`으로 확인합니다. 같은 PC에서만 열고 프록시에 노출하지 마세요. GET /status는 수집 파일이 15초 이상 지연되면 현재 값을 비웁니다. Docker에서 호스트로 진단을 공유하려면 별도 쓰기 가능한 전용 디렉터리를 /state에 연결하고 아래처럼 실행 인자를 지정합니다. 인증 파일과 분리하고 UID 1000에만 쓰기를 허용하세요.

```sh
dawon2mqtt serve -c /config/config.json --health /state/health.json --state /state/checkpoint.json
```

이때 Compose의 healthcheck 경로도 /state/health.json으로 맞춥니다. 선택 항목 --state는 기기별 마지막 원본 시각과 모델 불일치 상태만 보존합니다. 서비스 재시작 후 측정값과 제어 권한은 복원되지 않습니다. 원본 시각이 없는 보고에는 재시작 전 중복 여부를 판별할 수 없습니다. 기기 목록을 변경할 때는 새 체크포인트 경로를 사용하세요.

```sh
dawon2mqtt backup -c local/config.json --output local/backup.json
dawon2mqtt restore -c local/backup.json --output local/review.json
dawon2mqtt check -c local/review.json
```

기존 설정을 그대로 읽습니다. 백업은 형식 버전 1이며 새 파일로만 복원됩니다. 기기 키와 연결 주소가 포함되므로 비공개로 관리하세요. 인증 파일 본문은 별도로 보관하세요.

## 계측 검토

`dawon2mqtt audit --mode total --baseline 10.5`에 기기 한 대의 측정값을 표준 입력으로 한 줄씩 전달합니다. at과 seen은 기기와 수신 시각을 나타내는 유닉스 초입니다.

```jsonl
{"at":1800000000,"seen":1800000001,"field":"energy","unit":"kWh","value":"10.50003"}
{"at":1800000001,"seen":1800000002,"field":"power","unit":"W","value":25}
```

- 기본 unknown은 적산을 보류합니다. total은 검증된 누적 카운터, delta는 검증된 구간 증가량에만 사용합니다. 누적량 감소가 0.1 Wh 이하면 표시 정밀도 차이 후보로 표시하고 계산 기준을 낮추지 않습니다. 큰 감소나 시각 충돌 시 변화량을 보류합니다.
- baseline은 기존 통계의 마지막 원시 누적값입니다. review는 수동 대조 후보입니다. 동일 계량기와 단위, 기준점, 시각 연속성, 중복 집계 여부를 별도로 확인하세요. HA 통계는 쓰거나 이전하지 않습니다.
- 전력 추정치는 인접한 두 표본의 평균을 사용합니다. 유효 시간과 120초 중 더 짧은 값보다 긴 구간은 제외합니다. 최근 최대 256개 간격 중 20개 이상일 때 95백분위의 1.5배를 60~3600초로 제한한 참고값을 제공합니다. 실제 만료 시간은 자동 변경하지 않습니다.
- 진단 JSON의 bridge에는 유효한 switch(on/off)와 power(W)만 Capability Bridge의 값과 단위 형식으로 제공합니다. 별도 전달이나 자동 제어는 하지 않습니다. 미확인 에너지 필드와 추정치는 HA Discovery에도 추가하지 않습니다.

## 검증

`python -m unittest discover -s tests -q`로 로컬 테스트를 실행합니다. integration/ha.py는 시뮬레이터입니다. 루프백만 허용한 폐기용 HA 컨테이너에서만 실행할 수 있습니다. 운영 HA에서 실행하지 마세요.
