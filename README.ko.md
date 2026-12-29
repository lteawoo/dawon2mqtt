# Dawon2MQTT

[English](README.md) · [빠른 시작](docs/ko/quickstart.md) · [초기 연결과 호환성](docs/ko/onboarding.md) · [질문과 토론](https://github.com/lteawoo/dawon2mqtt/discussions) · [B530-W 수신 시험](docs/ko/local-trial.md) · [HA 전환 점검](docs/ko/migration.md)

[![CI](https://github.com/lteawoo/dawon2mqtt/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/lteawoo/dawon2mqtt/actions/workflows/ci.yml) · Python 3.11+ · [Apache-2.0](LICENSE)

다원 Wi-Fi 플러그의 전원 상태와 측정값을 MQTT로 받아 Home Assistant에 자동 등록합니다. 관리 화면에서 기기별 최근 측정값과 수신이 끊긴 구간을 확인할 수 있습니다.

> **시험 버전** · 플러그가 이미 호환 형식으로 데이터를 보내고 있고, 그 MQTT 브로커에 접속할 수 있어야 합니다. SmartThings나 제조사 계정에서 기기를 가져올 수는 없습니다. 사용 중인 플러그는 기존 연결을 유지하세요.

## 지원 범위

| 모델 | 펌웨어 | 지원 기능 |
| --- | --- | --- |
| B530-W | 2.01.58 포함 | 호환 메시지 수신만 지원합니다. Wi-Fi 초기 설정과 전원 제어는 지원하지 않습니다. |
| B530-WE, B540-WE | 미확인 | 호환 메시지만 받습니다. |
| B540-W | 1.01.24 | 기본값은 수신 전용입니다. [시험망에서 초기 설정](docs/ko/operations.md)을 시도할 수 있습니다. 주기적 조회·시각 동기화·전원 제어는 등록 메시지에서 모델과 펌웨어가 일치해야 하며 각각 별도로 켜야 합니다. |
| B540-W | 그 외 또는 미확인 | 호환 메시지만 받습니다. |
| M130 계열 등 나머지 모델 | 전체 | 지원하지 않습니다. |

표는 프로그램에 구현된 기능을 기준으로 합니다. 모의 기기와 독립 시험용 브로커, Home Assistant로 시험했습니다. 실물 기기의 초기 연결과 측정 정확도, 전원 제어는 아직 검증하지 않았습니다. [내 환경에서 가능한 작업 확인하기](docs/ko/onboarding.md)

## 관리 화면 둘러보기

플러그나 브로커, Home Assistant 없이도 데모를 볼 수 있습니다. [저장소를 내려받고 가상 환경을 활성화](docs/ko/quickstart.md#데모-실행)한 뒤 Node.js 24와 pnpm 11로 한국어·영어 화면을 빌드하세요.

```sh
pnpm --dir frontend install --frozen-lockfile --ignore-scripts
pnpm --dir frontend build
python -m pip install .
dawon2mqtt profile --device B530W --firmware 2.01.58
dawon2mqtt dashboard --demo
```

`passive`는 입력한 모델의 지원 범위를 조회한 결과입니다. 같은 컴퓨터에서 [데모](http://127.0.0.1:8766/)를 열고 **기기 설정 → 내 플러그 연결 방법 확인**을 선택하세요. 가상 기기로 [연결이 끊겼다가 복구되는 과정](docs/ko/onboarding.md#연결-방법-확인하기)을 볼 수 있습니다. 종료하려면 터미널에서 Ctrl+C를 누르세요.

![모의 기기와 측정값을 표시한 관리 화면](docs/ko/dashboard.png)

화면의 멀티탭·벽 스위치·전력계는 가상 기기입니다. Zigbee와 Matter 기기는 연결할 수 없습니다.

## 사용 안내

- [예제 기기 추가](docs/ko/quickstart.md#파일에서-기기-추가하기) 후 수집기를 시작하기 전에 [설정 점검](docs/ko/quickstart.md#수집기를-시작하기-전)을 실행하세요.
- [시험용 브로커 연결](docs/ko/operations.md)과 [MQTT 접근 권한](docs/architecture/README.md)을 확인하세요. 처음에는 주기적 조회·시각 동기화·전원 제어를 꺼 두세요.
- [누적 전력량 검증](docs/ko/operations.md#누적-전력량-검증하기) 방법을 확인하세요. 측정값은 항목마다 따로 만료되며 최근에 수신한 0 W는 유효합니다. 사용량 추정치와 의미가 확인되지 않은 전력량은 Home Assistant 에너지 통계에 넣지 않습니다.
- [시험 범위](docs/ko/quickstart.md#시험-전-확인)를 확인하고 예제 설정으로 백업과 복원을 연습하세요.

## 참여하기

[호환성 제보](https://github.com/lteawoo/dawon2mqtt/issues/new?template=compatibility.yml) · [개발과 테스트](CONTRIBUTING.md) · [보안 문제 비공개 제보](SECURITY.md)

제조사와 무관한 독립 커뮤니티 프로젝트입니다.
