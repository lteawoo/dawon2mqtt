# Connecting a plug

[Home](../../README.md) · [한국어](../ko/onboarding.md) · [Quickstart](quickstart.md) · [Lab and recovery](operations.md)

**B530-W 2.01.58** has a reader for compatible MQTT reports. The adapter cannot set up its Wi-Fi or broker. Whether a local broker can coexist with the vendor service remains unknown.

## Choose a starting point

| What you have | Next step |
| --- | --- |
| No spare plug | [Run the demo](quickstart.md#offline-demonstration) and [add sample devices](quickstart.md#add-devices-from-a-local-file). |
| Readings only in a vendor app, SmartThings or Home Assistant | Keep the existing integration. A displayed wattage does not establish that compatible MQTT messages are available. |
| An authorized test broker receiving Dawon messages | [Check the report path](#check-the-report-path), then [build an inventory](quickstart.md#connections-and-unlinking). |
| A spare B540-W on 1.01.24 | Review the [isolated lab procedure](operations.md#isolated-lab) only if you can restore its original settings. |

## Check the report path

1. Check the exact model on the label and the firmware in the app. Keep the `-W` and `-WE` suffixes distinct.
2. `dawon2mqtt profile --device B530W --firmware 2.01.58` returns `passive`. This offline lookup uses your input and never contacts a device.
3. If you have permission to subscribe on a test broker, `discover` can listen for live messages on these topics. Each plug has its own `<key>`.

```text
dwd.v1/<key>/iot-server/register/json
dwd.v1/<key>/iot-server/notify/json
```

`discover` validates registration or measurement messages and writes a local inventory. It ignores messages marked retained or duplicate. If the inventory is empty, check subscription permissions and the reporting interval. Leave the plug connected.

| Feature | Scope |
| --- | --- |
| `--inventory`, `--setup-config` | Local inventory and adapter configuration files. |
| `identify` | Contacts a spare plug already in setup mode to read its setup MAC address. Verify model and firmware separately. |
| `pair` | Overwrites Wi-Fi and server settings on a lab B540-W. You supply the firmware version (1.01.24). Never use this on a working installation. |
| Home Assistant MQTT Discovery | Registers entities from the collector's messages. It leaves the plug's network settings unchanged. |

## What public reports establish

- The [local B540-W project](https://github.com/byjjoon/dawon-smartplug-local) describes 1.01.24 on a different model.
- The [unofficial AIPM API](https://github.com/bsy0318/Dawon-PowerManager) reports testing B530-W on 1.01.34 through the vendor service. Local provisioning remains unverified.
- In this [firmware analysis](https://github.com/SeongSikChae/Biz.Bizadm.PowerManager/issues/27), 2.01.58 refers to the M130-W. The analysis did not include device control tests.

## Report compatibility

[Share your findings](https://github.com/lteawoo/dawon2mqtt/issues/new?template=compatibility.yml) with the exact model, firmware and the steps you observed. Documentation and simulations are welcome. There is no need to reset or switch a plug to file a report.

For hardware reports, distinguish **settings accepted → broker login → fresh readings → readings after reconnect → original settings restored**. Report coexistence with the existing app, relay control and cumulative energy units separately.

Omit device keys, MAC addresses, Wi-Fi names, endpoints, credentials, real readings and raw logs. [Report security issues privately](../../SECURITY.md).
