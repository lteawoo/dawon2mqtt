"""Disposable network only. The two plugs below are software fixtures."""

import asyncio
import json
import os
import tempfile
from pathlib import Path

if set(os.listdir("/sys/class/net")) != {"lo"} or not os.environ.get("D2M_LAB"):
    raise SystemExit("requires an isolated test network")
import paho.mqtt.client as mqtt
from homeassistant import bootstrap, core


async def check():
    with tempfile.TemporaryDirectory() as wd:
        Path(wd, "configuration.yaml").write_text("homeassistant: {}")
        h = core.HomeAssistant(wd)
        bootstrap.loader.async_setup(h)
        h.config.skip_pip = True
        plug = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, protocol=mqtt.MQTTv31)
        seen = []
        try:
            assert await bootstrap.async_from_config_dict(
                {
                    "homeassistant": {
                        "name": "Test",
                        "latitude": 0,
                        "longitude": 0,
                        "elevation": 0,
                        "unit_system": "metric",
                        "time_zone": "UTC",
                    }
                },
                h,
            )
            await h.async_start()
            flow = await h.config_entries.flow.async_init("mqtt", context={"source": "user"})
            flow = await h.config_entries.flow.async_configure(
                flow["flow_id"],
                {
                    "broker": "127.0.0.1",
                    "port": 21883,
                    "other_settings": {"set_client_cert": False, "set_ca_cert": "off"},
                },
            )
            assert flow["type"] == "create_entry"
            await h.async_block_till_done()
            keys = ["DAWONDNS-B530_W-000000000001", "DAWONDNS-B540_W-000000000002"]

            def send(key, kind, op, fields):
                data = {
                    "sid": "12",
                    "msg": {"o": op, "e": [{"n": n, "sv": str(v)} for n, v in fields.items()]},
                }
                plug.publish(f"dwd.v1/{key}/iot-server/{kind}/json", json.dumps(data))

            def incoming(c, u, m):
                key = m.topic.rsplit("/", 1)[-1]
                body = json.loads(m.payload)["msg"]
                seen.append((key, body["o"]))
                if body["o"] == "e":
                    send(key, "notify", "n", {"/100/0/31": body["e"][0]["sv"]})

            plug.on_message = incoming
            plug.on_connect = lambda c, *_: c.subscribe("dwd.v1/iot-server/+")
            await asyncio.to_thread(plug.connect, "127.0.0.1", 21884, 20)
            plug.loop_start()
            await asyncio.sleep(1)
            # Shared namespace alone cannot identify hardware. Synthetic only.
            family = "DAWONDNS-B5X-000000000003"
            send(family, "register", "rg", {"/3/0/1": "B5X", "/3/0/3": "2.01.58"})
            send(family, "notify", "n", {"/100/0/11": "99", "/100/0/31": "true"})
            for key in keys:
                send(
                    key,
                    "register",
                    "rg",
                    {
                        "/3/0/1": key.split("-")[1],
                        "/3/0/3": "1.01.24" if key == keys[1] else "2.01.58",
                    },
                )
                send(key, "timesync", "tisyn", {})
                send(
                    key,
                    "notify",
                    "n",
                    {
                        "/100/0/31": "true",
                        "/100/0/1": "221.0",
                        "/100/0/2": 0.5,
                        "/100/0/3": "0.83",
                        "/100/0/11": "0" if key == keys[0] else "91.7",
                        "/100/0/21": "77",
                    },
                )
            await asyncio.sleep(6)

            def states():
                return {
                    s.entity_id: s.state
                    for s in h.states.async_all()
                    if any(x in s.entity_id for x in ("desk", "work", "spare"))
                }

            print("states", states(), flush=True)
            assert len(states()) == 10
            assert float(states()["sensor.desk_power"]) == 0
            assert float(states()["sensor.work_power"]) == 91.7
            assert float(states()["sensor.work_factor"]) == 83
            assert states()["binary_sensor.desk_relay"] == "on"
            assert states()["switch.work_relay"] == "on"
            send(family, "register", "rg", {"/3/0/1": "PM-B530-W", "/3/0/3": "V2.01.58"})
            send(
                family,
                "notify",
                "n",
                {"/100/0/11": "14.25", "/100/0/31": "false", "/100/0/21": "44"},
            )
            await asyncio.sleep(4)
            assert len(states()) == 12, states()
            assert float(states()["sensor.spare_power"]) == 14.25
            assert states()["binary_sensor.spare_relay"] == "off"
            assert float(states()["sensor.desk_power"]) == 0
            assert not any("energy" in name for name in states())
            send(family, "notify", "n", {"/3/0/3": "1.01.24", "/100/0/11": "55"})
            await asyncio.sleep(1)
            assert states()["sensor.spare_power"] == "unavailable", states()
            await h.services.async_call(
                "switch", "turn_off", {"entity_id": "switch.work_relay"}, blocking=True
            )
            await asyncio.sleep(2)
            assert states()["switch.work_relay"] == "off"
            assert all(key == keys[1] for key, _ in seen)
            assert set("rew") <= {op for _, op in seen}
            print("command echoed, passive device received no messages", flush=True)
            await asyncio.sleep(31)
            assert all(v == "unavailable" for v in states().values()), states()
            print("stale state check passed", flush=True)
        finally:
            plug.disconnect()
            plug.loop_stop()
            await h.async_stop()


asyncio.run(check())
