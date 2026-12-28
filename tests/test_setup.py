import json
import os
import ssl
import unittest
from http.client import HTTPConnection
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch

from dawon2mqtt.setup import Conflict, Setup, _check
from dawon2mqtt.tools import dashboard_server

EXAMPLE = Path(__file__).parents[1] / "integration/config.json"


class GuidedSetup(unittest.TestCase):
    def test_tls_probe_minimum_version(self):
        with (
            patch("ssl.SSLContext.load_verify_locations") as load,
            patch("ssl.SSLContext.wrap_socket", autospec=True) as wrap,
            patch("dawon2mqtt.setup.socket.create_connection"),
        ):
            _check({"host": "broker.example", "port": 8883, "ca": "ca.pem"}, True)
            load.assert_called_once_with(cafile="ca.pem")
            context = wrap.call_args.args[0]
            self.assertEqual(context.minimum_version, ssl.TLSVersion.TLSv1_2)
            self.assertTrue(context.check_hostname)
            self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
            self.assertEqual(wrap.call_args.kwargs["server_hostname"], "broker.example")

    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.directory = Path(folder.name)
        self.target = self.directory / "config.json"
        self.inventory = self.directory / "inventory.json"
        self.cfg = json.loads(EXAMPLE.read_bytes())
        self.inventory.write_bytes(EXAMPLE.read_bytes())
        self.setup = Setup(self.target, self.inventory)

    def req(self, action, ids=()):
        doc = self.setup.snapshot()
        return {
            "revision": doc["revision"],
            "action": action,
            "devices": [
                {"id": d["id"], "fields": d["fields"]} for d in doc["devices"] if d["id"] in ids
            ],
        }

    def apply(self, alias):
        self.setup.transact(self.req("review", [alias]))
        return self.setup.transact(self.req("apply", [alias]))

    def test_initial_and_restore(self):
        result = self.apply("work")
        self.assertTrue(result["can_restore"])
        self.assertEqual([d["id"] for d in result["devices"] if d["selected"]], ["work"])
        self.assertNotIn("DAWONDNS", json.dumps(result))
        cfg = json.loads(self.target.read_bytes())
        self.assertEqual(set(cfg["devices"][0]), {"key", "name", "alias", "ttl"})
        if os.name != "nt":
            self.assertEqual(self.target.stat().st_mode & 0o777, 0o600)
        self.setup = Setup(self.target, self.inventory)
        self.setup.transact(self.req("restore"))
        self.assertFalse(self.target.exists())
        self.assertFalse(self.setup.backup.exists())

    def test_preserve_control_and_restore_exactly(self):
        self.cfg["devices"] = self.cfg["devices"][1:]
        raw = json.dumps(self.cfg).encode()
        self.target.write_bytes(raw)
        if os.name == "posix":
            self.target.chmod(0o640)
        self.apply("desk")
        if os.name == "posix":
            self.assertEqual(self.target.stat().st_mode & 0o777, 0o640)
        cfg = json.loads(self.target.read_bytes())
        self.assertEqual(cfg["devices"][0], self.cfg["devices"][0])
        self.inventory.write_text("broken")
        self.setup.transact(self.req("restore"))
        self.assertEqual(raw, self.target.read_bytes())

    def test_stale_input_and_duplicate(self):
        request = self.req("review", ["desk"])
        with self.assertRaises(Conflict):
            self.setup.transact(request | {"action": "apply"})
        self.setup.transact(request)
        with self.assertRaises(Conflict):
            self.setup.transact(self.req("apply", ["work"]))
        self.inventory.write_bytes(EXAMPLE.read_bytes() + b" ")
        with self.assertRaises(Conflict):
            self.setup.transact(request | {"action": "apply"})
        self.assertFalse(self.target.exists())
        self.apply("desk")
        with self.assertRaises(ValueError):
            self.setup.transact(self.req("review", ["desk"]))
        self.target.write_bytes(self.target.read_bytes() + b" ")
        self.assertFalse(self.setup.snapshot()["can_restore"])

    def test_expiry(self):
        with patch("dawon2mqtt.setup.time.monotonic", return_value=10):
            self.setup.transact(self.req("review", ["desk"]))
        with (
            patch("dawon2mqtt.setup.time.monotonic", return_value=311),
            self.assertRaises(Conflict),
        ):
            self.setup.transact(self.req("apply", ["desk"]))

    def test_bad_credentials(self):
        self.cfg["source"].update(username="PRIVATE", password_file="PRIVATE.txt")
        self.inventory.write_text(json.dumps(self.cfg))
        result = self.setup.snapshot()
        self.assertNotIn("PRIVATE", json.dumps(result))
        self.assertIn({"id": "source", "status": "error"}, result["checks"])
        with self.assertRaises(ValueError):
            self.apply("work")

    def test_probe_explicit_only(self):
        with patch("dawon2mqtt.setup.socket.create_connection", side_effect=OSError) as connect:
            self.setup.snapshot()
            connect.assert_not_called()
            checks = Setup(self.target, self.inventory, True).snapshot()["checks"]
            self.assertEqual(connect.call_count, 2)
            self.assertIn({"id": "destination_network", "status": "warning"}, checks)

    def test_invalid_input(self):
        r = self.req("review", ["work"])
        for row in [
            {"id": "work", "fields": ["power"]},
            {"id": "work", "fields": [], "control": True},
            {"id": "unknown", "fields": []},
        ]:
            with self.assertRaises(ValueError):
                self.setup.transact(r | {"devices": [row]})
        self.target.write_text("broken")
        with self.assertRaises(ValueError):
            self.apply("desk")
        self.assertEqual(self.target.read_text(), "broken")
        self.target.write_bytes(b'{"instance":"ignored",' + EXAMPLE.read_bytes()[1:])
        self.assertIn({"id": "config", "status": "error"}, self.setup.snapshot()["checks"])

    def test_failed_replace_preserves_prior_undo(self):
        self.apply("work")
        config, previous = self.target.read_bytes(), self.setup.backup.read_bytes()
        replace = os.replace

        def fail(src, dst):
            if dst == self.target:
                raise PermissionError
            replace(src, dst)

        with (
            patch("dawon2mqtt.setup.os.replace", side_effect=fail),
            self.assertRaises(PermissionError),
        ):
            self.apply("desk")
        self.assertEqual(self.target.read_bytes(), config)
        self.assertEqual(self.setup.backup.read_bytes(), previous)

    def test_cli_boundaries(self):
        for demo, setup, inventory in [
            (True, self.target, self.inventory),
            (False, None, self.inventory),
            (False, self.target, self.target),
        ]:
            with self.assertRaises(ValueError):
                dashboard_server(self.target, 0, demo, setup_config=setup, inventory=inventory)
        with self.assertRaises(ValueError):
            Setup(self.target, self.target)

    def test_http(self):
        (self.directory / "index.html").write_text("demo")
        server = dashboard_server(
            self.directory / "report.json",
            0,
            False,
            self.directory,
            setup_config=self.target,
            inventory=self.inventory,
        )
        self.addCleanup(server.server_close)
        thread = Thread(target=server.serve_forever, args=(0.05,), daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)

        def call(data=None, headers=None, expected=200):
            c = HTTPConnection(*server.server_address, timeout=3)
            try:
                c.request(
                    "GET" if data is None else "POST",
                    "/api/v1/setup",
                    None if data is None else json.dumps(data),
                    headers or {},
                )
                r = c.getresponse()
                self.assertEqual(r.status, expected)
                return json.loads(r.read()) if expected == 200 else None
            finally:
                c.close()

        doc = call()
        headers = {
            "Origin": f"http://127.0.0.1:{server.server_port}",
            "X-Setup-Token": doc["token"],
            "Content-Type": "application/json",
        }
        req = self.req("review", ["desk"])
        for extra in [
            {"Origin": "https://example.invalid"},
            {"Origin": ""},
            {"Host": "example.invalid"},
            {"Sec-Fetch-Site": "cross-site"},
            {"X-Setup-Token": "incorrect"},
        ]:
            call(req, headers | extra, 403)
        call(req, headers | {"Content-Type": "text/plain"}, 400)
        call(req | {"path": "forbidden"}, headers, 400)
        call(req | {"action": "apply"}, headers, 409)
        call(req, headers)
        self.assertFalse(self.target.exists())
        call(req | {"action": "apply"}, headers)
        call(req | {"action": "apply"}, headers, 409)
        self.assertTrue(self.target.is_file())
        call(self.req("restore"), headers)
        self.assertFalse(self.target.exists())
