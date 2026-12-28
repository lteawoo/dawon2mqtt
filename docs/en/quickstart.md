# Quickstart

## Offline demonstration

Use Python 3.11 or later. Run these commands from a fresh checkout. The activation command below is for POSIX shells. In Windows PowerShell use `.venv\Scripts\Activate.ps1`.

```sh
python -m venv .venv
. .venv/bin/activate
```

For the English and Korean dashboard, build the UI before installing from source. Use Node.js 24 and pnpm 11. If you skip the first two commands, the CLI and the original Korean dashboard still work.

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

Expect two configured devices, zero enabled command profiles and a `passive` result. The example uses fictitious endpoints and IDs. Validation checks structure only. A profile lookup performs no device discovery.

Open [the dashboard](http://127.0.0.1:8766/) on the same computer. Compare the readings from a plug with the individual relay states on a four-outlet strip or a two-gang switch. The strip, switch and standalone meter are simulated examples only. See [device profiles](../../README.md#device-profiles) for hardware support. Open Diagnostics to check broker connections and model support. A reading of 0 W means the plug reported zero. A dash means there is no current reading. Press Ctrl+C in the terminal to stop the demo.

For the original Korean setup wizard, run `dawon2mqtt dashboard --demo --legacy`. Its **설정 준비** tab generates a configuration preview in your browser. It never applies changes.

## Add devices from a local file

After building the UI, stop the demo. Run these commands from the repository root with a fresh, private `local` directory.

```sh
python -c "from pathlib import Path; Path('local').mkdir(mode=0o700, exist_ok=True)"
dawon2mqtt dashboard --setup-config local/practice.json --inventory integration/config.json --ui-dir frontend/dist
```

1. Open the [dashboard](http://127.0.0.1:8766/) and open **Device setup** to select a sample device. The inventory is an adapter configuration file. The dashboard reads the list locally without scanning the network or pairing devices.
2. Review the selection and save within five minutes. The first save copies broker and instance settings from the inventory. Later saves keep existing settings and add only the selected devices. New devices start in passive mode even if the inventory enables control. If the files change, reload and review again.
3. Undo the last save to restore the previous file. Undoing the first save removes the newly created file. The dashboard keeps one unencrypted backup beside the target and checks that the saved file still matches before restoring it.

For your own plugs, prepare an inventory using [the example](../../examples/config.json) with verified topic keys, unique aliases and your broker settings. Use a different target from the practice file. By default the dashboard checks local settings and any referenced CA or password files. Add `--check-connections` to test TCP and, if configured, TLS at startup. This does not test MQTT login or publish messages. To see measurements, pass `--health` with a separate collector report.

Saving only changes a file. Restart the collector separately with the saved configuration. If the device list changes, use a fresh `--state` path and keep the previous checkpoint for rollback.

## Read-only status API

Run `dawon2mqtt dashboard --demo` and open [the status endpoint](http://127.0.0.1:8766/api/v1/status). For local measurements, replace `--demo` with `--health /path/to/health.json`. Keep this unauthenticated server on the same computer. Do not forward its port.

- `GET /api/v1/status` returns schema 1 with the product ID `dawon`, demo flag, report time, freshness, broker connections and device fields. Device IDs use local aliases. Names and readings are private. The response excludes broker credentials, topic keys and raw messages.
- `source` and `destination` are the device and Home Assistant brokers. A disconnected destination does not invalidate local readings.
- `kind` identifies the device type. Synthetic strips, switches and meters have `simulated: true`. Use the field `id` and `channel` together for multi-channel data. For example, the first outlet has `id` set to `relay` and `channel` set to `"1"`. The strip's total power field has no channel.
- Each field has its own status, value, unit and last receipt time in Unix seconds. The measurement age governs expiration. Only current readings have values. A real reading of 0 W is numeric zero. Missing or expired readings use `null`.
- Missing and unreadable reports return HTTP 200 with `stale: true`, no devices and connection states `waiting` and `error`, respectively. A live report expires after 15 seconds. Demo values stay fixed.
- Device details include firmware, expiry interval (`ttl`) and model conflicts. Devices with power readings can include a `meter` summary. The summary shows estimated energy, time covered and gaps excluded. Recent report intervals include the 95th percentile and maximum in seconds. The top-level `counts` summarize messages and fields processed since startup.

The original `/status` endpoint is still available. To preview a trusted, self-contained build, run `dawon2mqtt dashboard --demo --ui-dir frontend/dist` after building the frontend. Only its `index.html` is served at `/`. The server does not expose other files from that directory. Restart the dashboard after changing the build.

## Isolated test broker

For a Linux test environment with Docker Compose, create a disposable broker and adapter from the project root as an ordinary user.

```sh
dawon2mqtt init-trial --device DAWONDNS-B530_W-000000000001
export D2M_UID=$(id -u) D2M_GID=$(id -g)
docker compose -f compose.trial.yaml up -d --build
docker compose -f compose.trial.yaml exec trial-adapter dawon2mqtt status --health /tmp/health.json
docker compose -f compose.trial.yaml down
```

The generated `trial/` folder holds settings and the access policy. On Linux, Compose generates disposable credentials on tmpfs. Stopping the broker invalidates the plug and observer passwords. Adapter credentials last while the shared tmpfs is mounted. Do not reuse an older trial directory. The broker uses plaintext MQTT on loopback port 21886. Leave this binding unchanged. Wait for connections before checking status. No physical device is expected.

## Receiving reports from a compatible broker

Only proceed if a test device is already sending compatible reports. No physical device is qualified yet. Keep the existing installation unchanged.

1. Copy [the example](../../examples/config.json) to `local/config.json`. Keep only your test device. Supply the exact topic key, stable alias and dedicated broker accounts. Use separate CA and password files accessible to UID 1000 under the read-only `/config` mount.
2. Leave `poll` at zero, `control` and `sync_clock` false. Restrict the [MQTT topics](../architecture/README.md). Use a disposable Home Assistant instance with MQTT configured on the destination broker.
3. Run `dawon2mqtt check -c local/config.json`, then `docker compose up -d --build`. Inspect the result with `docker compose exec adapter dawon2mqtt status --health /tmp/health.json`. Confirm each field appears in `current` and check its age. Broker connectivity alone is insufficient.
4. Stop with `docker compose down`. Previously retained Discovery topics can remain on the destination broker.

Read the [security guidance](../../SECURITY.md) before using experimental settings.

## Packages and Docker

After building the UI, run `python -m pip wheel . --no-deps`. The wheel includes the dashboard and requires only Python at runtime. Docker builds the dashboard in a separate Node stage. The default container runs the collector only. To use the dashboard with a container, mount a private host directory for the report, update the collector and health check paths together, and start the dashboard on the host with `--health` pointing to the shared file. Keep port 8766 private.
