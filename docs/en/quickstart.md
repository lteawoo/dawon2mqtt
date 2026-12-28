# Quickstart

## Offline demonstration

Use Python 3.11 or later. Run these commands from a fresh checkout. The activation command below is for POSIX shells. In Windows PowerShell use `.venv\Scripts\Activate.ps1`.

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install .
dawon2mqtt check -c examples/config.json
dawon2mqtt profile --device B530W --firmware 2.01.58
dawon2mqtt dashboard --demo
```

Expect two configured devices, zero enabled command profiles and a `passive` result. The example uses fictitious endpoints and IDs. Validation checks structure only. A profile lookup performs no device discovery.

Open [the dashboard](http://127.0.0.1:8766/) locally. **기기** displays plug readings. **연결 진단** shows broker and message status. **설정 준비** previews configuration in your browser. Close the preview with Ctrl+C. No real device is required.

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
