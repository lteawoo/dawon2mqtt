"""Offline capability guidance and deterministic MQTT receiver exercises."""

import json

from .pair import provision, supports_setup
from .profiles import MODELS
from .protocol import model_code, packet, profile
from .service import Adapter

SCENARIOS = ("reconnect", "mismatch", "silence")
PATHS = ("app", "mqtt", "spare")


class Sink:
    """No MQTT transport. Fail if the exercise tries to send to a plug."""

    rc = 0

    def subscribe(self, *args, **kwargs):
        pass

    def publish(self, topic, *args, **kwargs):
        if topic.startswith("dwd.v1/"):
            raise RuntimeError("unexpected command in read-only exercise")
        return self


class _SetupFixture:
    """A synthetic setup peer. Only acknowledge the expected exchange."""

    def __init__(self, final_ack):
        self.final_ack = final_ack
        self.reply = b""
        self.commands = []

    def settimeout(self, seconds):
        pass

    def sendall(self, payload):
        if payload.startswith(b"hello tcp"):
            self.reply = b"START_OK:000000000002#"
        elif payload.startswith(b"{"):
            data = json.loads(payload)
            command = data.get("command", "settings")
            self.commands.append(command)
            if data.get("mac") != "000000000002":
                return
            if command == "settings" and data.get("server_addr") != "example.invalid":
                return
            if command == "connectap" and not self.final_ack:
                return
            self.reply = b'{"mac":"000000000002","response":"OK"}'

    def recv(self, size):
        result, self.reply = self.reply, b""
        return result


def rehearse_setup():
    """Independent sessions: missing final confirmation, then a clean exchange."""
    steps = []
    for final_ack, event in [(False, "unconfirmed"), (True, "acknowledged")]:
        peer = _SetupFixture(final_ack)
        try:
            provision(
                peer,
                "DAWONDNS-B540_W-000000000002",
                "example.invalid",
                1883,
                "demo",
                "sample-only",
                "example-only",
            )
            accepted = True
        except ConnectionError:
            accepted = False
        ok = accepted == final_ack and peer.commands == ["settings", "connectap"]
        steps.append({"event": event, "ok": ok, "watts": None})
    return {"simulated": True, "steps": steps, "passed": all(s["ok"] for s in steps)}


def rehearse(code, scenario):
    """Feed synthetic packets to the production parser with no firmware claims."""
    if code not in MODELS or scenario not in SCENARIOS:
        raise ValueError("unknown model or scenario")
    cfg = {
        "instance": "exercise",
        "source": {"host": "localhost", "port": 1883},
        "destination": {"host": "localhost", "port": 1884},
        "devices": [{"key": f"DAWONDNS-{code}-000000000001", "name": "Example", "alias": "plug"}],
    }
    now = 1800000000
    app = Adapter(cfg, Sink(), Sink(), lambda: now)
    device = app.devices[0]
    app.connect(app.src)
    app.connect(app.dst)
    steps = []

    def record(event, expected, *, conflict=False, accepted=True):
        row = app.status()["devices"]["plug"]
        value = row["values"].get("power")
        steps.append(
            {
                "event": event,
                "watts": value,
                "ok": accepted and value == expected and row["model_conflict"] == conflict,
            }
        )

    def register(model):
        payload = packet(1, "rg", [{"n": "/3/0/1", "sv": model}])
        app.message(app.src, device.rx + "register/json", payload.encode())

    def report(watts, *, retained=False):
        payload = packet(2, "n", [{"n": "/100/0/11", "sv": watts, "ti": now}])
        app.message(app.src, device.rx + "notify/json", payload.encode(), retained=retained)
        app.tick()

    if scenario == "mismatch":
        register("OTHER")
        report(42)
        record("blocked", None, conflict=True)
        now += 1
    register(code)
    record("registered", None, accepted=app.count["registered"] == 1)
    report(12)
    record("reading", 12)
    if scenario == "reconnect":
        app.disconnect(app.src)
        record("disconnected", None, accepted=app.src not in app.ready)
        now += 1
        app.connect(app.src)
        report(12, retained=True)
        record("retained_ignored", None, accepted=app.count["ignored"] == 1)
    elif scenario == "silence":
        now += device.ttl
        app.tick()
        record("expired", None)
    now += 1
    report(0)
    record("fresh_zero", 0)
    return {"simulated": True, "steps": steps, "passed": all(s["ok"] for s in steps)}


def guidance(model, firmware, path):
    if path not in PATHS:
        raise ValueError("unknown connection path")
    code = model_code(model)
    support = profile(model, firmware)
    if not code:
        action = "unsupported"
    elif path == "app":
        action = "keep"
    elif path == "mqtt":
        action = "observe"
    elif supports_setup(code, firmware):
        action = "lab"
    else:
        action = "no_setup"
    return {
        "model": code,
        "profile": support,
        "action": action,
        "coexistence": "unverified",
        "offline": True,
    }


def catalog():
    """Fixed, public examples only. Never read configuration or credentials."""
    return {
        "models": {
            code: {
                "firmware": spec.experimental_firmware,
                "setup": rehearse_setup()
                if supports_setup(code, spec.experimental_firmware)
                else None,
                "routes": {
                    mode: {path: guidance(code, version, path)["action"] for path in PATHS}
                    for mode, version in [("default", None), ("exact", spec.experimental_firmware)]
                },
                "exercises": {name: rehearse(code, name) for name in SCENARIOS},
            }
            for code, spec in MODELS.items()
        }
    }
