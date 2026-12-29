import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from dawon2mqtt.cli import main
from dawon2mqtt.pair import supports_setup
from dawon2mqtt.provisioning import inspect_replies, setup_profile

HELLO = b"START_OK:00:00:00:00:00:01#\n"
OK = b'{"response":"OK","mac":"000000000001"}\n'
ALT = b'{"respone":"OK","mac":"000000000001"}\n'


class SetupInspection(unittest.TestCase):
    def test_route_is_independent_of_protocol_family(self):
        self.assertTrue(supports_setup("B540_W", "1.01.24"))
        for model, version in [
            ("B530_W", "1.01.24"),
            ("B530-W", "V2.01.58"),
            ("B540_W", "2.01.58"),
            ("B540_WE", "1.01.24"),
            ("B5X", "2.01.58"),
            ("M130", "2.01.58"),
        ]:
            self.assertFalse(supports_setup(model, version))
        self.assertEqual(setup_profile("PM-B530-W", "V2.01.58")["method"], "unverified")

    def test_ack_is_not_a_writer_or_mqtt_registration(self):
        for data, stage in [
            (None, "no_replies"),
            (HELLO, "greeting_only"),
            (HELLO + OK, "settings_acknowledged"),
            (HELLO + OK + ALT, "connectap_acknowledged"),
            (HELLO + ALT + OK.replace(b"01", b"02"), "connectap_identity_changed"),
            (HELLO + OK.replace(b"OK", b"NO") + ALT, "settings_not_acknowledged"),
        ]:
            doc = inspect_replies("PM-B530-W", "2.01.58", data)
            self.assertEqual(doc["stage"], stage)
            self.assertFalse(doc["pair_supported"] or doc["sent_settings"] or doc["mqtt_verified"])
            self.assertNotIn("000000000001", json.dumps(doc))

    def test_reject_ambiguous_and_unredacted_inputs(self):
        for data in [
            b"",
            b"A" * 4097,
            HELLO + OK * 3,
            HELLO + b'{"mac":"000000000001","response":"OK","respone":"NO"}',
            HELLO + OK.replace(b"{", b'{"response":"NO",'),
            HELLO + OK.replace(b"{", b'{"ssid":"hidden",'),
            HELLO + b"null",
        ]:
            with self.assertRaises(ValueError):
                inspect_replies("B530-W", "2.01.58", data)

    def test_offline_cli(self):
        with (
            tempfile.TemporaryDirectory() as td,
            patch("socket.socket", side_effect=AssertionError),
        ):
            path = Path(td) / "test"
            for replies, status in [
                (HELLO + OK + ALT, 1),
                (HELLO + OK.replace(b"{", b'{"pass":"hidden",'), 2),
            ]:
                path.write_bytes(replies)
                args = [
                    "dawon2mqtt",
                    "setup-check",
                    "--device",
                    "B530-W",
                    "--firmware",
                    "V2.01.58",
                    "--replies",
                    str(path),
                ]
                with (
                    patch("sys.argv", args),
                    patch("sys.stdout", io.StringIO()) as out,
                    patch("sys.stderr", io.StringIO()) as err,
                    self.assertRaises(SystemExit) as ex,
                ):
                    main()
                self.assertEqual(ex.exception.code, status)
                self.assertNotIn("hidden", out.getvalue() + err.getvalue())
                if status == 1:
                    self.assertEqual(json.loads(out.getvalue())["stage"], "connectap_acknowledged")
