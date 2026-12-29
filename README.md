# Dawon2MQTT

[한국어](README.ko.md) · [Quickstart](docs/en/quickstart.md) · [Compatibility](docs/en/onboarding.md) · [Discussions](https://github.com/lteawoo/dawon2mqtt/discussions) · [B530-W MQTT trial](docs/en/local-trial.md) · [HA migration](docs/en/migration.md)

[![CI](https://github.com/lteawoo/dawon2mqtt/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/lteawoo/dawon2mqtt/actions/workflows/ci.yml) · Python 3.11+ · [Apache-2.0](LICENSE)

Dawon2MQTT reads reports from Dawon Wi-Fi plugs over MQTT and publishes their states and measurements to Home Assistant using MQTT Discovery. The local dashboard shows the latest readings and gaps in reporting.

> **Experimental** · You need access to a broker that already receives compatible reports. Dawon2MQTT cannot import plugs from SmartThings or a vendor account. Keep working plugs connected to their current service.

## Device profiles

| Model | Firmware | What the adapter can do |
| --- | --- | --- |
| B530-W | Including 2.01.58 | Read compatible reports only. No Wi-Fi setup or relay control. |
| B530-WE, B540-WE | Unverified | Read compatible reports only. |
| B540-W | 1.01.24 | Read by default. [Lab setup](docs/en/operations.md) is experimental. Polling, clock replies and control require a matching registration and explicit opt-in. |
| B540-W | Other or unknown | Read compatible reports only. |
| M130 series and other models | Any | Unsupported. |

These are software profiles. Tests use simulated devices, isolated brokers and Home Assistant. Pairing, measurement accuracy and relay control still need hardware verification. [Check your setup before connecting a plug](docs/en/onboarding.md).

## Try the dashboard

No plug, broker or Home Assistant instance is needed. From a [fresh checkout and virtual environment](docs/en/quickstart.md#offline-demonstration), build the bilingual UI with Node.js 24 and pnpm 11.

```sh
pnpm --dir frontend install --frozen-lockfile --ignore-scripts
pnpm --dir frontend build
python -m pip install .
dawon2mqtt profile --device B530W --firmware 2.01.58
dawon2mqtt dashboard --demo
```

`passive` is the result of an offline profile lookup. Open [the demo](http://127.0.0.1:8766/) on the same computer. Select **Device setup → Check plug compatibility** to [simulate a disconnect and recovery](docs/en/onboarding.md#check-compatibility). Press Ctrl+C to stop.

![Demo dashboard showing simulated devices and readings](docs/en/dashboard.png)

The strip, wall switch and meter are simulated. The adapter has no Zigbee or Matter transport.

## Using the adapter

- [Add sample devices](docs/en/quickstart.md#add-devices-from-a-local-file) and [check the configuration](docs/en/quickstart.md#before-starting-the-collector) before starting the collector.
- [Connect a test broker](docs/en/operations.md) and review [MQTT permissions](docs/architecture/README.md). Keep polling, clock replies and control off during evaluation.
- [Understand readings and recovery](docs/en/operations.md#checking-energy). Fields expire independently. A fresh 0 W is valid. Estimates and unverified energy fields stay out of Home Assistant energy statistics.
- [Review the test coverage](docs/en/quickstart.md#preview-checklist) and rehearse recovery with sample data.

## Contributing

[Report compatibility](https://github.com/lteawoo/dawon2mqtt/issues/new?template=compatibility.yml) · [Development and tests](CONTRIBUTING.md) · [Report a security issue privately](SECURITY.md)

An independent community project, unaffiliated with the manufacturer.
