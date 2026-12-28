# 빠른 시작

Python 3.11 이상이 필요합니다. 내려받은 저장소의 최상위 폴더에서 실행하세요. Windows PowerShell에서는 두 번째 줄을 `.venv\Scripts\Activate.ps1`로 바꾸세요.

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install .
dawon2mqtt check -c examples/config.json
dawon2mqtt profile --device B530W --firmware 2.01.58
dawon2mqtt dashboard --demo
```

설정 검사 결과에서 기기 2대와 제어 허용 0대를 확인하세요. 프로필 조회는 기기에 접속하지 않으며 B530W 2.01.58은 `passive`로 표시됩니다.

같은 컴퓨터에서 [진단 화면](http://127.0.0.1:8766/)을 엽니다.

- **기기**에서 모의 계측값과 마지막 수신 시각을 확인합니다.
- **연결 진단**에서 두 브로커의 연결 상태와 제외한 메시지 수를 확인합니다.
- **설정 준비**에서 읽기 전용 설정을 미리 볼 수 있습니다. 예제 식별자는 가상 값이며 미리보기는 실제 기기에 적용되지 않습니다.

종료하려면 터미널에서 Ctrl+C를 누르세요. 이 데모는 모의 데이터로 동작하므로 실물 플러그나 브로커가 필요 없습니다.

## 읽기 전용 상태 API

`dawon2mqtt dashboard --demo`를 실행하고 같은 컴퓨터에서 [상태 API](http://127.0.0.1:8766/api/v1/status)를 엽니다. 실제 계측값은 `--demo` 대신 `--health /path/to/health.json`을 지정하면 됩니다. 로그인 기능이 없으므로 외부에 포트를 열지 마세요.

- `GET /api/v1/status`는 규격 버전 1, 제품 ID `dawon`, 모의 데이터 여부, 보고 시각, 유효 상태, 브로커 연결과 기기별 계측 항목을 반환합니다. 기기 ID는 로컬 별칭입니다. 기기 이름과 계측값은 공유하지 마세요. 인증 정보, 토픽 키, 원본 메시지는 응답에서 제외합니다.
- `source`는 기기 브로커, `destination`은 Home Assistant 브로커입니다. 목적지 연결만 끊겼다면 로컬 계측값은 계속 표시합니다.
- 항목마다 상태, 값, 단위와 마지막 수신 시각을 제공합니다. 시각은 유닉스 초이며 만료 여부는 측정값의 경과 시간을 따릅니다. 실제 0 W는 숫자 0으로, 미수신과 만료는 `null`로 표시합니다.
- 보고 파일이 없거나 읽을 수 없으면 HTTP 200과 함께 `stale: true`, 빈 기기 목록을 반환합니다. 연결 상태는 각각 `waiting`, `error`입니다. 실제 보고서는 15초 후 만료되고 모의 데이터는 유지됩니다.

기본 진단 화면과 `/status`는 계속 사용할 수 있습니다. 직접 빌드한 단일 HTML 화면을 보려면 `dawon2mqtt dashboard --demo --ui-dir frontend/dist`를 실행하세요. 해당 폴더의 `index.html`만 `/`에서 열 수 있습니다. 파일이 바뀌면 진단 화면 서버를 다시 시작하세요.

실물 플러그의 최초 연결이나 제어는 아직 검증되지 않았습니다. 현재 사용 중인 기기를 초기화하지 마세요. [독립 시험망 안내](../../README.ko.md#독립-시험망)와 [보안 주의사항](../../SECURITY.md)을 먼저 확인하세요.

## 관리 화면 시안

Node 24와 pnpm 11 환경에서 `frontend`로 이동해 `pnpm install --frozen-lockfile --ignore-scripts`와 `pnpm build`를 실행합니다. `frontend/dist/index.html`을 직접 열면 가상 데이터로 흐름형, 목록형, 카드형을 비교할 수 있습니다. 저장소 최상위에서 다음 명령으로 로컬 데모 API에 연결할 수 있습니다. 관리 서버를 외부에 공개하지 마세요.

```sh
dawon2mqtt dashboard --demo --ui-dir frontend/dist
```
