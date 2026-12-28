# Dawon2MQTT

[한국어](README.ko.md) · [Quickstart](docs/en/quickstart.md) · [Architecture](docs/architecture/README.md) · [Security](SECURITY.md)

Dawon2MQTT reads reports from compatible Dawon Wi-Fi plugs and sends measurements to Home Assistant through MQTT Discovery. The local dashboard shows the last reading, its age and any gaps in the data.

**Experimental.** Tests use simulated plugs, isolated MQTT brokers and Home Assistant. Pairing, relay control and measurement accuracy still need testing on real hardware. This is an independent community project.

## Try the dashboard

Use a Python 3.11+ virtual environment in the project root. For the English and Korean dashboard, build the UI before installing from source. Use Node.js 24 and pnpm 11. If you skip the first two commands, the CLI and the original Korean dashboard still work.

```sh
pnpm --dir frontend install --frozen-lockfile --ignore-scripts
pnpm --dir frontend build
python -m pip install .
```

```sh
dawon2mqtt check -c examples/config.json
dawon2mqtt dashboard --demo
```

Open [the local dashboard](http://127.0.0.1:8766/) on the same computer. The demo needs no devices or broker. Stop it with Ctrl+C. To open the original MQTT setup wizard, run `dawon2mqtt dashboard --demo --legacy`.

## Add plugs from a local file

Use the [setup guide](docs/en/quickstart.md#add-plugs-from-a-local-file) to try adding two sample plugs. The dashboard can only save changes when you specify `--setup-config`. Review your selection before saving. You can undo the last save before restarting the collector.

## Device profiles

| Profile | Behavior |
| --- | --- |
| B530-W, B530-WE, B540-WE | Reads compatible MQTT reports only. Initial setup and relay commands are unsupported, including on B530-W 2.01.58. |
| B540-W | Reads reports by default. The experimental profile requires model and firmware 1.01.24 in the registration message before polling, clock replies or relay commands can be enabled. |
| M130 and other models | Unsupported. A matching version string alone cannot establish compatibility. |

The adapter expects an explicitly configured plug that already reports to a compatible broker. It cannot import devices from vendor accounts or SmartThings. Zigbee, Matter and multi-outlet strips are outside the current scope.

- Relay state, power, voltage, current and power factor expire independently. A fresh zero reading remains valid.
- The dashboard estimates energy from power readings and shows how much time it skipped. Estimates and unverified meter fields never enter Home Assistant energy statistics.
- The sample configuration disables polling, clock replies and control. Keep these defaults during evaluation.
- **Do not reset a working plug.** Experimental provisioning changes Wi-Fi and server settings and can break existing app links, automations and history.

## Development

```sh
python -m unittest discover -s tests -q
dawon2mqtt simulate --seconds 3600 --size 2
```

The simulation advances a virtual clock. It does not run a real-time soak test. The fixture in `integration/ha.py` requires a disposable, loopback-only environment. Never run it against an operational Home Assistant instance.

See the [English quickstart](docs/en/quickstart.md) or [한국어 빠른 시작](docs/ko/quickstart.md) for details. Licensed under [Apache-2.0](LICENSE).
