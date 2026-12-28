import io
import json
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from dawon2mqtt.cli import main
from dawon2mqtt.doctor import diagnose
from dawon2mqtt.service import Adapter


class DoctorTests(unittest.TestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.path = self.root / "config.json"
        self.health = self.root / "health.json"
        self.state = self.root / "state.json"
        self.cfg = json.loads((Path(__file__).parents[1] / "integration/config.json").read_bytes())
        self.path.write_text(json.dumps(self.cfg))

    def test_offline_counts_and_no_writes(self):
        with (
            patch("socket.getaddrinfo", side_effect=AssertionError),
            patch("socket.socket", side_effect=AssertionError),
        ):
            result = diagnose(self.path, self.health, self.state)
        self.assertTrue(result["ready"])
        self.assertEqual(result["command_enabled"], 1)
        self.assertEqual(result["polling"], 1)
        self.assertEqual(result["clock_replies"], 1)
        self.assertEqual(list(self.root.iterdir()), [self.path])

    def test_checkpoints_preserved(self):
        app = Adapter(self.cfg, None, None)
        app.dirty = True
        app.checkpoint(self.state)
        original = self.state.read_bytes()
        self.assertTrue(diagnose(self.path, self.health, self.state)["ready"])
        self.cfg["devices"].pop()
        self.path.write_text(json.dumps(self.cfg))
        self.assertIn("state", diagnose(self.path, self.health, self.state)["issues"])
        self.assertEqual(self.state.read_bytes(), original)

    def test_redacted_issues(self):
        self.cfg["source"].update(username="private", password_file=str(self.root / "private"))
        self.cfg["destination"]["ca"] = str(self.root / "private.crt")
        self.path.write_text(json.dumps(self.cfg))
        result = diagnose(self.path, self.health)
        self.assertEqual(set(result["issues"]), {"source.password_file", "destination.ca"})
        for secret in ("private", "DAWONDNS", "127.0.0.1", self.root.name):
            self.assertNotIn(secret, json.dumps(result))

    def test_reserved_paths(self):
        for health in (
            self.path,
            self.root / "config.json.setup.bak",
            self.root / "config.json.brokers.json",
            self.root / "state.json.next",
            self.root / "missing" / "health.json",
        ):
            self.assertIn("outputs", diagnose(self.path, health, self.state)["issues"])
        with (
            patch(
                "sys.argv",
                [
                    "dawon2mqtt",
                    "serve",
                    "-c",
                    str(self.path),
                    "--health",
                    str(self.root / "config.json.setup.bak"),
                ],
            ),
            patch("dawon2mqtt.cli.run") as run,
            patch("sys.stderr", io.StringIO()),
            self.assertRaises(SystemExit),
        ):
            main()
        run.assert_not_called()

    def test_cli_invalid_config(self):
        self.path.write_text("not JSON")
        with (
            patch("sys.argv", ["dawon2mqtt", "doctor", "-c", str(self.path)]),
            redirect_stdout(io.StringIO()) as out,
            self.assertRaises(SystemExit) as exc,
        ):
            main()
        self.assertEqual(exc.exception.code, 1)
        self.assertIn("config", json.loads(out.getvalue())["issues"])
