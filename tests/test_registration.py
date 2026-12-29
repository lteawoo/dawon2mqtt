import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from dawon2mqtt.counter import compare
from dawon2mqtt.onboarding import Sink
from dawon2mqtt.protocol import Device, packet
from dawon2mqtt.registration import report
from dawon2mqtt.service import Adapter
from dawon2mqtt.trial import create


class RegistrationTests(unittest.TestCase):
    def setUp(self):
        cfg = json.loads((Path(__file__).parents[1] / "integration/config.json").read_text())
        cfg["devices"].pop(1)
        cfg["devices"][0]["expected_firmware"] = "2.01.58"
        self.now = 1800000000
        self.app = Adapter(cfg, Sink(), Sink(), lambda: self.now)
        self.app.connect(self.app.src)
        self.app.connect(self.app.dst)
        self.first, self.second = self.app.devices

    def feed(self, d, kind, fields, **flags):
        data = packet(
            1, "rg" if kind == "register" else "n", [{"n": k, "sv": v} for k, v in fields.items()]
        )
        self.app.message(self.app.src, d.rx + kind + "/json", data.encode(), **flags)

    def register(self, d, model="PM-B530-W", fw="V2.01.58", **flags):
        self.feed(d, "register", {"/3/0/1": model, "/3/0/3": fw}, **flags)

    def notify(self, d, **flags):
        self.feed(d, "notify", {"/100/0/31": "false", "/100/0/11": 0, "/100/0/21": 456}, **flags)

    def summary(self):
        return report(self.app.status(), self.now)

    def test_session_progress_does_not_unlock_partial_identity(self):
        def row():
            return self.summary()["devices"][0]

        d = self.first
        self.assertEqual(row()["stage"], "awaiting_input")
        self.feed(d, "notify", {"/3/0/3": "V2.01.58", "/100/0/11": 55, "/private": "hidden"})
        self.assertEqual(row()["stage"], "notify_before_register")
        self.assertEqual(row()["session"], {"notify": 1, "notify_firmware": 1, "notify_power": 1})
        self.assertFalse(self.app.fresh(d, "power"))
        self.assertNotIn("private", json.dumps(row()))
        self.register(d)
        self.assertEqual(row()["stage"], "awaiting_readings")
        self.feed(d, "notify", {"/100/0/31": "true"})
        self.assertEqual(row()["stage"], "awaiting_power")
        self.feed(d, "notify", {"/100/0/11": 0})
        self.assertEqual(row()["stage"], "receiving")
        self.now += 31
        self.assertEqual(row()["stage"], "stale_readings")
        self.app.disconnect(self.app.src)
        self.assertEqual(row()["stage"], "broker_disconnected")
        self.app.connect(self.app.src)
        self.assertEqual(row()["session"], {})
        self.assertEqual(row()["stage"], "awaiting_input")
        self.app.message(self.app.src, d.rx + "register/json", b"{}")
        self.assertEqual(row()["stage"], "invalid_registration")
        self.assertEqual(self.summary()["devices"][1]["stage"], "awaiting_input")

    def test_two_devices_and_zero(self):
        for d in self.app.devices:
            self.notify(d)
            self.assertFalse(self.app.fresh(d, "relay"))
            self.register(d)
            self.assertFalse(self.summary()["receiving"])
            self.notify(d)
            self.app.message(self.app.dst, self.app.base(d) + "/set", b"ON")
            self.assertFalse(self.app.status()["devices"][d.alias]["writable"])
        check = self.summary()
        self.assertTrue(check["receiving"])
        self.assertNotIn("desk", json.dumps(check))
        for row in check["devices"]:
            self.assertEqual(row["unmapped_paths"], {"/100/0/21": 1})
            self.assertEqual(row["fresh"], ["relay", "power"])
            self.assertEqual(row["blocked_messages"], 1)
        self.now += 30
        self.assertFalse(self.summary()["receiving"])

    def test_reject_family_and_wrong_firmware(self):
        d = self.second
        for model, version, expected in [
            ("B5X", "2.01.58", "ambiguous_model"),
            ("B530_WE", "2.01.58", "wrong_model"),
            ("", "2.01.58", "missing_model"),
            ("B530_W", "", "missing_firmware"),
            ("B530_W", "2.01.57", "wrong_firmware"),
        ]:
            self.register(d, model, version)
            self.notify(d)
            row = self.summary()["devices"][1]
            self.assertEqual(row["registration"], expected)
            self.assertFalse(row["receiving"])
        self.register(d, "B530_W", "2.01.58")
        self.notify(d)
        self.assertTrue(self.summary()["devices"][1]["receiving"])
        self.assertFalse(self.summary()["receiving"])

    def test_invalidates_previous_session(self):
        d = self.first
        for cause in ("disconnect", "register", "malformed", "model", "version"):
            self.register(d)
            self.notify(d)
            self.assertTrue(self.app.fresh(d, "power"))
            if cause == "disconnect":
                self.app.disconnect(self.app.src)
                self.assertEqual(self.summary()["devices"][0]["registration"], "disconnected")
                self.app.connect(self.app.src)
            elif cause == "malformed":
                self.app.message(
                    self.app.src, d.rx + "register/json", b'{"sid":2,"sid":3,"msg":{"o":"rg"}}'
                )
            elif cause == "register":
                self.register(d)
                self.assertFalse(self.app.fresh(d, "power"))
                self.register(d, fw="2.01.59")
            else:
                self.feed(
                    d,
                    "notify",
                    {"/3/0/1": "B540_W"} if cause == "model" else {"/3/0/3": "V2.01.57"},
                )
            self.notify(d)
            self.assertFalse(self.app.fresh(d, "relay"))
            self.assertFalse(self.app.fresh(d, "power"))

    def test_duplicate_retained_and_old_reports(self):
        for flag in ("duplicate", "retained"):
            self.register(self.first, **{flag: True})
            self.notify(self.first)
            self.assertFalse(self.app.fresh(self.first, "power"))
        doc = self.app.status()
        with self.assertRaises(ValueError):
            report(doc, self.now + 15)

    def test_isolated_trial_acl(self):
        d = self.second
        with TemporaryDirectory() as root:
            path = Path(root) / "test"
            create(path, d.key, "2.01.58", "B5X")
            self.assertEqual((path / "device").read_text().strip(), d.topic_key)
            self.assertIn("topic write " + d.rx + "#", (path / "acl").read_text())
            self.assertNotIn(d.key, (path / "acl").read_text())
            self.assertEqual(
                json.loads((path / "config.json").read_text())["devices"][0]["key"], d.key
            )
        for args in (
            {"topic_model": "B5X"},
            {"expected_firmware": "V2.01.58"},
            {"expected_firmware": "2.01.58", "poll": 30},
            {"expected_firmware": "2.01.58", "control": True},
        ):
            with self.assertRaises(ValueError):
                Device("plug", "Plug", d.key, **args)


class CounterTests(unittest.TestCase):
    def rows(self, values=(1000, 1001, 1002), skew=0):
        return [
            json.dumps(
                {
                    "unit": "Wh",
                    "value": v,
                    "at": i,
                    "reference_kwh": v / 1000,
                    "reference_at": i + skew,
                }
            )
            for i, v in enumerate(values)
        ]

    def test_paired(self):
        self.assertEqual(compare(self.rows())["verdict"], "consistent_sample")
        self.assertEqual(compare(self.rows([1, 1, 1]))["verdict"], "review")
        self.assertEqual(compare(self.rows([2, 3, 1]))["verdict"], "hold")
        self.assertEqual(compare(self.rows(skew=4))["verdict"], "hold")
        result = compare([row.replace('"Wh"', '"kWh"') for row in self.rows()])
        self.assertEqual(result["verdict"], "hold")
        self.assertFalse(result["publishes_energy"])

    def test_reject_changes_in_schema_or_order(self):
        rows = self.rows()
        for last in (
            rows[0],
            rows[1].replace('"Wh"', '"kWh"'),
            rows[1].replace("1001", "true"),
            '{"value":1,"value":2}',
        ):
            with self.assertRaises(ValueError):
                compare([rows[0], last])
