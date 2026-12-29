import json
import unittest
from http.client import HTTPConnection
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch

from dawon2mqtt.status import public_status
from dawon2mqtt.tools import dashboard_server, simulate


def fields(report):
    return {field["id"]: field for field in report["devices"][0]["fields"]}


class Projection(unittest.TestCase):
    def setUp(self):
        self.doc = simulate(30, 1)
        self.device = self.doc["devices"]["plug_1"]

    def test_fields_are_independent(self):
        self.device["values"]["power"] = 0
        self.device["received"].pop("factor")
        self.device["age_s"]["current"] = self.device["ttl"]
        view = fields(public_status(self.doc, demo=True))
        self.assertEqual(view["power"]["status"], "current")
        self.assertEqual(view["power"]["value"], 0)
        self.assertEqual(view["power"]["unit"], "W")
        self.assertEqual(view["factor"]["status"], "waiting")
        self.assertIsNone(view["factor"]["value"])
        self.assertEqual(view["current"]["status"], "stale")
        self.assertIsNone(view["current"]["value"])
        self.assertEqual(view["relay"]["value"], "ON")

    def test_report_expiration_wins_over_embedded_demo_flag(self):
        with patch("dawon2mqtt.status.time.time", return_value=self.doc["at"] + 15):
            report = public_status(self.doc)
        self.assertTrue(report["stale"])
        self.assertFalse(report["demo"])
        self.assertTrue(all(c["status"] == "stale" for c in report["connections"]))
        self.assertTrue(all(v["value"] is None for v in fields(report).values()))
        self.assertIsNotNone(fields(report)["power"]["at"])

    def test_source_and_destination(self):
        self.doc["destination"] = False
        report = public_status(self.doc, demo=True)
        self.assertEqual(report["connections"][1]["status"], "offline")
        self.assertEqual(fields(report)["power"]["status"], "current")
        self.doc["source"] = False
        power = fields(public_status(self.doc, demo=True))["power"]
        self.assertEqual(power["status"], "offline")
        self.assertIsNone(power["value"])

    def test_entire_model_conflict(self):
        self.device["model_conflict"] = True
        view = fields(public_status(self.doc, demo=True))
        self.assertTrue(all(f["status"] == "error" and f["value"] is None for f in view.values()))

    def test_expiration_between_reports(self):
        self.device["age_s"]["voltage"] = self.device["ttl"] - 5
        with patch("dawon2mqtt.status.time.time", return_value=self.doc["at"] + 5):
            view = fields(public_status(self.doc))
        self.assertEqual(view["voltage"]["status"], "stale")
        self.assertEqual(view["power"]["status"], "current")

    def test_allowlist(self):
        self.doc["credentials"] = "PRIVATE"
        self.device.update(key="PRIVATE", model="PRIVATE", name="DAWONDNS-B530_W-000000000001")
        self.device["values"].update(extra="PRIVATE", power="PRIVATE")
        view = public_status(self.doc, demo=True)
        self.assertNotIn("PRIVATE", json.dumps(view))
        self.assertNotIn("DAWONDNS", json.dumps(view))
        self.assertEqual(fields(view)["power"]["status"], "error")

    def test_diagnostics(self):
        self.device["model_conflict"] = True
        self.device["firmware"] = "2.01.58"
        self.device["meter"]["estimated_kwh"] = 0
        report = public_status(self.doc, demo=True)
        device = report["devices"][0]
        self.assertTrue(device["model_conflict"])
        self.assertEqual(device["firmware"], "2.01.58")
        self.assertEqual(device["ttl"], 600)
        self.assertEqual(device["meter"]["estimated_kwh"], 0)
        self.assertEqual(device["meter"]["max_s"], 30)
        self.assertEqual(report["counts"]["accepted"], 10)
        self.assertEqual(report["counts"]["output_error"], 0)
        self.assertEqual(fields(report)["power"]["status"], "error")

    def test_private_diagnostics_do_not_escape(self):
        self.device["firmware"] = "PRIVATE"
        self.device["meter"].update(extra="PRIVATE", p95_s="PRIVATE", max_s=float("nan"))
        self.doc["counts"].update(token="PRIVATE", ignored="PRIVATE", old=-1)
        report = public_status(self.doc, demo=True)
        self.assertNotIn("PRIVATE", json.dumps(report, allow_nan=False))
        self.assertNotIn("old", report["counts"])
        self.assertIsNone(report["devices"][0]["meter"]["max_s"])


class Dashboard(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.directory = Path(folder.name)

    def start(self, demo=False, ui=None, legacy=False):
        server = dashboard_server(self.directory / "report.json", 0, demo, ui, legacy=legacy)
        self.addCleanup(server.server_close)
        thread = Thread(target=server.serve_forever, args=(0.05,), daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        self.address = server.server_address

    def request(self, path, expected=200, headers=None, method="GET"):
        c = HTTPConnection(*self.address, timeout=3)
        try:
            c.request(method, path, headers=headers or {})
            response = c.getresponse()
            self.assertEqual(response.status, expected)
            if expected == 200:
                self.assertEqual(response.getheader("Cache-Control"), "no-store")
            return response.read()
        finally:
            c.close()

    def test_onboarding_is_local_and_read_only(self):
        self.start()
        path = "/api/v1/onboarding"
        result = json.loads(self.request(path))
        self.assertEqual(result["models"]["B530_W"]["routes"]["default"]["app"], "keep")
        self.assertEqual(result["models"]["B540_W"]["routes"]["exact"]["spare"], "lab")
        self.request(path, 403, {"Origin": "https://example.org"})
        self.request(path, 501, method="POST")
        self.assertEqual(list(self.directory.iterdir()), [])

    def test_loopback_and_demo(self):
        self.start(demo=True)
        self.assertEqual(self.address[0], "127.0.0.1")
        self.assertIn(b"Dawon2MQTT", self.request("/"))
        self.assertIn("counts", json.loads(self.request("/status")))
        view = json.loads(self.request("/api/v1/status"))
        self.assertEqual(view["schema"], 1)
        self.assertEqual(view["product"], "dawon")
        self.assertTrue(view["demo"])
        self.assertEqual(
            [d["kind"] for d in view["devices"]], ["plug", "plug", "strip", "switch", "meter"]
        )
        self.assertTrue(all(d["simulated"] and d["model"] is None for d in view["devices"][2:]))
        self.assertEqual(len(json.loads(self.request("/status"))["devices"]), 2)
        self.request("/api/v1/status", 403, {"Host": "example.invalid"})
        self.request("/api/v1/status", 403, {"Sec-Fetch-Site": "cross-site"})
        self.request("/api/v1/status", 501, method="POST")

    def test_only_single_file_and_missing_health(self):
        (self.directory / "index.html").write_bytes(b"test-ui")
        self.start(ui=self.directory)
        self.assertEqual(self.request("/"), b"test-ui")
        self.request("/index.html", 404)
        self.request("/status", 503)
        view = json.loads(self.request("/api/v1/status"))
        self.assertTrue(view["stale"])
        self.assertEqual(view["connections"][0]["status"], "waiting")
        file = self.directory / "report.json"
        file.write_text("invalid")
        self.request("/report.json", 404)
        self.request("/../report.json", 404)
        view = json.loads(self.request("/api/v1/status"))
        self.assertEqual(view["connections"][0]["status"], "error")
        file.write_text(json.dumps(simulate(30, 1)))
        view = json.loads(self.request("/api/v1/status"))
        self.assertFalse(view["demo"])
        self.assertEqual(fields(view)["relay"]["value"], "ON")

    def test_missing_index(self):
        with self.assertRaises(ValueError):
            dashboard_server(self.directory / "report.json", 0, False, self.directory)

    def test_legacy_wizard(self):
        self.start(demo=True, legacy=True)
        self.assertIn(b'id="serial"', self.request("/"))

    def test_automatic_bundle(self):
        package = self.directory / "web" / "dist"
        package.mkdir(parents=True)
        (package / "index.html").write_bytes(b"bundled-ui")
        with patch("dawon2mqtt.tools.__file__", str(self.directory / "tools.py")):
            self.start(demo=True)
        self.assertEqual(self.request("/"), b"bundled-ui")
