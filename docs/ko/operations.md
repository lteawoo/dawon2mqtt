# 시험 환경과 복구

[처음으로](../../README.ko.md) · [English](../en/operations.md) · [초기 연결과 호환성](onboarding.md) · [빠른 시작](quickstart.md)

이미 호환 메시지를 받는다면 [Home Assistant 연결](#home-assistant에-연결하기)부터 보세요. 실물 없이 브로커를 시험하려면 [로컬 시험 절차](quickstart.md#브로커만-시험하기)를 따르세요.

> **실물 초기 설정은 여분의 B540-W 1.01.24 전용입니다.** 아무것도 꽂지 않은 시험용 플러그와 복원 방법을 준비하세요. 서버를 바꾸면 앱 연결과 자동화가 끊기고 이력이 사라질 수 있습니다. 사용 중인 플러그는 초기화하지 마세요.

## 독립 시험망

여분의 플러그가 이미 설정 모드라면 PC를 플러그의 설정용 Wi-Fi에 연결한 뒤 `dawon2mqtt identify`를 실행하세요. 기본 접속 주소는 `192.168.43.1`입니다. 필요하면 `--host 192.168.4.1`을 지정하세요. 이 명령은 설정을 바꾸지 않습니다. 기기가 응답하더라도 펌웨어 호환성은 별도로 확인해야 합니다.

별도 Linux 시험 서버의 프로젝트 폴더에서 다음 명령을 실행합니다. 기기 키에는 실제 모델명과 설정용 Wi-Fi의 MAC 주소를 넣으세요. MAC 주소는 구분 기호 없이 소문자와 숫자 12자리로 적습니다.

```sh
dawon2mqtt init-trial --device DAWONDNS-B540_W-000000000002
export D2M_UID=$(id -u) D2M_GID=$(id -g)
docker compose -f compose.trial.yaml up -d --build
docker compose -f compose.trial.yaml exec trial-adapter dawon2mqtt status --health /tmp/health.json
```

시험 브로커는 기본적으로 `127.0.0.1:21886`에서만 연결을 받습니다. 실제 기기를 시험할 때는 별도 네트워크를 사용하세요. 시험 기기 외의 접근을 차단한 뒤 `D2M_BIND`에 시험망 IP 주소를 지정하고 다시 시작합니다. 이 브로커는 통신을 암호화하지 않으므로 인터넷에 공개하지 마세요. 기존 브로커의 설정은 그대로 두고 `trial` 폴더는 비공개로 관리하세요.

Linux 시험 브로커는 암호를 tmpfs에서 생성합니다. 기존 `trial` 폴더는 재사용하지 마세요. 브로커를 중지하면 플러그와 관찰자 암호가 바뀌어 플러그를 다시 설정해야 할 수 있습니다. 수집기 인증 파일은 공유 tmpfs가 마운트된 동안만 유지됩니다.

모델과 펌웨어를 직접 확인하세요. 시험용 플러그의 설정 AP에 PC를 연결하세요. 시험망에서 브로커 이름을 IP 주소로 변환할 수 있어야 합니다. 기기 키를 다시 입력한 뒤 2.4 GHz Wi-Fi 이름과 암호, 시험 브로커의 플러그 전용 암호를 차례로 입력합니다. 전용 암호는 컨테이너 내부 `/run/d2m/plug.txt`에 있습니다. 설정 과정의 통신도 암호화되지 않으므로 실제 집에서 쓰는 Wi-Fi 암호는 입력하지 마세요.

```sh
dawon2mqtt pair --device DAWONDNS-B540_W-000000000002 --firmware 1.01.24 --broker meter.lan --port 21886
```

브로커에 연결됐다는 표시만으로는 플러그가 값을 보내는지 알 수 없습니다. 서버에서 `status`를 다시 실행하고 `devices → plug` 아래의 `firmware`, `current`, `age_s`를 확인하세요. 시험 환경에서는 전원 제어와 주기 조회가 꺼져 있습니다. `docker compose -f compose.trial.yaml down`으로 서버를 종료해도 플러그의 기존 연결 설정은 복원되지 않습니다.

## Home Assistant에 연결하기

독립 시험용 Home Assistant를 준비하세요. 플러그에서 메시지가 들어오면 [예제 설정](../../examples/config.json)을 `local/config.json`에 복사합니다. 기기 브로커와 Home Assistant에 연결할 연동 브로커의 주소를 입력하고, 확인한 기기만 남기세요. 컨테이너에 `local` 폴더를 읽기 전용으로 연결하고 인증 파일을 읽을 권한을 부여하세요. MQTT 5를 지원하는 브로커와 Home Assistant의 MQTT 통합이 필요합니다.

- `source`는 `dwd.v1/<기기 키>/iot-server/` 아래의 등록, 상태, 시간 동기화 메시지만 읽습니다. 명령을 사용할 때만 `dwd.v1/iot-server/<기기 키>`에 쓰기 권한을 부여하세요.
- `destination`은 `homeassistant/status`를 구독하고 기기 등록 정보와 측정값을 보냅니다. `control`을 켜면 해당 기기의 `set` 토픽도 구독합니다. 플러그 계정에는 이 토픽의 쓰기 권한을 주지 마세요.
- `instance`와 `alias`를 바꾸면 Home Assistant에 같은 기기가 두 번 등록될 수 있습니다. 기존 통계와 중복되지 않는지 확인하세요.
- `ttl`은 측정값의 유효 시간입니다. 기기에서 측정 시각을 보내지 않으면 수신 시각을 기준으로 삼습니다. 시간이 지나면 Home Assistant에 `unavailable`로 표시됩니다. `poll`은 어댑터의 조회 간격이며 0으로 두면 조회하지 않습니다. 두 값은 모두 초 단위입니다.
- `control`과 `sync_clock`은 기본적으로 꺼져 있습니다. 모델과 펌웨어가 확인되고 최근 전원 상태를 받았을 때만 제어할 수 있습니다. 명령을 보낸 뒤 10초 안에 응답이 없으면 재시도 없이 `unconfirmed`가 1 늘어납니다. **제어를 켜면 Home Assistant에서 추가 확인 없이 전원이 바뀝니다.**

```sh
dawon2mqtt check -c local/config.json
docker compose up -d --build
docker compose exec adapter dawon2mqtt status --health /tmp/health.json
```

`docker compose down`으로 종료해도 브로커에 Discovery 메시지가 남을 수 있습니다. 상태 파일에는 기기 별칭, 모델, 펌웨어, 최근 측정값과 진단 정보가 들어 있습니다. 외부에 공유하지 마세요.

## 상태 확인과 백업

설치한 환경에서 다음 명령을 실행합니다.

```sh
dawon2mqtt dashboard --demo
dawon2mqtt profile --device B530W --firmware 2.01.58
dawon2mqtt simulate --seconds 259200 --size 2
```

첫 명령으로 데모를 연 뒤 Ctrl+C로 종료하세요. 두 번째 명령으로 모델과 펌웨어에 따라 어떤 기능을 쓸 수 있는지 확인합니다. 마지막 명령은 가상 시계로 72시간 동안의 동작을 재현합니다. 실제로 72시간 동안 기기 연결을 관찰하는 시험과는 다릅니다.

실행 중인 수집기는 별도 터미널에서 `dawon2mqtt dashboard --health health.json`으로 확인합니다. 같은 PC에서만 열고 프록시에 노출하지 마세요. 수집기가 상태 파일을 15초 이상 갱신하지 않으면 `GET /status` 응답에서 측정값이 사라집니다. Docker에서 실행하는 수집기의 상태 파일을 호스트에서 읽으려면 쓰기 가능한 전용 폴더를 `/state`에 연결한 뒤 아래와 같이 실행하세요. 인증 파일과 분리하고 UID 1000에만 쓰기를 허용하세요.

```sh
dawon2mqtt serve -c /config/config.json --health /state/health.json --state /state/checkpoint.json
```

Compose의 `healthcheck` 경로도 `/state/health.json`으로 맞추세요. `--state`로 지정한 파일에는 기기별 마지막 측정 시각과 모델 불일치 여부만 저장합니다. 수집기를 다시 시작하면 측정값과 제어 권한은 복원되지 않습니다. 기기가 측정 시각을 보내지 않으면 재시작 전에 받은 데이터와 중복되는지 알 수 없습니다. 기기 목록을 바꾸면 `--state`에 새 경로를 지정하세요.

```sh
dawon2mqtt backup -c local/config.json --output local/backup.json
dawon2mqtt restore -c local/backup.json --output local/review.json
dawon2mqtt check -c local/review.json
```

복원할 때는 새 파일을 지정하세요. 백업에는 기기 키와 연결 주소가 들어 있으므로 비공개로 관리하세요. 인증 파일은 백업에 포함되지 않습니다.

## 누적 전력량 검증하기

`dawon2mqtt audit --mode total --baseline 10.5`에 기기 한 대의 측정값을 표준 입력으로 한 줄씩 전달합니다. `at`은 기기의 측정 시각, `seen`은 수집기의 수신 시각입니다. 두 값 모두 유닉스 시간으로 초 단위입니다.

```jsonl
{"at":1800000000,"seen":1800000001,"field":"energy","unit":"kWh","value":"10.50003"}
{"at":1800000001,"seen":1800000002,"field":"power","unit":"W","value":25}
```

- 기본값인 `unknown`에서는 합계를 계산하지 않습니다. 누적값임을 확인했다면 `total`, 구간별 사용량이라면 `delta`를 선택하세요. 누적값의 감소 폭이 0.1 Wh 이하면 반올림 차이일 수 있어 이전 값을 기준으로 계산합니다. 감소 폭이 더 크거나 시각이 충돌하면 계산을 보류합니다.
- `baseline`은 기존 통계의 마지막 누적값입니다. `review`가 나오면 같은 계량기인지, 단위와 기준점이 맞는지, 빠지거나 겹친 구간이 없는지 확인하세요. Home Assistant의 통계는 변경하지 않습니다.
- 사용량은 연속된 두 소비전력 측정값의 평균으로 추정합니다. 측정 간격이 120초나 설정한 유효 시간 중 하나라도 넘으면 해당 구간은 계산에서 뺍니다. 수신 간격을 20개 이상 기록하면 최근 최대 256개의 95백분위수에 1.5를 곱해 유효 시간을 추천합니다. 추천 범위는 60~3,600초이며 실제 설정은 바뀌지 않습니다.
- 진단 JSON의 `bridge` 항목에는 최신 전원 상태와 소비전력만 담깁니다. 별도 전달이나 자동 제어는 하지 않습니다. 미확인 에너지 필드와 추정치는 HA Discovery에도 추가하지 않습니다.
