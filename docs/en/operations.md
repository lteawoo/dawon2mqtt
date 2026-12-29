# Lab setup and recovery

[Home](../../README.md) · [한국어](../ko/operations.md) · [Compatibility](onboarding.md) · [Quickstart](quickstart.md)

Already receiving reports? Skip to [Home Assistant](#home-assistant). To test without hardware, use the [loopback-only broker](quickstart.md#isolated-test-broker).

> **Physical setup is experimental and limited to a spare B540-W on 1.01.24.** Disconnect all loads and plan how to restore the original settings. Changing servers can break app access and automations or lose history. Never reset a working plug.

## Isolated lab

Verify the full model and firmware independently. With a spare plug already in setup mode, connect the setup computer to its access point. Run `dawon2mqtt identify` to read its setup MAC address. The default host is `192.168.43.1`. Use `--host 192.168.4.1` if appropriate. This query does not change settings or verify firmware.

On a separate Linux lab server, run the following from the project root as an ordinary user. Replace the example suffix with the setup MAC as twelve lowercase hexadecimal digits without separators.

```sh
dawon2mqtt init-trial --device DAWONDNS-B540_W-000000000002
export D2M_UID=$(id -u) D2M_GID=$(id -g)
docker compose -f compose.trial.yaml up -d --build
docker compose -f compose.trial.yaml exec trial-adapter dawon2mqtt status --health /tmp/health.json
```

The broker listens on `127.0.0.1:21886` by default. Only in an isolated lab, restrict inbound access to the test plug before setting `D2M_BIND` to the lab address and recreating the trial stack. MQTT is unencrypted. Keep it off the internet and keep `trial/` private. Leave existing brokers untouched.

Use a fresh trial directory. Linux credentials are generated on tmpfs. Stopping the broker invalidates plug and observer passwords and may require provisioning again. Collector credentials last while the shared tmpfs is mounted.

From the setup computer on the plug's access point, use the same device key and a broker name resolvable on the lab network. Confirm the key, then enter the dedicated 2.4 GHz lab Wi-Fi name, Wi-Fi password and plug password from `/run/d2m/plug.txt` inside the trial broker. Setup is unencrypted. Never enter home Wi-Fi credentials.

```sh
dawon2mqtt pair --device DAWONDNS-B540_W-000000000002 --firmware 1.01.24 --broker meter.lan --port 21886
```

Run the server-side `status` command again. Check `firmware`, `current` and `age_s` under `devices → plug`. A broker connection alone does not establish that readings are arriving. Control and polling are off. Stopping the stack with `docker compose -f compose.trial.yaml down` does not restore the original settings.

## Home Assistant

Once the test broker receives reports, follow [the configuration steps](quickstart.md#receiving-reports-from-a-compatible-broker) with disposable Home Assistant and MQTT 5. Review [topic permissions](../architecture/README.md).

- `source` reads registration, state and clock messages under the configured device key. Withhold write access to command topics during evaluation.
- `destination` subscribes to `homeassistant/status` and publishes Discovery and measurements. With `control` enabled it also subscribes to the relevant `set` topic. Deny plug accounts write access to this topic.
- Keep `instance` and `alias` stable to avoid duplicate entities or statistics.
- `ttl` expires each field independently, using arrival time if a device timestamp is absent. Expired fields become `unavailable`. `poll` sets the request interval. Both use seconds. Leave `poll` at zero.
- `control` and `sync_clock` default to false. Control requires a matching registration and fresh relay state. A missing reply after ten seconds increments `unconfirmed` without retrying. **Enabling control allows Home Assistant to switch power without another prompt.**

```sh
dawon2mqtt check -c local/config.json
docker compose up -d --build
docker compose exec adapter dawon2mqtt status --health /tmp/health.json
```

Keep the health file private. It contains device aliases, firmware, readings and diagnostics. Retained Discovery messages can outlive `docker compose down`.

## Status and backups

```sh
dawon2mqtt dashboard --demo
dawon2mqtt profile --device B530W --firmware 2.01.58
dawon2mqtt simulate --seconds 259200 --size 2
```

Stop the demo with Ctrl+C. The next command looks up a profile. The simulation advances a virtual clock by 72 hours. A real-time observation is a separate test.

Use `dawon2mqtt dashboard --health health.json` in another terminal to inspect a running collector. Keep the dashboard on loopback without a proxy. After 15 seconds without a health update, `/status` omits measurements. To read a Docker collector's report on the host, mount a private writable directory at `/state`. Keep credentials separate and allow writes only by UID 1000.

```sh
dawon2mqtt serve -c /config/config.json --health /state/health.json --state /state/checkpoint.json
```

Update the Compose health check to match `/state/health.json`. The checkpoint stores last measurement times and model mismatches. Readings and control permissions do not survive a restart. Without a device timestamp the collector cannot detect replays across restarts. Pick a new checkpoint path when changing the inventory.

```sh
dawon2mqtt backup -c local/config.json --output local/backup.json
dawon2mqtt restore -c local/backup.json --output local/review.json
dawon2mqtt check -c local/review.json
```

Restore to a new file. Backups contain private device keys and endpoints. Back up credential files separately.

## Checking energy

Feed one device's observations as individual lines on standard input to `dawon2mqtt audit --mode total --baseline 10.5`. Both `at` (measurement) and `seen` (arrival) use Unix seconds.

```jsonl
{"at":1800000000,"seen":1800000001,"field":"energy","unit":"kWh","value":"10.50003"}
{"at":1800000001,"seen":1800000002,"field":"power","unit":"W","value":25}
```

- Default `unknown` skips summation. Use `total` only for a verified cumulative meter or `delta` for interval usage. A drop of up to 0.1 Wh keeps the previous total as a rounding allowance. Larger drops or conflicting timestamps require review.
- `baseline` is the last recorded total. On `review`, check meter identity, units, gaps and overlapping intervals. The audit leaves Home Assistant statistics untouched.
- Estimates average consecutive power samples, skipping intervals above 120 seconds or the configured freshness limit. With at least 20 intervals, the suggested limit is 1.5 times the 95th percentile of the latest 256 intervals, bounded to 60–3,600 seconds. Suggestions never change configuration.
- The diagnostic `bridge` field contains only recent relay state and power. It forwards nothing and controls nothing. Estimated energy and unverified meter fields stay out of Discovery.
