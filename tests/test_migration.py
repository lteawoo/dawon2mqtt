import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from dawon2mqtt.migration import preflight
from dawon2mqtt.protocol import discovery
from dawon2mqtt.service import Adapter


def baseline_for(device, root):
    row = {
        "key": device.key,
        "firmware": "2.01.58",
        "old_publishing": False,
        "new_publishing": False,
    }
    for field in ("relay", "power", "energy"):
        handle = device.alias + "_" + field
        entity = ("switch." if field == "relay" else "sensor.") + handle
        row[field] = {
            "entity_id": entity,
            "unique_id": "dawon2mqtt_lab_" + handle,
            "state_topic": root + "/" + device.alias + "/" + field,
        }
        if field == "relay":
            row[field]["command_topic"] = root + "/" + device.alias + "/set"
        else:
            row[field].update(
                statistic_id=entity,
                unit_of_measurement="W" if field == "power" else "kWh",
                state_class="measurement" if field == "power" else "total_increasing",
            )
    return row


class Migration(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.config = Path(folder.name) / "candidate.json"
        self.baseline = self.config.with_name("baseline.json")
        self.cfg = {
            "instance": "lab",
            "source": {"host": "localhost", "port": 1883},
            "destination": {"host": "localhost", "port": 1884},
            "devices": [
                {"alias": alias, "name": "Example", "key": f"DAWONDNS-B530_W-{index:012x}"}
                for index, alias in enumerate(["first", "second"], 1)
            ],
        }
        self.config.write_text(json.dumps(self.cfg))
        app = Adapter(self.cfg, None, None)
        self.data = {d.alias: baseline_for(d, app.root) for d in app.devices}
        self.device = app.devices[0]
        self.row = self.data["first"]

    def review(self):
        self.baseline.write_text(json.dumps(self.data))
        with patch("socket.socket", side_effect=AssertionError):
            report = preflight(self.config, str(self.baseline))
        self.assertFalse(report["ready"])
        return report["devices"]

    def test_real_discovery_not_user_claims(self):
        self.row.update(ready=True, supports_energy=True)
        with patch("dawon2mqtt.migration.discovery", wraps=discovery) as emit:
            rows = self.review()
        self.assertEqual(emit.call_count, 4)
        for row in rows:
            self.assertEqual(row["fields"]["power"], {"domain": "sensor", "issues": []})
            self.assertEqual(row["fields"]["relay"]["domain"], "binary_sensor")
            self.assertIn("read_only", row["fields"]["relay"]["issues"])
            self.assertIn("unsupported", row["fields"]["energy"]["issues"])
        for private in ["first", self.device.key, "dawon2mqtt_lab", "sensor.", "DAWONDNS"]:
            self.assertNotIn(private, json.dumps(rows))

    def test_swapped_keys_and_topics(self):
        other = self.data["second"]
        self.row["key"], other["key"] = other["key"], self.row["key"]
        self.row["power"], other["power"] = other["power"], self.row["power"]
        for row in self.review():
            self.assertIn("device_key", row["issues"])
            self.assertIn("changed_state_topic", row["fields"]["power"]["issues"])
            self.assertIn("changed_unique_id", row["fields"]["power"]["issues"])

    def test_baseline_identity_and_units_checked_even_when_energy_is_missing(self):
        self.row["energy"].update(
            statistic_id="sensor.other", unit_of_measurement="Wh", state_class="measurement"
        )
        self.row["relay"]["entity_id"] = "binary_sensor.other"
        self.data["second"]["power"]["state_topic"] = self.row["relay"]["command_topic"]
        first, second = self.review()
        self.assertIn("entity_id", first["fields"]["relay"]["issues"])
        self.assertIn("duplicate_topic", second["fields"]["power"]["issues"])
        for reason in ("statistic_id", "unit", "state_class"):
            self.assertIn(reason, first["fields"]["energy"]["issues"])

    def test_publisher_and_firmware_gates(self):
        self.row.update(old_publishing=True, new_publishing=True)
        self.data["second"]["new_publishing"] = "false"
        first, second = self.review()
        self.assertIn("overlapping_publishers", first["issues"])
        self.assertIn("publisher_status_unknown", second["issues"])
        self.cfg["devices"][0].update(key="DAWONDNS-B540_W-000000000001", control=True)
        self.config.write_text(json.dumps(self.cfg))
        self.row["key"] = self.cfg["devices"][0]["key"]
        self.assertIn("firmware_control", self.review()[0]["issues"])

    def test_firmware_pin_and_missing_report(self):
        self.cfg["devices"][0]["expected_firmware"] = "2.01.58"
        self.config.write_text(json.dumps(self.cfg))
        self.row["firmware"] = "1.01.24"
        self.row.pop("power")
        first, second = self.review()
        self.assertIn("firmware_mismatch", first["issues"])
        self.assertIn("missing_baseline", first["fields"]["power"]["issues"])
        self.assertFalse(second["issues"])

    def test_missing_and_malformed_inventory(self):
        self.assertEqual(preflight(self.config)["issues"], ["baseline_required"])
        for bad in ("{}", "null", '{"first":{},"first":{},"second":{}}', "[1]"):
            self.baseline.write_text(bad)
            result = preflight(self.config, self.baseline)
            self.assertEqual(result["issues"], ["invalid_baseline"])
            self.assertFalse(result["ready"])
        self.cfg["devices"] = []
        self.config.write_text(json.dumps(self.cfg))
        self.assertEqual(preflight(self.config)["issues"], ["invalid_config"])
