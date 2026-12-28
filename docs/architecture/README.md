# How the adapter works

```text
device data → source MQTT → adapter → destination MQTT → Home Assistant
                                ↓
                           health file → local dashboard
```

The adapter uses separate MQTT 5 client connections. The trial configuration uses different accounts on the same test broker. Discovery and measurements travel to the destination only. The local dashboard reads the health file and cannot issue relay commands.

## Device profiles

Profiles describe a device's type, channel layout and available measurements. The dashboard groups fields by device. When a measurement belongs to a specific channel, its identity includes both its field ID and channel. For example, the demo strip has four separate relay states and a single power reading for the entire device.

The [profile registry](../../dawon2mqtt/profiles.py) maps each supported model to its fields and protocol paths. `CAPABILITIES` defines measurement units and limits. A field without a channel keeps its original key, such as `power`. The first outlet on the simulated strip has the internal key `1:relay`. The status API exposes these parts separately as `channel` and `id`.

Only [listed Wi-Fi plugs](../../README.md#device-profiles) have a protocol mapping. The demo strip, wall switch and standalone meter illustrate how profiles work without adding a hardware mapping. Never infer command support from a displayed field.

## Topic boundaries

| Account | Read | Write |
| --- | --- | --- |
| Source receiver | `dwd.v1/<key>/iot-server/{register,notify,timesync}/json` | None for passive use |
| Destination reporter | `homeassistant/status` | `dawon2mqtt/<instance>/` state and availability plus per-device Discovery configs |
| Plug | No commands for passive use | Its own register, notify and time messages only |

The braces denote three distinct topics. Replace placeholders before defining broker ACLs. Keep stable instance and alias values because they determine Discovery IDs. A renamed device can leave retained configuration behind.

Experimental active features need additional permissions. The receiver publishes to `dwd.v1/iot-server/<key>`. For relay control, only a trusted Home Assistant account should be allowed to publish to `dawon2mqtt/<instance>/<alias>/set`, and the reporter subscribes to this exact topic. Enabling control permits a physical power change without a second confirmation. The adapter ignores retained and duplicate commands. A timeout after ten seconds increments the unconfirmed counter.

## Freshness and restart

Each measurement uses its own source timestamp when available, otherwise its receipt time. A configured TTL expires a field independently. Losing the source connection clears live readings and pending commands. A registration that conflicts with the configured model pauses processing.

The optional `serve --state` checkpoint saves timestamp bounds and model conflicts for a specific device list. It does not restore readings or command authorization. Reports without timestamps cannot be deduplicated across a restart. With a stale health file, `GET /status` clears live values after 15 seconds. Keep these files private.

## Energy accounting

The adapter never assumes that raw field `/100/0/21` is a cumulative kWh reading. The offline `audit` command accepts one device per stream with one JSON object per line.

```jsonl
{"at":1800000000,"seen":1800000001,"field":"energy","unit":"kWh","value":"10.50003"}
{"at":1800000001,"seen":1800000002,"field":"power","unit":"W","value":25}
```

Both timestamps are Unix seconds. The default mode withholds energy changes. Use `--mode total` only for independently confirmed cumulative readings or `--mode delta` for known increments. With a cumulative baseline, a decrease of up to 0.1 Wh is flagged as possible rounding. Larger drops or ordering conflicts suspend the calculation. A review flag never triggers a Home Assistant statistics migration.

Power estimates use adjacent samples up to 120 seconds apart, further limited by the live TTL. Estimates and unclassified fields stay out of Discovery. The diagnostic `bridge` object contains current switch and power values for inspection. It does not forward them to another service.
