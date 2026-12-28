# 빠른 시작

Python 3.11 이상이 필요합니다. 내려받은 저장소의 최상위 폴더에서 실행하세요. Windows PowerShell에서는 두 번째 줄을 `.venv\Scripts\Activate.ps1`로 바꾸세요.

```sh
python -m venv .venv
. .venv/bin/activate
```

한영 관리 화면을 포함하려면 Node.js 24와 pnpm 11로 먼저 화면을 빌드하세요. 앞의 두 명령을 건너뛰어도 CLI와 기존 한국어 화면을 사용할 수 있습니다.

```sh
pnpm --dir frontend install --frozen-lockfile --ignore-scripts
pnpm --dir frontend build
python -m pip install .
```

```sh
dawon2mqtt check -c examples/config.json
dawon2mqtt profile --device B530W --firmware 2.01.58
dawon2mqtt dashboard --demo
```

설정 검사 결과에서 기기 2대와 제어 허용 0대를 확인하세요. 프로필 조회는 기기에 접속하지 않으며 B530W 2.01.58은 `passive`로 표시됩니다.

같은 컴퓨터에서 [관리 화면](http://127.0.0.1:8766/)을 열고 플러그를 선택하세요. 전력, 전압, 마지막 수신 시각을 확인할 수 있습니다. 0 W는 플러그가 보고한 값이 0이라는 뜻입니다. 유효한 값이 없으면 대시로 표시합니다. 데모는 실물 기기나 브로커가 필요 없습니다. 종료하려면 터미널에서 Ctrl+C를 누르세요.

기존 설정 도구를 열려면 `dawon2mqtt dashboard --demo --legacy`를 실행하세요. **설정 준비** 탭에서 MQTT 설정을 미리 볼 수 있습니다. 기기나 서버 설정은 바뀌지 않습니다.

## 읽기 전용 상태 API

`dawon2mqtt dashboard --demo`를 실행하고 같은 컴퓨터에서 [상태 API](http://127.0.0.1:8766/api/v1/status)를 엽니다. 실제 계측값은 `--demo` 대신 `--health /path/to/health.json`을 지정하면 됩니다. 로그인 기능이 없으므로 외부에 포트를 열지 마세요.

- `GET /api/v1/status`는 규격 버전 1, 제품 ID `dawon`, 모의 데이터 여부, 보고 시각, 유효 상태, 브로커 연결과 기기별 계측 항목을 반환합니다. 기기 ID는 로컬 별칭입니다. 기기 이름과 계측값은 공유하지 마세요. 인증 정보, 토픽 키, 원본 메시지는 응답에서 제외합니다.
- `source`는 기기 브로커, `destination`은 Home Assistant 브로커입니다. 목적지 연결만 끊겼다면 로컬 계측값은 계속 표시합니다.
- 항목마다 상태, 값, 단위와 마지막 수신 시각을 제공합니다. 시각은 유닉스 초이며 만료 여부는 측정값의 경과 시간을 따릅니다. 실제 0 W는 숫자 0으로, 미수신과 만료는 `null`로 표시합니다.
- 보고 파일이 없거나 읽을 수 없으면 HTTP 200과 함께 `stale: true`, 빈 기기 목록을 반환합니다. 연결 상태는 각각 `waiting`, `error`입니다. 실제 보고서는 15초 후 만료되고 모의 데이터는 유지됩니다.

- 각 기기에는 펌웨어, 유효 시간(`ttl`), 모델 일치 여부와 계측 요약(`meter`)이 포함됩니다. 추정 사용량은 계산에 포함한 시간과 제외한 공백을 함께 확인하세요. 최근 수신 간격의 95백분위와 최댓값은 초 단위입니다. `counts`는 수집기 시작 이후의 메시지 및 항목별 처리 건수입니다.

기존 `/status`도 계속 사용할 수 있습니다. 직접 빌드한 단일 HTML 화면을 보려면 `dawon2mqtt dashboard --demo --ui-dir frontend/dist`를 실행하세요. 해당 폴더의 `index.html`만 `/`에서 열 수 있습니다. 파일이 바뀌면 진단 화면 서버를 다시 시작하세요.

실물 플러그의 최초 연결이나 제어는 아직 검증되지 않았습니다. 현재 사용 중인 기기를 초기화하지 마세요. [독립 시험망 안내](../../README.ko.md#독립-시험망)와 [보안 주의사항](../../SECURITY.md)을 먼저 확인하세요.

## 패키지와 Docker

화면 빌드 후 `python -m pip wheel . --no-deps`를 실행하면 관리 화면이 포함된 패키지가 만들어집니다. 설치 후 실행할 때는 Node.js가 필요 없습니다. Docker는 별도 빌드 단계에서 화면을 만들고 기본적으로 수집기만 실행합니다. 컨테이너의 수집 결과를 보려면 호스트의 비공개 폴더를 컨테이너에 연결하고 수집기와 상태 검사 경로를 함께 바꾸세요. 호스트에서 `--health`로 같은 파일을 지정해 관리 화면을 실행하세요. 8766 포트는 외부에 열지 마세요.
