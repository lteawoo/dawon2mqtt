"""No real model or transport is claimed by the additional demonstration profiles."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from dawon2mqtt.profiles import DEMO_PROFILES, MODELS, Field, Profile
from dawon2mqtt.protocol import Device, discovery, packet, profile
from dawon2mqtt.service import Adapter, configure
from dawon2mqtt.setup import Setup
from dawon2mqtt.status import example_devices, public_status
from dawon2mqtt.tools import Sink, simulate


class Profiles(unittest.TestCase):
    def setUp(self):
        self.inventory = Path(__file__).parents[1] / "integration/config.json"
        self.cfg = json.loads(self.inventory.read_bytes())
        self.cfg["devices"] = self.cfg["devices"][:1]

    def test_invalid_endpoints(self):
        for channel in ("", "a/+", "b#", ":", "one two"):
            with self.assertRaises(ValueError):
                Field("relay", channel)
        with self.assertRaises(ValueError):
            Field("energy")
        with self.assertRaises(ValueError):
            Profile("strip", (Field("relay", "1"), Field("relay", "1")))
        with self.assertRaises(ValueError):
            Profile("strip", (Field("relay", "1", "dup"), Field("relay", "2", "dup")))
        with self.assertRaises(ValueError):
            Profile("strip", (Field("relay", "1", "only"), Field("relay", "2")))

    def test_model_boundaries(self):
        for model in MODELS:
            device = Device("desk", "Desk", "DAWONDNS-" + model + "-000000000001")
            self.assertEqual(device.spec.kind, "plug")
            self.assertEqual(
                tuple(device.spec.by_key), ("relay", "power", "voltage", "current", "factor")
            )
            self.assertEqual(profile(model, "2.01.58"), "passive")
            self.assertEqual(
                profile(model, "1.01.24"), "experimental" if model == "B540_W" else "passive"
            )
        for kind in [*DEMO_PROFILES, "M130"]:
            self.assertEqual(profile(kind, "1.01.24"), "unsupported")
            with self.assertRaises(ValueError):
                Device("demo", "Example", f"DAWONDNS-{kind}-000000000001")
        for key in ("spec", "kind", "fields", "channel"):
            with self.assertRaises(TypeError):
                configure({**self.cfg, "devices": [{**self.cfg["devices"][0], key: "strip"}]})

    def test_existing_discovery_contract(self):
        d = configure(self.cfg)[0]
        topic, text = discovery(d, "demo/root", "power")
        self.assertEqual(topic, "homeassistant/sensor/demo_root_desk/power/config")
        data = json.loads(text)
        self.assertEqual(data["unique_id"], "demo_root_desk_power")
        self.assertEqual(data["state_topic"], "demo/root/desk/power")
        self.assertEqual(data["availability"][1]["topic"], "demo/root/desk/power/available")
        self.assertEqual(data["unit_of_measurement"], "W")
        self.assertNotIn("command_topic", data)

    def test_synthetic_channels(self):
        samples = list(example_devices(1800000000))
        strip, switch, meter = samples
        self.assertEqual(
            [f["channel"] for f in strip["fields"] if f["id"] == "relay"], ["1", "2", "3", "4"]
        )
        self.assertEqual([f["value"] for f in switch["fields"]], ["ON", "OFF"])
        self.assertEqual(meter["fields"][0]["value"], 0)
        self.assertTrue(all(not spec.paths for spec in DEMO_PROFILES.values()))
        self.assertTrue(all(d["simulated"] and d["model"] is None for d in samples))

    def test_health_cannot_select_a_profile(self):
        doc = simulate(30, 1)
        d = doc["devices"]["plug_1"]
        d.update(simulated=True, kind="strip", fields=["1:relay"], model="CUSTOM")
        d["values"]["1:relay"] = "ON"
        result = public_status(doc)["devices"][0]
        self.assertIsNone(result["model"])
        self.assertNotIn("simulated", result)
        self.assertTrue(result["model_conflict"])
        self.assertTrue(all("channel" not in f and f["value"] is None for f in result["fields"]))

    def test_independent_read_only_endpoints(self):
        # Replace the in-memory descriptor only. No wire address is assigned to a real product.
        fixture = Profile(
            "switch", (Field("relay", "1", "fixture-left"), Field("relay", "2", "fixture-right"))
        )
        now = 1800000000
        with patch.dict(MODELS, {"B530_W": fixture}), TemporaryDirectory() as tmp:
            setup = Setup(Path(tmp) / "config.json", self.inventory)
            view = setup.snapshot()
            candidate = next(d for d in view["devices"] if d["id"] == "desk")
            self.assertEqual(candidate["kind"], "switch")
            self.assertEqual(candidate["fields"], ["1:relay", "2:relay"])
            row = {"id": "desk", "fields": ["relay"]}
            request = {"action": "review", "revision": view["revision"], "devices": [row]}
            with self.assertRaises(ValueError):
                setup.transact(request)
            row["fields"] = candidate["fields"]
            setup.transact(request)
            setup.transact({**request, "action": "apply"})
            adapter = Adapter(json.loads(setup.target.read_bytes()), Sink(), Sink(), lambda: now)
            sent = []

            def record(topic, value, **kwargs):
                sent.append((topic, value))
                return adapter.dst

            adapter.dst.publish = record
            adapter.connect(adapter.src)
            adapter.connect(adapter.dst)
            d = adapter.devices[0]

            def feed(path, value):
                adapter.message(
                    adapter.src,
                    d.rx + "notify/json",
                    packet(1, "n", [{"n": path, "sv": value}]).encode(),
                )

            feed("fixture-left", True)
            now += 10
            feed("fixture-right", False)
            feed("/100/0/11", 12)
            self.assertEqual(adapter.count["accepted"], 2)
            configs = [json.loads(text) for topic, text in sent if topic.endswith("/config")]
            self.assertEqual(len(configs), 2)
            self.assertEqual(len({d["unique_id"] for d in configs}), 2)
            self.assertEqual(configs[0]["device"], configs[1]["device"])
            self.assertTrue(all("command_topic" not in c for c in configs))
            self.assertFalse(adapter.commands)
            self.assertIn((configs[0]["state_topic"], "ON"), sent)
            self.assertIn((configs[1]["state_topic"], "OFF"), sent)
            adapter.disconnect(adapter.dst)
            sent.clear()
            adapter.connect(adapter.dst)
            replayed = [json.loads(text) for topic, text in sent if topic.endswith("/config")]
            self.assertEqual(replayed, configs)
            self.assertIn((configs[0]["state_topic"], "ON"), sent)
            self.assertIn((configs[1]["state_topic"], "OFF"), sent)
            now += d.ttl - 10
            sent.clear()
            adapter.tick()
            self.assertIn((configs[0]["availability"][1]["topic"], "offline"), sent)
            self.assertNotIn((configs[1]["availability"][1]["topic"], "offline"), sent)
            result = public_status(adapter.status(), demo=True)["devices"][0]
            self.assertEqual(result["kind"], "switch")
            self.assertNotIn("meter", result)
            self.assertEqual(
                [(f["channel"], f["status"], f["value"]) for f in result["fields"]],
                [("1", "stale", None), ("2", "current", "OFF")],
            )
