# Dawon2MQTT

[한국어](README.ko.md) · [Quickstart](docs/en/quickstart.md) · [Architecture](docs/architecture/README.md) · [Security](SECURITY.md)

Dawon2MQTT receives compatible Wi-Fi plug messages over MQTT and exposes individual measurements through Home Assistant MQTT Discovery. It includes a local diagnostic dashboard, an offline simulator and a tool for reviewing meter data.

**Experimental release candidate.** Software fixtures have been exercised with isolated MQTT brokers and Home Assistant. No physical plug, pairing flow, firmware or measurement scale has been validated. This is an independent community project.

## Try it offline

Use Python 3.11 or later in a virtual environment. From the repository root, run the following commands.

```sh
python -m pip install .
dawon2mqtt check -c examples/config.json
dawon2mqtt dashboard --demo
```

Open [the local dashboard](http://127.0.0.1:8766/) on the same computer. The interface is currently in Korean. The demo uses synthetic measurements and makes no device or broker connections. Stop it with Ctrl+C.

## Device profiles

| Profile | Behavior |
| --- | --- |
| B530-W, B530-WE, B540-WE | Passive receipt of compatible messages only. Initial setup and relay commands are unsupported, including on B530-W 2.01.58. |
| B540-W | Passive by default. The experimental profile requires model and firmware 1.01.24 in the registration message before polling, clock replies or relay commands can be enabled. |
| M130 and other models | Unsupported. A matching version string alone cannot establish compatibility. |

The adapter expects an explicitly configured plug that already reports to a compatible broker. It cannot import devices from vendor accounts or SmartThings. Zigbee, Matter and multi-outlet strips are outside the current scope.

- Relay state, power, voltage, current and power factor expire independently. A fresh zero reading remains valid.
- Unclassified energy fields are counted for diagnostics. Estimates stay out of Home Assistant energy statistics.
- The sample configuration disables polling, clock replies and control. Keep these defaults during evaluation.
- **Do not reset a working plug.** Experimental provisioning changes Wi-Fi and server settings and can break existing app links, automations and history.

## Development

```sh
python -m unittest discover -s tests -q
dawon2mqtt simulate --seconds 3600 --size 2
```

The simulation advances a virtual clock. It does not run a real-time soak test. The fixture in `integration/ha.py` requires a disposable, loopback-only environment. Never run it against an operational Home Assistant instance.

See the [English quickstart](docs/en/quickstart.md) or [한국어 빠른 시작](docs/ko/quickstart.md) for details. Licensed under [Apache-2.0](LICENSE).
