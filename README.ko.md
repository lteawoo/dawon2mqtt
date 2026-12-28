# Dawon2MQTT

[English](README.md) · [빠른 시작](docs/ko/quickstart.md) · [구조](docs/architecture/README.md) · [보안](SECURITY.md)

다원 Wi-Fi 플러그가 보내는 계측값을 MQTT로 받아 Home Assistant에 등록합니다. 관리 화면에서 마지막 측정값과 수신 시각을 확인할 수 있습니다.

**시험 버전입니다.** 모의 플러그와 격리된 MQTT·Home Assistant 환경에서 검증했습니다. 실물 플러그의 최초 연결, 전원 제어, 계측 정확도는 아직 확인하지 못했습니다. 제조사와 무관한 독립 프로젝트입니다.

## 관리 화면 둘러보기

저장소 최상위 폴더에서 Python 3.11 이상 가상 환경을 활성화하세요. 한영 관리 화면을 포함하려면 Node.js 24와 pnpm 11로 먼저 화면을 빌드하세요. 앞의 두 명령을 건너뛰어도 CLI와 기존 한국어 화면을 사용할 수 있습니다.

```sh
pnpm --dir frontend install --frozen-lockfile --ignore-scripts
pnpm --dir frontend build
python -m pip install .
```

```sh
dawon2mqtt check -c examples/config.json
dawon2mqtt dashboard --demo
```

같은 컴퓨터에서 [관리 화면](http://127.0.0.1:8766/)을 엽니다. 모의 데이터로 동작하므로 플러그나 브로커가 없어도 됩니다. 종료하려면 Ctrl+C를 누르세요. 기존 설정 도구는 `dawon2mqtt dashboard --demo --legacy`로 열 수 있습니다.

## 파일에서 플러그 추가하기

[설정 안내](docs/ko/quickstart.md#파일에서-플러그-추가하기)를 따라 예제 플러그 두 개를 추가해 보세요. `--setup-config`로 파일을 지정해야 관리 화면에서 설정을 저장할 수 있습니다. 선택한 기기를 검토한 뒤 저장하고, 수집기를 다시 시작하기 전에 마지막 저장을 취소할 수 있습니다.

## 지원 범위

| 모델 | 지원 기능 |
|---|---|
| B530-W, B530-WE, B540-WE | 호환 MQTT 메시지만 받습니다. 최초 설정과 전원 제어는 지원하지 않습니다. B530-W 2.01.58도 동일합니다. |
| B540-W | 기본은 읽기 전용입니다. 등록 메시지에 모델과 펌웨어 1.01.24가 모두 확인되면 주기 조회, 시각 동기화, 전원 제어를 선택할 수 있습니다. |
| M130 등 다른 모델 | 지원하지 않습니다. 펌웨어 버전이 같아도 기종에 따라 동작이 다릅니다. |

- 호환 브로커로 데이터를 보내는 Wi-Fi 플러그가 필요합니다. 제조사 계정이나 SmartThings에서 기기를 가져오는 기능은 없습니다. Zigbee, Matter, 멀티탭은 지원하지 않습니다.
- 전원 상태, 소비전력, 전압, 전류, 역률은 각각 유효 시간이 다를 수 있습니다. 0 W는 정상 측정값입니다.
- 사용량을 추정할 때는 측정이 끊긴 구간을 제외합니다. 추정치와 단위가 불확실한 값은 Home Assistant 에너지 통계에 보내지 않습니다.
- **사용 중인 플러그를 초기화하지 마세요.** 서버를 바꾸면 기존 앱 연결과 자동화가 끊기고 이력이 사라질 수 있습니다. 실물 시험은 부하를 연결하지 않은 여분의 플러그로만 진행하세요.

## 독립 시험망

이미 설정 모드인 여분 기기와 연결된 PC에서 `dawon2mqtt identify`로 설정 AP 주소를 읽을 수 있습니다. 기본 호스트는 192.168.43.1입니다. 필요하면 `--host 192.168.4.1`을 사용합니다. 설정값을 쓰지 않습니다. 이 응답은 펌웨어 호환성을 보증하지 않습니다.

별도 Linux 시험 서버의 프로젝트 폴더에서 다음 명령을 실행합니다. 키는 실제 모델과 12자리 소문자 설정 AP MAC에 맞춰야 합니다.

```sh
dawon2mqtt init-trial --device DAWONDNS-B540_W-000000000002
export D2M_UID=$(id -u) D2M_GID=$(id -g)
docker compose -f compose.trial.yaml up -d --build
docker compose -f compose.trial.yaml exec trial-adapter dawon2mqtt status --health /tmp/health.json
```

시험 브로커는 기본적으로 `127.0.0.1:21886`에서만 연결을 받습니다. 실제 기기를 시험할 때는 별도 네트워크를 사용하세요. 시험 기기 외의 접근을 차단한 뒤 `D2M_BIND`에 시험망 IP 주소를 지정하고 다시 시작합니다. 이 브로커는 통신을 암호화하지 않으므로 인터넷에 공개하지 마세요. 기존 브로커의 설정은 그대로 두고 `trial` 폴더는 비공개로 관리하세요.

Linux 시험 브로커는 암호를 tmpfs에서 생성합니다. 예전 trial 폴더는 재사용하지 마세요. 브로커를 중지하면 플러그와 관찰자 암호가 바뀌어 플러그를 다시 설정해야 할 수 있습니다. 수집기 인증 파일은 공유 tmpfs가 마운트된 동안만 유지됩니다.

아래 명령은 **B540-W 펌웨어 1.01.24** 전용입니다. 시험용 플러그의 설정 AP에 PC를 연결하세요. 시험망에서 브로커 이름을 IP 주소로 변환할 수 있어야 합니다. 기기 키를 다시 입력한 뒤 2.4 GHz Wi-Fi 이름과 암호, 시험 브로커의 플러그 전용 암호를 차례로 입력합니다. 전용 암호는 컨테이너 내부 `/run/d2m/plug.txt`에 있습니다. 설정 과정의 통신도 암호화되지 않으므로 실제 집에서 쓰는 Wi-Fi 암호는 입력하지 마세요.

```sh
dawon2mqtt pair --device DAWONDNS-B540_W-000000000002 --firmware 1.01.24 --broker meter.lan --port 21886
```

브로커에 연결됐다는 표시만으로는 플러그가 값을 보내는지 알 수 없습니다. 서버에서 `status`를 다시 실행하고 `devices → plug` 아래의 `firmware`, `current`, `age_s`를 확인하세요. 시험 환경에서는 전원 제어와 주기 조회가 꺼져 있습니다. `docker compose -f compose.trial.yaml down`으로 서버를 종료해도 플러그의 기존 연결 설정은 복원되지 않습니다.

## Home Assistant에 연결하기

플러그에서 메시지가 들어오면 [예제 설정](examples/config.json)을 `local/config.json`에 복사합니다. 기기용 브로커와 Home Assistant용 브로커 주소를 입력하고 확인한 기기만 남기세요. 컨테이너에 `local` 폴더를 읽기 전용으로 연결하고 인증 파일을 읽을 권한을 부여하세요. MQTT 5를 지원하는 브로커와 Home Assistant의 MQTT 통합이 필요합니다.

- `source`는 `dwd.v1/<기기 키>/iot-server/` 아래의 등록, 상태, 시간 동기화 메시지만 읽습니다. 명령을 사용할 때만 `dwd.v1/iot-server/<기기 키>`에 쓰기 권한을 부여하세요.
- `destination`은 `homeassistant/status`를 구독하고 기기 등록 정보와 측정값을 보냅니다. `control`을 켜면 해당 기기의 `set` 토픽도 구독합니다. 플러그 계정에는 이 토픽의 쓰기 권한을 주지 마세요.
- `instance`와 `alias`를 바꾸면 Home Assistant에 같은 기기가 두 번 등록될 수 있습니다. 기존 통계와 중복되지 않는지 확인하세요.
- `ttl`은 측정값의 유효 시간입니다. 기기에서 측정 시각을 보내지 않으면 수신 시각을 기준으로 삼습니다. 시간이 지나면 Home Assistant에 `unavailable`로 표시됩니다. `poll`은 어댑터의 조회 간격이며 0으로 두면 조회하지 않습니다. 두 값은 모두 초 단위입니다.
- `control`과 `sync_clock`은 기본적으로 꺼져 있습니다. 모델과 펌웨어가 확인되고 최근 전원 상태를 받았을 때만 제어할 수 있습니다. 명령을 보낸 뒤 10초 안에 응답이 없으면 재시도 없이 `unconfirmed`가 1 늘어납니다. **제어를 켜면 Home Assistant에서 추가 확인 없이 전원이 바뀝니다.**

```sh
docker compose up -d --build
docker compose exec adapter dawon2mqtt status --health /tmp/health.json
```

상태 파일에는 기기 별칭, 모델, 펌웨어, 최근 측정값과 진단 정보가 들어 있습니다. 외부에 공유하지 마세요.

## 로컬 진단과 설정 준비

설치한 환경에서 다음 명령을 실행합니다.

```sh
dawon2mqtt dashboard --demo
dawon2mqtt profile --device B530W --firmware 2.01.58
dawon2mqtt simulate --seconds 259200 --size 2
```

첫 명령은 가상 기기를 표시합니다. 두 번째 명령은 모델과 펌웨어에 맞는 기능을 확인합니다. 마지막 명령은 가상 시간으로 72시간을 재현합니다.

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

복원할 때는 새 파일을 지정하세요. 백업에는 기기 키와 연결 주소가 들어 있으므로 비공개로 관리하세요. 인증 파일은 백업에 포함되지 않습니다.

## 계측 검토

`dawon2mqtt audit --mode total --baseline 10.5`에 기기 한 대의 측정값을 표준 입력으로 한 줄씩 전달합니다. at과 seen은 기기와 수신 시각을 나타내는 유닉스 초입니다.

```jsonl
{"at":1800000000,"seen":1800000001,"field":"energy","unit":"kWh","value":"10.50003"}
{"at":1800000001,"seen":1800000002,"field":"power","unit":"W","value":25}
```

- 기본값인 `unknown`에서는 합계를 계산하지 않습니다. 누적값임을 확인했다면 `total`, 구간별 사용량이라면 `delta`를 선택하세요. 누적값이 0.1 Wh 이하로 줄어들면 반올림 차이일 수 있어 이전 값을 기준으로 계산합니다. 감소 폭이 더 크거나 시각이 충돌하면 계산을 보류합니다.
- `baseline`은 기존 통계의 마지막 누적값입니다. `review`가 나오면 같은 계량기인지, 단위와 기준점이 맞는지, 빠지거나 겹친 구간이 없는지 확인하세요. Home Assistant의 통계는 변경하지 않습니다.
- 전력 추정치는 인접한 두 표본의 평균을 사용합니다. 유효 시간과 120초 중 더 짧은 값보다 긴 구간은 제외합니다. 최근 최대 256개 간격 중 20개 이상일 때 95백분위의 1.5배를 60~3600초로 제한한 참고값을 제공합니다. 실제 만료 시간은 자동 변경하지 않습니다.
- 진단 JSON의 `bridge` 항목에는 최신 전원 상태와 소비전력만 담깁니다. 별도 전달이나 자동 제어는 하지 않습니다. 미확인 에너지 필드와 추정치는 HA Discovery에도 추가하지 않습니다.

## 검증

`python -m unittest discover -s tests -q`로 로컬 테스트를 실행합니다. integration/ha.py는 시뮬레이터입니다. 루프백만 허용한 폐기용 HA 컨테이너에서만 실행할 수 있습니다. 운영 HA에서 실행하지 마세요.
