import json
import tempfile
import unittest
from pathlib import Path

from dawon2mqtt.meter import Meter
from dawon2mqtt.protocol import packet, profile
from dawon2mqtt.service import Adapter
from dawon2mqtt.tools import Sink, simulate, snapshot, transfer


def event(at, n, k="energy"):
    return {
        "field": k,
        "at": at,
        "seen": at + 1,
        "value": n,
        "unit": "kWh" if k == "energy" else "W",
    }


class Diagnostics(unittest.TestCase):
    def test_profiles(self):
        for model in ("B530-W", "B530_WE", "B540_W"):
            self.assertEqual(profile(model, "2.01.58"), "passive")
        self.assertEqual(profile("M130", "2.01.58"), "unsupported")
        self.assertEqual(profile("PM-B540_W", "1.01.24"), "experimental")

    def test_small_drop(self):
        a = Meter().audit(
            [event(1, "4.12345"), event(2, "4.1234"), event(3, "4.12350")], "total", "4.12345"
        )
        self.assertEqual(a["counts"], {"possible_rounding": 1})
        self.assertEqual(a["change_kwh"], "0.00005")
        self.assertEqual(a["migration"], "review")

    def test_reset(self):
        a = Meter().audit([event(1, "0")], "total", "43")
        self.assertEqual(a["migration"], "hold")
        self.assertIsNone(a["change_kwh"])

    def test_delta(self):
        a = Meter().audit([event(1, 1), event(1, 1), event(2, 1)], "delta")
        self.assertEqual(a["change_kwh"], "2")
        self.assertEqual(a["counts"], {"duplicate": 1})

    def test_order(self):
        for at in [0, 1]:
            a = Meter().audit([event(1, 1), event(at, 2)], "delta")
            self.assertIsNone(a["change_kwh"])

    def test_missing_type(self):
        self.assertIsNone(Meter().audit([event(1, 2)], "unknown")["change_kwh"])

    def test_power(self):
        a = Meter().audit([event(t, 1000, "power") for t in [1, 61, 181, 900]], "unknown")
        self.assertEqual(a["estimated_kwh"], 0.05)
        self.assertEqual(a["skipped_s"], 719)

    def test_invalid(self):
        for v in [True, -1, "nan", "inf", "1e9999", None]:
            with self.assertRaises(ValueError):
                Meter().audit([event(1, v)], "total")

    def test_no_estimate_for_gap(self):
        a = Meter().audit([event(1, 0, "power"), event(300, 500, "power")], "total")
        self.assertIsNone(a["estimated_kwh"])

    def test_bounded(self):
        a = Meter().audit((event(t, 0, "power") for t in range(500)), "unknown")
        self.assertEqual(a["samples"], 256)
        self.assertEqual(a["estimated_kwh"], 0)
        self.assertEqual(a["suggested_ttl_s"], 60)

    def test_stale_service(self):
        a = simulate(900, 2)
        self.assertEqual(snapshot(a)["devices"]["plug_1"]["diagnosis"], "expired")
        a.update(at=0, demo=False)
        for d in snapshot(a)["devices"].values():
            self.assertFalse(d["values"] or d["bridge"] or d["writable"])
            self.assertEqual(d["diagnosis"], "stopped")

    def test_backup(self):
        path = Path(__file__).parents[1] / "examples/config.json"
        with tempfile.TemporaryDirectory() as folder:
            buf = Path(folder) / "snapshot"
            out = Path(folder) / "restore"
            transfer(path, buf, True)
            transfer(buf, out, False)
            self.assertEqual(json.loads(path.read_text()), json.loads(out.read_text()))
            with self.assertRaises(FileExistsError):
                transfer(buf, out, False)

    def test_restart(self):
        config = json.loads((Path(__file__).parents[1] / "integration/config.json").read_text())

        def start():
            app = Adapter(config, Sink(), Sink(), lambda: 1800000000)
            app.connect(app.src)
            app.connect(app.dst)
            return app

        def send(app, t, i=0):
            app.message(
                app.src,
                app.devices[i].rx + "notify/json",
                packet(1, "n", [{"n": "/100/0/11", "sv": "12", "ti": t}]).encode(),
            )

        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "state"
            a = start()
            send(a, 1799999998)
            a.checkpoint(file)
            b = start()
            b.checkpoint(file, True)
            for t in [1799999997, 1799999998]:
                send(b, t)
            self.assertFalse(b.last or b.enabled)
            send(b, 1799999998, 1)
            self.assertEqual(len(b.last), 1)
            send(b, 1799999999)
            self.assertEqual(len(b.last), 2)
            config["instance"] = "new"
            with self.assertRaises(ValueError):
                start().checkpoint(file, True)
