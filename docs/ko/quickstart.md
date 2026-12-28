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

실물 플러그의 최초 연결이나 제어는 아직 검증되지 않았습니다. 현재 사용 중인 기기를 초기화하지 마세요. [독립 시험망 안내](../../README.ko.md#독립-시험망)와 [보안 주의사항](../../SECURITY.md)을 먼저 확인하세요.
