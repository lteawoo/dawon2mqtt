import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from dawon2mqtt.protocol import packet
from dawon2mqtt.setup import Conflict, Setup
from dawon2mqtt.watch import Inventory, cleanup, retired


class Commission(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name) / "private"
        self.cfg = self.base / "config.json"
        self.inv = self.base / "inventory.json"
        self.profiles = self.base / "config.json.brokers.json"
        self.base.mkdir()
        self.inv.write_bytes((Path(__file__).parents[1] / "integration/config.json").read_bytes())
        self.store = Setup(self.cfg, self.inv)
        self.get = self.store.snapshot
        (self.base / "auth.txt").write_text("fictional")
        ep = {
            "host": "127.0.0.1",
            "port": 31883,
            "username": "test-user",
            "password_file": str(self.base / "auth.txt"),
        }
        self.data = {"Lab": {"source": ep, "destination": {**ep, "port": 31884}}}
        self.profiles.write_text(json.dumps(self.data))

    def submit(self, action, **extra):
        return self.store.transact(
            {"action": action, "devices": [], "revision": self.get()["revision"], **extra}
        )

    def test_profile_and_removal(self):
        state = self.get()
        self.assertTrue(state["profiles"][0]["endpoints"][0]["auth"])
        for hidden in ("test-user", "auth.txt", "fictional", "127.0.0.1"):
            self.assertNotIn(hidden, json.dumps(state))
        device = state["devices"][0]
        plan = {"devices": [{"id": device["id"], "fields": device["fields"]}], "profile": "Lab"}
        review = self.submit("review", **plan)
        self.assertEqual(review["plan"]["total"], 1)
        with self.assertRaises(Conflict):
            self.submit("apply", devices=plan["devices"])
        self.submit("apply", **plan)
        saved = self.cfg.read_bytes()
        self.assertIn(b"31883", saved)
        removal = {"remove": [device["id"]]}
        with self.assertRaises(Conflict):
            self.submit("apply", **removal)
        self.submit("review", **removal)
        self.submit("apply", **removal)
        self.assertFalse(json.loads(self.cfg.read_bytes())["devices"])
        self.submit("restore")
        self.assertEqual(self.cfg.read_bytes(), saved)

    def test_untrusted_input(self):
        with self.assertRaises(ValueError):
            self.submit("review", profile="other")
        with self.assertRaises(ValueError):
            self.submit("review", profile={"host": "invalid"})
        self.profiles.write_text('{"Lab":{}}')
        self.assertIn({"id": "profiles", "status": "error"}, self.get()["checks"])

    def test_discover(self):
        cfg = json.loads(self.inv.read_bytes())
        inv = Inventory(cfg)
        msg = SimpleNamespace(
            retain=True,
            dup=False,
            topic="dwd.v1/DAWONDNS-B530_W-000000000001/iot-server/register/json",
            payload=packet(
                1, "rg", [{"n": "/3/0/1", "sv": "B530_W"}, {"n": "/3/0/3", "sv": "2.01.58"}]
            ).encode(),
        )
        self.assertFalse(inv.accept(msg))
        msg.retain = False
        self.assertTrue(inv.accept(msg))
        self.assertFalse(inv.accept(msg))
        self.inv.write_text(json.dumps(inv.export()))
        self.assertEqual(self.get()["devices"][0]["firmware"], "2.01.58")
        msg.topic = msg.topic.replace("B530_W", "M130")
        self.assertTrue(inv.accept(msg))
        self.inv.write_text(json.dumps(inv.export()))
        self.assertEqual(self.get()["unsupported"], 1)
        self.assertFalse(self.get()["devices"])

    def test_cleanup(self):
        before = json.loads(self.inv.read_bytes())
        current = {**before, "devices": before["devices"][1:]}
        topics = retired(before, current)
        self.assertEqual(len(topics), 5)
        self.assertTrue(all("/trial_" in t or "dawon2mqtt_trial_desk/" in t for t in topics))
        with self.assertRaises(ValueError):
            retired(before, {**current, "instance": "other"})
        self.cfg.write_bytes(self.inv.read_bytes())
        self.submit("review", remove=["desk"])
        self.submit("apply", remove=["desk"])
        with patch("dawon2mqtt.watch.client_for") as client, patch("dawon2mqtt.watch.connect"):
            cleanup(self.cfg)
            client.assert_not_called()
            cleanup(self.cfg, True)
            self.assertEqual(client.return_value.publish.call_count, 5)

    def test_create_local_profile_and_redact(self):
        ep = {
            "host": "localhost",
            "port": 21883,
            "username": "demo-login",
            "secret": "example-only",
            "certificate": "",
        }
        settings = {key: ep for key in self.data["Lab"]}

        def create(name):
            return self.store.transact(
                {
                    "action": "create_profile",
                    "revision": self.get()["revision"],
                    "name": name,
                    "settings": settings,
                }
            )

        ep["host"] = "broker.example.invalid"
        with self.assertRaises(ValueError):
            create("remote")
        self.assertFalse(list(self.base.glob("mqtt-*")))
        ep["host"] = "localhost"
        state = create("New")
        self.assertEqual(len(state["profiles"]), 2)
        self.assertNotIn("example-only", json.dumps(state))
        self.assertNotIn("demo-login", json.dumps(state))
        with self.assertRaises(ValueError):
            create("New")
        self.assertEqual(len(list(self.base.glob("mqtt-*"))), 1)

    def test_broker_only_bootstrap(self):
        self.store.inventory = None
        self.submit("review", profile="Lab")
        self.submit("apply", profile="Lab")
        self.assertEqual(json.loads(self.cfg.read_bytes())["devices"], [])
        self.submit("restore")
        self.assertFalse(self.cfg.exists())
