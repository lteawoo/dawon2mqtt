# Testing B530-W 2.01.58 MQTT input

[한국어](../ko/local-trial.md) · [Onboarding](onboarding.md) · [HA migration](migration.md)

**Wi-Fi setup and local server provisioning remain unverified on this firmware.** This test starts after the device connects to MQTT. Leave active devices and their server settings intact.

## Evidence

- [DawonWiFiOutletToHA](https://github.com/sugarkub/DawonWiFiOutletToHA) reports a working PM-B530-W without specifying the firmware.
- [PowerManagerConfig 1.0.0](https://github.com/SeongSikChae/PowerManagerConfig/releases/tag/v1.0.0) tested 2.01.58 on an M130. Provisioning and server responses can differ by model.
- The [example implementation](https://github.com/sugarkub/DawonWiFiOutletToHA/blob/main/dawon_to_ha.py) uses a shared B5X identifier and derives energy from power. A native cumulative kWh field remains unverified.

## Disposable receiver

Install the CLI using the [quickstart](quickstart.md). Run from the repository root in an isolated Linux environment. The device key is synthetic. Setup refuses to overwrite an existing `trial` directory. The broker listens on loopback by default.

```sh
dawon2mqtt init-trial --device DAWONDNS-B530_W-000000000001 --firmware 2.01.58 --topic-model B5X
export D2M_UID=$(id -u) D2M_GID=$(id -g)
docker compose -f compose.trial.yaml up -d --build
docker compose -f compose.trial.yaml exec -T trial-adapter dawon2mqtt protocol-check --health /tmp/health.json
```

Before any messages arrive, expect `receiving: false` and exit code 1. `--topic-model B5X` selects the trial MQTT username and topic prefix only. Omit it to use the configured device key. Actual device credentials and authentication still need verification.

| Stage | Trial criteria |
| --- | --- |
| `dwd.v1/<device key>/iot-server/register/json` | `msg.o=rg` with model `/3/0/1` and firmware `/3/0/3` in `msg.e`. Expect `PM-B530-W` or `B530_W` with `2.01.58`, allowing a leading V. B5X alone is ambiguous. |
| `notify/json` | Same prefix, `msg.o=n`, fresh relay `/100/0/31` and power in watts `/100/0/11`. Both `false` and zero watts are valid. |
| Reconnect | Require registration and both readings again after the receiver reconnects to the broker. Conflicting identity invalidates previous readings. |

Whether this firmware includes its version in registration or requires replies or polling remains unknown. `protocol-check` checks only versioned devices. Control, polling and time sync stay disabled even after a match. Remove disposable credentials when finished.

```sh
docker compose -f compose.trial.yaml down -v
```

## Compare a candidate counter

Compare one field on one device with a separate cumulative kWh reference, in chronological order. Timestamps are in seconds. This example uses synthetic pairs.

```sh
dawon2mqtt counter-check <<'EOF'
{"unit":"Wh","value":1200,"at":1,"reference_kwh":1.2,"reference_at":1}
{"unit":"Wh","value":1201,"at":2,"reference_kwh":1.201,"reference_at":2}
{"unit":"Wh","value":1202,"at":3,"reference_kwh":1.202,"reference_at":3}
EOF
```

Use a fixed unit of Wh or kWh. Allow up to three seconds between paired observations and a difference of 0.1 Wh. `consistent_sample` requires at least three pairs, two joint increases and no decreases. Investigate any drops or missing observations. The check never creates sensors or changes statistics.
