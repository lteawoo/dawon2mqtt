import io
import json
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from dawon2mqtt.cli import main
from dawon2mqtt.onboarding import SCENARIOS, catalog, guidance, rehearse
from dawon2mqtt.pair import provision, setup
from dawon2mqtt.profiles import MODELS


class Onboarding(unittest.TestCase):
    def test_spare_requires_exact_profile(self):
        for model in ("B530W", "B530-WE", "B540-WE", "PM-B530-W"):
            self.assertEqual(guidance(model, "1.01.24", "spare")["action"], "no_setup")
        for version in (None, "2.01.58", "1.01.240", "1.01.34"):
            self.assertEqual(guidance("B540-W", version, "spare")["action"], "no_setup")
        self.assertEqual(guidance("PM-B540-W", "1.01.24", "spare")["action"], "lab")
        self.assertEqual(guidance("B540-W", "1.01.24", "app")["action"], "keep")
        self.assertEqual(guidance("M130-W", "2.01.58", "mqtt")["action"], "unsupported")

    def test_cli_exercises_use_no_network(self):
        stream = io.StringIO()
        with (
            patch("socket.socket", side_effect=AssertionError),
            patch("sys.stdout", stream),
            patch(
                "sys.argv",
                [
                    "dawon2mqtt",
                    "onboard",
                    "--device",
                    "B530W",
                    "--firmware",
                    "2.01.58",
                    "--scenario",
                    "reconnect",
                ],
            ),
        ):
            main()
        result = json.loads(stream.getvalue())
        self.assertEqual(result["action"], "keep")
        self.assertEqual(result["profile"], "passive")
        self.assertEqual(result["coexistence"], "unverified")
        self.assertTrue(result["exercise"]["simulated"])
        self.assertEqual(
            [s["watts"] for s in result["exercise"]["steps"]], [None, 12, None, None, 0]
        )

    def test_catalog(self):
        with patch("socket.socket", side_effect=AssertionError):
            models = catalog()["models"]
        self.assertEqual(set(models), set(MODELS))
        for model, item in models.items():
            self.assertEqual(item["routes"]["default"]["mqtt"], "observe")
            self.assertEqual(set(item["exercises"]), set(SCENARIOS))
            for name, exercise in item["exercises"].items():
                self.assertTrue(exercise["passed"], (model, name))
                self.assertEqual(exercise["steps"][-1]["watts"], 0)
            self.assertEqual(item["exercises"]["mismatch"]["steps"][0]["event"], "blocked")
            self.assertIsNone(item["exercises"]["silence"]["steps"][-2]["watts"])
        with self.assertRaises(ValueError):
            rehearse("M130_W", "reconnect")

    def test_setup_fixture_is_isolated_and_gated(self):
        with patch("socket.socket", side_effect=AssertionError):
            models = catalog()["models"]
            self.assertIsNone(models["B530_W"]["setup"])
            self.assertIsNone(models["B540_WE"]["setup"])
            trace = models["B540_W"]["setup"]
            self.assertTrue(trace["passed"])
            self.assertEqual([s["event"] for s in trace["steps"]], ["unconfirmed", "acknowledged"])
            for mode in ("app", "mqtt", "spare"):
                with (
                    patch(
                        "sys.argv",
                        [
                            "dawon2mqtt",
                            "onboard",
                            "--device",
                            "B530-W",
                            "--path",
                            mode,
                            "--scenario",
                            "setup",
                        ],
                    ),
                    patch("sys.stderr", io.StringIO()),
                    self.assertRaises(SystemExit) as error,
                ):
                    main()
                self.assertEqual(error.exception.code, 2)

    def test_pair_rejects_unsupported_before_prompts(self):
        for model, version in [
            ("B530_W", "1.01.24"),
            ("B540_WE", "1.01.24"),
            ("B540_W", "2.01.58"),
        ]:
            args = SimpleNamespace(
                operation="pair",
                device=f"DAWONDNS-{model}-000000000001",
                host="192.168.43.1",
                firmware=version,
                broker="lab.invalid",
            )
            with (
                patch("sys.stdin.isatty", return_value=True),
                patch("builtins.input", side_effect=AssertionError),
                patch("socket.create_connection", side_effect=AssertionError),
                self.assertRaises(ValueError),
            ):
                setup(args)

    def test_setup_rejection_stops_before_connect(self):
        sock = Mock()
        sock.recv.side_effect = [
            b"START_OK:000000000002#",
            b'{"mac":"000000000002","response":"NO"}',
        ]
        with self.assertRaises(ConnectionError):
            provision(
                sock,
                "DAWONDNS-B540_W-000000000002",
                "lab.invalid",
                1883,
                "fixture",
                "example-only",
                "example-only",
            )
        self.assertEqual(sock.sendall.call_count, 3)
        self.assertNotIn(b"connectap", sock.sendall.call_args.args[0])

    def test_missing_setup_ack_is_not_success(self):
        sock = Mock()
        sock.recv.side_effect = [
            b"START_OK:000000000002#",
            b'{"mac":"000000000002","response":"OK"}',
            b"",
        ]
        with self.assertRaises(ConnectionError):
            provision(
                sock,
                "DAWONDNS-B540_W-000000000002",
                "lab.invalid",
                1883,
                "fixture",
                "example-only",
                "example-only",
            )
        self.assertEqual(sock.sendall.call_count, 4)
