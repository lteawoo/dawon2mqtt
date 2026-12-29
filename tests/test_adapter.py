import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock

from dawon2mqtt.pair import provision
from dawon2mqtt.protocol import Device, packet, readings
from dawon2mqtt.service import Adapter, configure
from dawon2mqtt.watch import TOPICS, connect


class Fake:
    def __init__(self):
        self.sent = []

    def publish(self, topic, value, **opts):
        self.sent.append((topic, value, opts))
        return SimpleNamespace(rc=0)

    def subscribe(self, *args, **kwargs):
        pass


class Checks(unittest.TestCase):
    def setUp(self):
        self.cfg = json.loads((Path(__file__).parents[1] / "integration/config.json").read_text())
        self.cfg["devices"] = self.cfg["devices"][:2]
        self.src, self.dst = Fake(), Fake()
        self.now = 1800000000
        self.app = Adapter(self.cfg, self.src, self.dst, lambda: self.now)
        self.app.connect(self.src)
        self.app.connect(self.dst)
        self.desk, self.work = self.app.devices

    def feed(self, d, kind, op, items, **flags):
        self.app.message(self.src, d.rx + kind + "/json", packet(1, op, items).encode(), **flags)

    def register(self, v="1.01.24"):
        self.feed(
            self.work, "register", "rg", [{"n": "/3/0/1", "sv": "B540_W"}, {"n": "/3/0/3", "sv": v}]
        )

    def power(self, value, **flags):
        self.feed(self.desk, "notify", "n", [{"n": "/100/0/11", "sv": value}], **flags)

    def relay(self, value):
        self.feed(self.work, "notify", "n", [{"n": "/100/0/31", "sv": value}])

    def command(self, **flags):
        self.app.message(self.dst, self.app.base(self.work) + "/set", b"OFF", **flags)

    def test_zero_and_timeout(self):
        self.power(0)
        self.assertTrue(self.app.fresh(self.desk, "power"))
        self.now += 31
        self.app.tick()
        self.assertEqual(self.dst.sent[-1][1], "offline")
        self.power("0")
        self.assertTrue(self.app.fresh(self.desk, "power"))

    def test_estimate_never_bridges_different_clocks(self):
        meter = self.app.meters[self.desk.alias]

        def stamped(offset):
            self.feed(
                self.desk, "notify", "n", [{"n": "/100/0/11", "sv": 1000, "ti": self.now + offset}]
            )

        stamped(10)
        self.now += 2
        self.power(0)
        self.now += 10
        self.power(0)
        self.assertEqual(meter.covered, 10)
        self.assertEqual(meter.integral, 0)
        self.now += 5
        stamped(0)
        self.assertEqual(meter.covered, 10)
        self.now += 9
        stamped(0)
        self.assertEqual(meter.covered, 19)
        self.assertAlmostEqual(meter.integral, 0.0025)

    def test_lagging_clock_after_receipt_only_sample(self):
        self.power(0)
        self.now += 5
        stamp = self.now - 10
        key = self.desk.alias, "power"
        for delta, value in [(0, 180), (-1, 4), (0, 9)]:
            self.feed(
                self.desk, "notify", "n", [{"n": "/100/0/11", "sv": value, "ti": stamp + delta}]
            )
        self.assertEqual(self.app.last[key], (180, stamp, stamp))
        self.assertEqual(self.app.count["old"], 2)
        self.assertEqual(self.app.meters[self.desk.alias].covered, 0)

    def test_bad_numbers(self):
        for v in ("-1", "nan", "inf", None, True, []):
            self.power(v)
            self.assertFalse(self.app.last)

    def test_wrong_model_pauses_mapping(self):
        self.feed(self.desk, "register", "rg", [{"n": "/3/0/1", "sv": "B540_W"}])
        self.power(21)
        self.assertFalse(self.app.last)
        self.assertTrue(self.app.status()["devices"]["desk"]["model_conflict"])

    def test_replay_does_not_extend_expiry(self):
        self.power(2)
        self.now += 29
        self.app.message(self.dst, "homeassistant/status", b"online")
        self.now += 2
        self.app.tick()
        self.assertFalse(self.app.fresh(self.desk, "power"))

    def test_trial_has_no_write_permissions(self):
        from dawon2mqtt.trial import create

        with TemporaryDirectory() as directory:
            dest = Path(directory) / "trial"
            create(dest, self.desk.key)
            cfg = json.loads((dest / "config.json").read_text())
            self.assertFalse(configure(cfg)[0].control)
            self.assertFalse(list(dest.glob("*.txt")))
            for role, user in (("source", "receiver"), ("destination", "reporter")):
                self.assertEqual(cfg[role]["password_file"], f"/run/clients/{user}.txt")
            self.assertNotIn("topic write " + self.desk.tx, (dest / "acl").read_text())
            with self.assertRaises(FileExistsError):
                create(dest, self.desk.key)

    def test_no_energy_guess(self):
        self.feed(self.desk, "notify", "n", [{"n": "/100/0/21", "sv": "322"}])
        self.assertFalse(self.app.fields)

    def test_invalid_time(self):
        for t in (1, "NaN", self.now + 60):
            self.assertFalse(readings({"/100/0/11": {"ti": t, "sv": "0"}}, self.now))

    def test_bad_json(self):
        for body in (b"", b"[]", b"{}", "x" * 20000, b"{"):
            self.app.message(self.src, self.desk.rx + "notify/json", body)
        self.assertEqual(self.app.count["malformed"], 5)

    def test_old(self):
        for t in (0, 1, 40):
            self.feed(self.work, "notify", "n", [{"n": "/100/0/11", "sv": t, "ti": self.now - t}])
        self.assertEqual(self.app.last["work", "power"][0], 0)

    def test_retained_or_duplicate(self):
        self.power(9, retained=True)
        self.power(12, duplicate=True)
        self.assertFalse(self.app.last)

    def test_live_only_subscriptions(self):
        self.src.subscribe = Mock()
        self.app.connect(self.src)
        # Simulate a successful CONNACK and SUBACK without contacting a broker.
        scan = Mock()
        ok = SimpleNamespace(is_failure=False)

        def start():
            scan.on_connect(scan, None, None, ok, None)
            scan.on_subscribe(scan, None, 1, [ok] * len(TOPICS), None)

        scan.loop_start.side_effect = start
        connect(self.cfg, "source", scan, TOPICS)
        watches = scan.subscribe.call_args.args[0]
        self.assertEqual([topic for topic, _ in watches], TOPICS)
        self.assertEqual(self.src.subscribe.call_count, len(self.app.routes))
        options = [call.kwargs["options"] for call in self.src.subscribe.call_args_list]
        for opt in options + [opt for _, opt in watches]:
            self.assertEqual(opt.retainHandling, 2)
            self.assertTrue(opt.retainAsPublished)

    def test_b530w_passive_replay_across_restart(self):
        self.feed(
            self.desk,
            "register",
            "rg",
            [{"n": "/3/0/1", "sv": "PM_B530-W"}, {"n": "/3/0/3", "sv": "2.01.58"}],
        )
        readings = [
            {"n": path, "sv": value, "ti": self.now}
            for path, value in (
                ("/100/0/31", "true"),
                ("/100/0/11", "0"),
                ("/100/0/1", "220.2"),
                ("/100/0/2", "0"),
                ("/100/0/3", "0.85"),
                ("/100/0/21", "52"),
            )
        ]
        self.feed(self.desk, "notify", "n", readings)
        desk = self.app.status()["devices"]["desk"]
        self.assertEqual(desk["firmware"], "2.01.58")
        self.assertFalse(desk["writable"])
        self.assertEqual(
            desk["values"],
            {"relay": "ON", "power": 0, "voltage": 220.2, "current": 0, "factor": 85},
        )
        configs = {
            topic: json.loads(body) for topic, body, _ in self.dst.sent if topic.endswith("/config")
        }
        self.assertEqual(len(configs), 5)
        self.assertTrue(all("command_topic" not in cfg for cfg in configs.values()))
        self.assertEqual(len({tuple(cfg["device"]["identifiers"]) for cfg in configs.values()}), 1)
        self.now += 10
        self.app.disconnect(self.dst)
        self.dst.sent.clear()
        self.app.connect(self.dst)
        self.assertEqual(
            {
                topic: json.loads(value)
                for topic, value, _ in self.dst.sent
                if topic.endswith("/config")
            },
            configs,
        )
        self.app.disconnect(self.src)
        self.app.connect(self.src)
        self.feed(self.desk, "notify", "n", readings)
        self.assertFalse(self.app.last)
        self.assertEqual(self.app.count["old"], 5)
        with TemporaryDirectory() as directory:
            state = Path(directory) / "state.json"
            self.app.checkpoint(state)
            self.app = Adapter(self.cfg, self.src, self.dst, lambda: self.now)
            self.app.checkpoint(state, restore=True)
            self.app.connect(self.src)
            self.app.connect(self.dst)
            self.feed(self.desk, "notify", "n", readings)
            self.assertFalse(self.app.last)
            self.feed(self.desk, "notify", "n", [{"n": "/100/0/11", "sv": "5.1", "ti": self.now}])
            self.assertEqual(self.app.status()["devices"]["desk"]["values"], {"power": 5.1})
        self.assertFalse(self.src.sent)

    def test_passive_device(self):
        self.power(12)
        self.app.message(self.dst, self.app.base(self.desk) + "/set", b"OFF")
        self.app.tick()
        self.assertFalse(self.src.sent)
        with self.assertRaises(ValueError):
            Device("a", "A", self.desk.key, control=True)

    def test_device_identity(self):
        self.cfg["devices"][1]["key"] = self.work.key[:-1] + "1"
        with self.assertRaises(ValueError):
            configure(self.cfg)

    def test_reject_plaintext_remote(self):
        self.cfg["source"]["host"] = "broker.local"
        with self.assertRaises(ValueError):
            configure(self.cfg)

    def test_unverified_firmware(self):
        self.register("1.01.36")
        self.relay("true")
        self.command()
        self.app.tick()
        self.assertFalse(self.src.sent)

    def test_active_relay(self):
        self.register()
        self.relay("true")
        self.command(retained=True)
        self.command(duplicate=True)
        self.assertFalse(self.src.sent)
        self.command()
        self.command()
        self.assertEqual(len(self.src.sent), 1)
        self.assertEqual(self.app.last["work", "relay"][0], "ON")
        self.relay("false")
        self.assertEqual(self.app.count["confirmed"], 1)

    def test_register_requires_new_relay(self):
        self.relay("true")
        self.register()
        self.command()
        self.assertFalse(self.src.sent)

    def test_timeout(self):
        self.register()
        self.relay("true")
        self.command()
        self.now += 11
        self.app.tick()
        self.assertEqual(self.app.count["unconfirmed"], 1)
        self.assertFalse(self.app.pending)

    def test_destination_recovery(self):
        self.app.disconnect(self.dst)
        self.power(13)
        self.app.connect(self.dst)
        self.assertTrue(any(t.endswith("/power/config") for t, *_ in self.dst.sent))
        self.assertIn(("desk", "power"), self.app.reported)

    def test_source_disconnect(self):
        self.register()
        self.relay("true")
        self.app.disconnect(self.src)
        self.app.connect(self.src)
        self.command()
        self.assertFalse(self.src.sent)
        self.assertFalse(self.app.fresh(self.work, "relay"))

    def test_setup(self):
        s = Mock()
        ack = b'{"mac":"000000000002","respone":"OK"}'
        s.recv.side_effect = [b"START_O", b"K:000000000002#", ack, ack]
        provision(s, self.work.key, "test.lan", 1883, "test", "12345678", "mock-password")
        self.assertEqual(s.sendall.call_count, 4)
        self.assertEqual(json.loads(s.sendall.call_args[0][0])["command"], "connectap")

    def test_wrong_setup_device(self):
        s = Mock()
        s.recv.side_effect = [b"START_OK:000000000003#"]
        with self.assertRaises(ValueError):
            provision(s, self.work.key, "test.lan", 1883, "test", "12345678", "mock-password")
        self.assertEqual(s.sendall.call_count, 2)
