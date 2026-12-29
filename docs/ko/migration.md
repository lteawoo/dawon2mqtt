# Home Assistant 이전 전 오프라인 점검

[처음으로](../../README.ko.md) · [English](../en/migration.md) · [호환성](onboarding.md) · [복구](operations.md)

`migration`으로 기존 MQTT 콘센트의 전원 스위치, 소비전력, 누적 전력량을 그대로 유지할 수 있는지 점검합니다. 프로그램이 보낼 Discovery 메시지를 메모리에서 만듭니다. 브로커에 접속하거나 인증 파일을 읽지 않고, 기기와 Home Assistant 설정도 변경하지 않습니다. 사용 중인 플러그의 연결은 그대로 두세요.

```sh
dawon2mqtt migration -c examples/config.json
```

기존 설정 목록을 생략하면 종료 코드 1과 `baseline_required`가 표시됩니다. 현재 버전에서 생성하는 엔티티 종류는 설정 파일의 기기 순서대로 확인할 수 있습니다. 결과에는 기기 식별자가 포함되지 않습니다.

## 가상 콘센트 한 대로 연습하기

이전할 설정을 `local/candidate.json`에 저장하세요.

```json
{
  "instance": "lab",
  "source": {"host": "localhost", "port": 1883},
  "destination": {"host": "localhost", "port": 1884},
  "devices": [
    {"alias": "desk", "name": "Example", "key": "DAWONDNS-B530_W-000000000001", "expected_firmware": "2.01.58"}
  ]
}
```

기존 설정 목록은 `local/current-ha.json`에 저장하세요. 예제에서는 비교하기 쉽게 두 파일의 식별자를 맞춰 두었습니다. 실제 환경에서는 새 설정을 복사하지 말고, 기존 기기의 키, MQTT Discovery 메시지, 엔티티 등록 정보와 통계에서 직접 확인한 값을 사용하세요. 파일은 공개하지 마세요.

```json
{
  "desk": {
    "key": "DAWONDNS-B530_W-000000000001",
    "firmware": "2.01.58",
    "old_publishing": false,
    "new_publishing": false,
    "relay": {
      "entity_id": "switch.example_outlet",
      "unique_id": "dawon2mqtt_lab_desk_relay",
      "state_topic": "dawon2mqtt/lab/desk/relay",
      "command_topic": "dawon2mqtt/lab/desk/set"
    },
    "power": {
      "entity_id": "sensor.example_power",
      "statistic_id": "sensor.example_power",
      "unique_id": "dawon2mqtt_lab_desk_power",
      "state_topic": "dawon2mqtt/lab/desk/power",
      "unit_of_measurement": "W",
      "state_class": "measurement"
    },
    "energy": {
      "entity_id": "sensor.example_energy",
      "statistic_id": "sensor.example_energy",
      "unique_id": "dawon2mqtt_lab_desk_energy",
      "state_topic": "dawon2mqtt/lab/desk/energy",
      "unit_of_measurement": "kWh",
      "state_class": "total_increasing"
    }
  }
}
```

```sh
dawon2mqtt migration -c local/candidate.json --baseline local/current-ha.json
```

B530-W 2.01.58의 예상 결과는 종료 코드 1과 `ready: false`입니다. 소비전력 센서는 지원하지만 전원 상태는 읽기 전용이라 제어 토픽이 없습니다. 누적 전력량도 지원하지 않습니다. 식별자를 같게 설정해도 지원 기능은 바뀌지 않습니다.

## 결과 해석

| 결과 | 확인할 내용 |
| --- | --- |
| `invalid_config` 또는 `invalid_baseline` | 기기를 한 대 이상 지정하고 두 파일의 기기 별칭을 일치시키세요. 목록에는 별칭마다 한 항목만 작성하세요. 중복 JSON 키는 허용되지 않습니다. |
| `device_key`, `firmware_mismatch` 또는 `firmware_control` | 별칭에 연결된 실제 기기와 펌웨어를 확인하세요. 버전 앞의 V는 빼고 입력하세요. `expected_firmware`를 지정하면 수신만 가능합니다. |
| `old_publisher_active`, `candidate_already_publishing` 또는 `overlapping_publishers` | 두 발행 여부는 운영 브로커에 데이터를 보내는지 나타냅니다. 보조 수집기도 포함하세요. 같은 엔티티에 두 곳에서 동시에 발행하지 마세요. 점검 중에는 기존 발행을 유지하세요. |
| `publisher_status_unknown` | 기존 경로와 새 경로의 실제 발행 여부를 따로 확인하세요. 확인하지 못한 항목은 생략하세요. 이 명령은 브로커 상태를 직접 조회하지 않습니다. |
| `changed_*` 또는 `duplicate_*` | 기기별 고유 ID와 상태·제어 토픽이 서로 뒤바뀌거나 중복되지 않았는지 확인하세요. |
| `statistic_id`, `unit` 또는 `state_class` | 엔티티 ID를 통계 ID로 사용하는 기본 Recorder 구성과 W·kWh 단위를 기준으로 검사합니다. 별도 매핑은 따로 확인하세요. |
| `read_only` 또는 `unsupported` | 새 경로에서 필요한 제어나 측정값을 제공하지 못합니다. 기존 경로를 유지하세요. |

종료 코드 0은 설정 대조가 끝났다는 의미입니다. 독립 시험용 Home Assistant에서 실제 엔티티 ID와 통계 연속성, 제어 결과를 추가로 확인하세요. 기존 연결 정보는 복구용으로 보관하세요. 이후 전환에 실패하면 새 발행을 중단한 뒤 기존 발행을 복원하세요. 누적 계량값의 빈 구간을 추정치로 채우지 마세요.
