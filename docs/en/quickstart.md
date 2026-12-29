# Quickstart

[Home](../../README.md) · [한국어](../ko/quickstart.md) · [Compatibility](onboarding.md) · [Lab and recovery](operations.md)

## Offline demonstration

```sh
git clone https://github.com/lteawoo/dawon2mqtt.git
cd dawon2mqtt
```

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

Open [the dashboard](http://127.0.0.1:8766/) on the same computer. Compare the readings from a plug with the individual relay states on a four-outlet strip or a two-gang switch. The strip, switch and standalone meter are simulated examples only. See [device profiles](../../README.md#device-profiles) for hardware support. Open Diagnostics to check broker connections and model support. A reading of 0 W means the plug reported zero. A dash means there is no current reading. Press Ctrl+C in the terminal to stop the demo. Run `dawon2mqtt dashboard --demo --legacy` to try the original configuration wizard.

For the original Korean setup wizard, run `dawon2mqtt dashboard --demo --legacy`. Its **설정 미리보기** tab generates a configuration preview in your browser. It never applies changes.

## Before starting the collector

Run this from the collector’s working directory as its service account. Use the same paths as `serve`. Omit `--state` if you do not use checkpoints.

```sh
dawon2mqtt doctor -c config.json --health health.json --state state.json
```

The command reads local files only. It returns exit code 1 and recovery hints under `issues` when a check fails. Review the counts for relay control, polling and clock replies before starting. A successful result does not verify MQTT login, actual writes or device activity. The example configuration deliberately references missing credentials.

- **source / destination** — Check password files and CA certificates for the device broker and Home Assistant broker respectively.
- **outputs** — Use dedicated files in writable folders. Both `doctor` and `serve` reject symbolic links, hard-linked output files and collisions with the setup backup, lock, broker list or temporary `.next` paths.
- **state** — Preserve the old checkpoint. Restore the matching configuration or select a new checkpoint path after changing devices. Run the check again before restarting.

## Add devices from a local file

After building the UI, stop the demo. Run these commands from the repository root with a fresh, private `local` directory.

```sh
python -c "from pathlib import Path; Path('local').mkdir(mode=0o700, exist_ok=True)"
dawon2mqtt dashboard --setup-config local/practice.json --inventory integration/config.json --ui-dir frontend/dist
```

1. Open the [dashboard](http://127.0.0.1:8766/) and open **Device setup** to select a sample device. The inventory is an adapter configuration file. The dashboard reads the list locally without scanning the network or pairing devices.
2. Review the selection and save within five minutes. The first save copies broker and instance settings from the inventory. Later saves apply reviewed device and broker changes. New devices start in passive mode even if the inventory enables control. If the files change, reload and review again.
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

This example creates a local broker and a sample inventory. It never configures a physical B530-W.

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

### Check a local image offline

From the repository root, build the image with network access for dependencies. Run the check with networking disabled. The output should include `"action": "keep"` and `"passed": true`. This starts no collector and needs no configuration volume.

```sh
docker build -t dawon2mqtt:local .
docker run --rm --read-only --network none dawon2mqtt:local onboard --device B530-W --firmware 2.01.58 --scenario reconnect
```

| Symptom | Check |
| --- | --- |
| No compatibility guide | Rebuild the frontend before installing the Python package. Omit `--legacy` and open the local dashboard instead of the standalone HTML file. |
| No devices found | Check [incoming reports](onboarding.md#check-the-report-path) and allow time for a new sample. |
| A dash instead of 0 W | Check collector freshness and the measurement age. A dash does not indicate a powered-off plug. |
| Broker connection only | Confirm a new per-device reading before connecting a test Home Assistant instance. |

## Connections and unlinking

The dashboard is read-only by default. Use a private directory and start with `--setup-config`. In **Device setup → New MQTT connection**, enter a name, host, port and optional account. Remote brokers require a PEM CA certificate. Demo mode never accepts credentials.

**Add connection** immediately creates the server-side profile and credential files without contacting a broker. Select a profile and devices, review the projected entity count, then save. Restart the service to load the file. Before editing, the setup screen refreshes the inventory file every 15 seconds. **Recheck** reloads it immediately. **Recent status changes** shows up to 60 observations from the current tab, cleared on reload.

Uncheck a registered device to review unlinking. This does not switch power. Stop the old collector before cleanup and review removals before another save replaces the backup. Change brokers separately from unlinking. Restore only rolls back the last configuration file. Profiles, external rules and deleted HA entries have separate lifecycles.

Start with `dawon2mqtt dashboard --setup-config local/config.json` to save both brokers, even with no devices. Only devices already reporting to the device broker can be observed. In a second terminal run

```sh
dawon2mqtt discover -c local/config.json --output local/found.json --seconds 180
```

Choose a new output file. The observer subscribes only to registration and notification messages, ignoring retained and duplicate deliveries. Registration can supply firmware. Silent devices will not appear during this window. No reset or power change is needed.

Reopen the dashboard with `--inventory local/found.json`. Recheck as the file changes. New devices are passive. Preview retired HA Discovery entries with `dawon2mqtt cleanup -c local/config.json` before optionally adding `--apply-cleanup`.

## Preview checklist

### Evidence by capability

**Verified** requires direct evidence from the physical model and firmware. **Tested** covers an isolated software test. **Experimental** means an opt-in implementation still needs hardware validation. **Unsupported** means the adapter does not implement that operation. **Unknown** means the available evidence cannot establish compatibility. No feature below has reached Verified.

| Model and firmware | Capability | Evidence |
| --- | --- | --- |
| B530-W 2.01.58 | Parse synthetic registration and reports for relay state, W, V, A and power factor | Tested |
| B530-W 2.01.58 | Initial setup, relay commands, polling and clock replies | Unsupported |
| B530-W 2.01.58 | Direct reporting, timing, accuracy and simultaneous vendor app access | Unknown |
| B530-WE and B540-WE | Receive-only profile with unverified firmware compatibility | Unknown |
| B540-W 1.01.24 | Setup and opt-in control, polling and clock replies | Experimental |
| Simulated B530-W and B540-W | MQTT Discovery, field expiry and reconnect | Tested |
| All models | Meaning and units of `/100/0/21` | Unknown |
| All models | Publishing inferred energy to HA statistics | Unsupported |

A SmartThings export can help check timing and counter behavior. It cannot establish that the plug emits compatible `register` or `notify` packets. Keep working devices on their existing servers. Use only synthetic data for public examples.

### Check sparse measurements offline

`dawon2mqtt simulate --interval 600 --seconds 3600 --size 1` sends synthetic reports to an in-memory test adapter every ten virtual minutes. Omitting `--interval` runs the original outage scenario.

For a single device, pipe one JSON object per line into `dawon2mqtt audit --mode total`. Use `total` only for a known cumulative kWh stream. Use `unknown` otherwise. Both timestamps are Unix seconds.

```jsonl
{"field":"power","unit":"W","at":100,"seen":101,"value":0}
{"field":"power","unit":"W","at":100,"seen":701,"value":0}
{"field":"power","unit":"W","at":1300,"seen":1301,"value":210}
```

`timing` counts three observations and two measurements. Maximum observation and measurement gaps are 600 and 1200 seconds respectively. The gap exceeds 120 seconds, so `power_coverage` is 0 and `estimated_kwh` is null. Coverage is the fraction of time integrated between the first and last accepted power readings. With fewer than two readings it is null. The live adapter starts a new interval when switching between device and receipt timestamps.

In total mode, `counter_decreases` counts downward steps between accepted readings. `possible_rounding` counts readings up to 0.0001 kWh below the running maximum, including the supplied baseline. The cause remains unknown. A device clock ahead by up to 20 seconds or a reversal of observation time keeps migration on hold. Larger clock leads invalidate the input.

### Rehearse recovery

Use a private, empty directory for the output files. From the project root, create `local/` if needed. These commands run without a broker and never operate a relay. Choose new filenames each time.

```sh
dawon2mqtt profile --device B530-W --firmware 2.01.58
dawon2mqtt backup -c examples/config.json --output local/preview-backup.json
dawon2mqtt restore -c local/preview-backup.json --output local/preview-restored.json
dawon2mqtt check -c local/preview-restored.json
```

The profile should report `passive`. This confirms the software policy only. The sample refers to fictional credential files. Supply your own test paths before running `doctor` or starting a collector.

| Scenario | What the offline tests cover | Still needs hardware |
| --- | --- | --- |
| B530-W 2.01.58 | Simulated registration, relay state, zero watts, voltage, current and power factor | Actual reporting cadence, accuracy and broker compatibility |
| MQTT reconnect | Stable Discovery IDs, expiry per field, timestamp replay rejection with a matching checkpoint | Broker settings and device reconnect behavior |
| Multiple channels | Separate state topics and availability for two synthetic relays | Device protocol and control |

Only live, non-retained reports qualify. A device publishing exclusively with RETAIN will stay silent here. Reports without timestamps use receipt time. Identical values alone cannot distinguish a new sample from a duplicate. Keep energy statistics on the original source.

For a migration rehearsal, use a separate test broker, instance name and Home Assistant. Check each unit and timestamp against the original source before considering a switch. If reports stop, stop the test collector and leave the original integration running. The backup contains configuration only. Preserve credential files, certificates and a matching checkpoint separately. Keep aliases and the instance name stable when restoring the same installation.
