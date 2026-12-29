"""Keep device and Home Assistant transports independent."""

import hashlib
import json
import signal
import ssl
import threading
import time
from collections import Counter
from pathlib import Path

import paho.mqtt.client as mqtt

from .meter import Meter, bridge_values
from .protocol import (
    SLUG,
    VERSION,
    Device,
    clock_reply,
    discovery,
    parse,
    profile,
    read_request,
    readings,
    relay_request,
)
from .registration import Registration


def configure(cfg):
    if not SLUG.fullmatch(cfg["instance"]) or set(cfg) - {
        "instance",
        "source",
        "destination",
        "devices",
    }:
        raise ValueError("bad installation")
    devices = [Device(**item) for item in cfg["devices"]]
    if (
        not isinstance(cfg["devices"], list)
        or len(devices) > 64
        or len({d.alias for d in devices}) != len(devices)
        or len({d.key.lower().split("-")[-1] for d in devices}) != len(devices)
    ):
        raise ValueError("select unique devices")
    for endpoint in ("source", "destination"):
        c = cfg[endpoint]
        if set(c) - {"host", "port", "username", "password_file", "ca", "allow_lan_plaintext"}:
            raise ValueError("unknown broker option")
        if not c["host"] or type(c["port"]) is not int or not 1 <= c["port"] <= 65535:
            raise ValueError("bad address")
        if bool(c.get("username")) != bool(c.get("password_file")):
            raise ValueError("both username and password file required")
        if (
            c["host"] not in ("127.0.0.1", "localhost", "::1")
            and not c.get("ca")
            and (c.get("allow_lan_plaintext") is not True or not c.get("username"))
        ):
            raise ValueError("use TLS or explicitly approve a private authenticated broker")
    return devices


def live_subscription():
    # MQTT 5 must preserve RETAIN on new publishes too, so the message handler
    # can reject them even when the client was already connected.
    return mqtt.SubscribeOptions(qos=0, retainAsPublished=True, retainHandling=2)


class Adapter:
    def __init__(self, cfg, src, dst, clock=time.time):
        self.devices = configure(cfg)
        self.root = "dawon2mqtt/" + cfg["instance"]
        self.src, self.dst, self.clock = src, dst, clock
        self.routes = {
            d.rx + k + "/json": (d, k)
            for d in self.devices
            for k in ("register", "notify", "timesync")
        }
        self.commands = {self.base(d) + "/set": d for d in self.devices if d.control}
        self.ready = set()
        self.last = {}
        self.enabled = set()
        self.reported = set()
        self.replay_at = {}
        self.fields = set()
        self.fw = {}
        self.mismatched = set()
        self.registrations = {d.alias: Registration(d) for d in self.devices if d.expected_firmware}
        self.next = {}
        self.pending = {}
        self.count = Counter()
        self.serial = 100
        self.retry_at = None
        self.lock = threading.RLock()
        self.meters = {d.alias: Meter() for d in self.devices}
        self.water = {}
        self.dirty = False
        self.identity = hashlib.sha256(
            json.dumps(
                [
                    self.root,
                    [
                        (d.alias, d.key, d.expected_firmware, d.topic_model)
                        if d.expected_firmware
                        else (d.alias, d.key)
                        for d in self.devices
                    ],
                ]
            ).encode()
        ).hexdigest()

    def checkpoint(self, path, restore=False):
        if restore:
            if path.exists():
                obj = json.loads(path.read_text())
                if obj["schema"] != 1 or obj["identity"] != self.identity:
                    raise ValueError("checkpoint does not match devices")
                self.water = {tuple(key.split("/")): stamp for key, stamp in obj["water"].items()}
                self.mismatched = set(obj["conflict"])
            return
        if self.dirty:
            tmp = path.with_name(path.name + ".next")
            tmp.write_text(
                json.dumps(
                    {
                        "schema": 1,
                        "identity": self.identity,
                        "conflict": sorted(self.mismatched),
                        "water": {"/".join(key): v for key, v in self.water.items()},
                    }
                )
            )
            tmp.replace(path)
            self.dirty = False

    def base(self, d):
        return self.root + "/" + d.alias

    def emit(self, topic, value, retain=False):
        if self.dst in self.ready:
            rc = self.dst.publish(topic, value, qos=1, retain=retain)
            if rc.rc:
                self.count["output_error"] += 1
                self.retry_at = self.clock() + 5
                return False
            return True
        return False

    def connect(self, client):
        self.ready.add(client)
        if client == self.src:
            for topic in self.routes:
                client.subscribe(topic, options=live_subscription())
            self.next.clear()
        else:
            client.subscribe("homeassistant/status")
            for topic in self.commands:
                client.subscribe(topic, options=live_subscription())
            self.announce()

    def disconnect(self, client):
        self.ready.discard(client)
        if client == self.src:
            self.pending.clear()
            self.enabled.clear()
            self.replay_at.clear()
            self.last.clear()
            for registration in self.registrations.values():
                registration.restart()
            for meter in self.meters.values():
                meter.disconnect()
            self.tick()
        else:
            self.reported.clear()

    def announce(self):
        self.reported.clear()
        for d in self.devices:
            for field in d.spec.by_key:
                key = (d.alias, field)
                self.emit(
                    self.base(d) + "/" + d.spec.by_key[field].topic + "/available", "offline", True
                )
                if key in self.fields or key in self.last:
                    self.publish_value(d, field, announce=True)
        self.emit(self.root + "/status", "online", True)

    def fresh(self, d, k):
        row = self.last.get((d.alias, k))
        return bool(row and self.src in self.ready and -20 <= self.clock() - row[1] < d.ttl)

    def publish_value(self, d, k, announce=False):
        key = (d.alias, k)
        if self.dst not in self.ready:
            return
        if announce or key not in self.fields:
            if not self.emit(*discovery(d, self.root, k), True):
                return
            self.fields.add(key)
            self.replay_at[key] = self.clock() + 2
        topic = self.base(d) + "/" + d.spec.by_key[k].topic
        if self.fresh(d, k):
            if not self.emit(topic, str(self.last[key][0])):
                return
            if key not in self.reported:
                if not self.emit(topic + "/available", "online", True):
                    return
                self.reported.add(key)
        elif key in self.reported:
            self.emit(topic + "/available", "offline", True)
            self.reported.remove(key)

    def send(self, d, payload):
        if self.src not in self.ready:
            return False
        return self.src.publish(d.tx, payload, qos=0, retain=False).rc == 0

    def clear_readings(self, d):
        self.meters[d.alias].disconnect()
        self.dirty = True
        self.enabled.discard(d.alias)
        self.pending.pop(d.alias, None)
        for field in d.spec.by_key:
            self.last.pop((d.alias, field), None)
            if (d.alias, field) in self.reported:
                self.publish_value(d, field)

    def message(self, client, topic, payload, retained=False, duplicate=False):
        if retained or duplicate or client not in self.ready:
            self.count["ignored"] += 1
            return
        now = self.clock()
        if client == self.dst:
            if topic == "homeassistant/status" and payload == b"online":
                self.announce()
            elif topic in self.commands:
                d = self.commands[topic]
                if (
                    payload not in (b"ON", b"OFF")
                    or d.alias not in self.enabled
                    or not self.fresh(d, "relay")
                    or d.alias in self.pending
                ):
                    self.count["blocked"] += 1
                    return
                desired = payload.decode()
                if self.last[d.alias, "relay"][0] == desired:
                    return
                self.serial += 1
                if self.send(d, relay_request(self.serial, desired == "ON")):
                    self.pending[d.alias] = (desired, now + 10)
            return
        if topic not in self.routes:
            return
        d, kind = self.routes[topic]
        registration = self.registrations.get(d.alias)
        try:
            sid, data = parse(payload, kind)
        except (ValueError, TypeError, OverflowError, RecursionError):
            self.count["malformed"] += 1
            if registration:
                registration.session[
                    "malformed_register" if kind == "register" else "malformed"
                ] += 1
            if registration and kind == "register":
                self.clear_readings(d)
                self.fw.pop(d.alias, None)
                registration.reset()
            return
        if registration:
            registration.record(kind, data)
        if kind == "register":
            self.clear_readings(d)
            model = str(data.get("/3/0/1", {}).get("sv", "")).replace("-", "_")
            version = str(data.get("/3/0/3", {}).get("sv", ""))
            if registration:
                version = version[1:] if version.startswith(("V", "v")) else version
                registration.register(model, version)
            self.fw[d.alias] = version if VERSION.fullmatch(version) else "unknown"
            if (model or d.alias in self.mismatched) and model not in (d.model, "PM_" + d.model):
                self.mismatched.add(d.alias)
                self.count["model_conflict"] += 1
                return
            self.mismatched.discard(d.alias)
            if registration and registration.state != "matched":
                self.count["registration_rejected"] += 1
                return
            if (
                not registration
                and model in (d.model, "PM_" + d.model)
                and profile(d.model, version) == "experimental"
            ):
                self.enabled.add(d.alias)
                self.next[d.alias] = 0
            self.count["registered"] += 1
            return
        if registration and registration.conflicts(data):
            self.clear_readings(d)
            self.fw.pop(d.alias, None)
            self.count["registration_rejected"] += 1
        if registration and registration.state != "matched":
            registration.counts["blocked"] += 1
            return
        if d.alias in self.mismatched:
            return
        if kind == "timesync":
            if d.sync_clock and d.alias in self.enabled:
                self.send(d, clock_reply(sid, now))
            return
        if registration:
            registration.observe(data)
        if "/100/0/21" in data:
            self.count["unclassified_energy"] += 1
        for k, (value, stamp) in readings(data, now, d.spec).items():
            key = d.alias, k
            if stamp is not None and (
                now - stamp >= d.ttl
                or stamp <= self.water.get(key, 0)
                # A lagging sensor clock is not comparable to a receipt-only
                # observation. Keep the conservative barrier for relay commands.
                or (k == "relay" and key in self.last and stamp < self.last[key][1])
            ):
                self.count["old"] += 1
                continue
            if stamp is not None:
                self.water[key] = stamp
                self.dirty = True
            meter = self.meters[d.alias]
            if k == "power" and key in self.last and (stamp is None) != (self.last[key][2] is None):
                # Receipt and device clocks can disagree. Start a new interval at each handoff.
                meter.disconnect()
            meter.sample(k, value, stamp if stamp is not None else now, now, d.ttl)
            self.last[key] = (value, stamp if stamp is not None else now, stamp)
            self.count["accepted"] += 1
            if registration:
                registration.fields[k] += 1
            if k == "relay" and d.alias in self.pending and self.pending[d.alias][0] == value:
                self.pending.pop(d.alias)
                self.count["confirmed"] += 1
            self.publish_value(d, k)

    def tick(self):
        now = self.clock()
        if self.retry_at is not None and now >= self.retry_at and self.dst in self.ready:
            self.retry_at = None
            self.announce()
        for d in self.devices:
            if d.alias in self.pending and now >= self.pending[d.alias][1]:
                self.pending.pop(d.alias)
                self.count["unconfirmed"] += 1
            if (
                d.poll
                and d.alias in self.enabled
                and self.src in self.ready
                and now >= self.next.get(d.alias, 0)
            ):
                self.serial += 1
                self.send(d, read_request(self.serial, d.spec))
                self.next[d.alias] = now + d.poll
            for field in d.spec.by_key:
                key = (d.alias, field)
                if key in self.replay_at and now >= self.replay_at[key]:
                    del self.replay_at[key]
                    if self.fresh(d, field):
                        self.publish_value(d, field)
                if key in self.reported and not self.fresh(d, field):
                    self.publish_value(d, field)

    def status(self):
        return {
            "at": int(self.clock()),
            "source": self.src in self.ready,
            "destination": self.dst in self.ready,
            "counts": dict(self.count),
            "devices": {
                d.alias: {
                    "name": d.name,
                    "model": d.model,
                    "ttl": d.ttl,
                    "values": {
                        k: self.last[d.alias, k][0] for k in d.spec.by_key if self.fresh(d, k)
                    },
                    "received": self.meters[d.alias].arrival.copy(),
                    "clock": {
                        k: "source" if v[2] is not None else "receipt"
                        for (a, k), v in self.last.items()
                        if a == d.alias
                    },
                    "meter": self.meters[d.alias].summary(),
                    "bridge": bridge_values(
                        {
                            k: self.last[d.alias, k][0]
                            for k in ("power", "relay")
                            if self.fresh(d, k)
                        }
                    ),
                    "firmware": self.fw.get(d.alias),
                    **(
                        {"registration": self.registrations[d.alias].summary()}
                        if d.alias in self.registrations
                        else {}
                    ),
                    "active_profile": d.alias in self.enabled,
                    "model_conflict": d.alias in self.mismatched,
                    "writable": d.control
                    and d.alias in self.enabled
                    and self.fresh(d, "relay")
                    and self.dst in self.ready,
                    "current": [k for k in d.spec.by_key if self.fresh(d, k)],
                    "age_s": {
                        k: max(0, round(self.clock() - self.last[d.alias, k][1]))
                        for k in d.spec.by_key
                        if (d.alias, k) in self.last
                    },
                }
                for d in self.devices
            },
        }


def endpoint(config, role):
    c = config[role]
    client = mqtt.Client(
        mqtt.CallbackAPIVersion.VERSION2,
        client_id="d2m-" + config["instance"] + "-" + role,
        protocol=mqtt.MQTTv5,
    )
    if c.get("username"):
        client.username_pw_set(c["username"], Path(c["password_file"]).read_text().strip())
    if c.get("ca"):
        client.tls_set_context(ssl.create_default_context(cafile=c["ca"]))
    client.reconnect_delay_set(1, 25)
    client.max_queued_messages_set(2048)
    return client


def run(cfg, health, state=None):
    configure(cfg)
    src, dst = [endpoint(cfg, key) for key in ("source", "destination")]
    app = Adapter(cfg, src, dst)
    if state:
        app.checkpoint(state, restore=True)
    dst.will_set(app.root + "/status", "offline", 1, True)
    stop = threading.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: stop.set())

    def connected(c, u, flags, code, props):
        if not code.is_failure:
            with app.lock:
                app.connect(c)

    def disconnected(c, *args):
        with app.lock:
            app.disconnect(c)

    def received(c, u, m):
        with app.lock:
            app.message(c, m.topic, m.payload, m.retain, m.dup)

    for client, key in [(dst, "destination"), (src, "source")]:
        client.on_connect = connected
        client.on_disconnect = disconnected
        client.on_message = received
        options = cfg[key]
        client.connect_async(options["host"], options["port"], 30)
        client.loop_start()
    try:
        while not stop.wait(1):
            with app.lock:
                app.tick()
                status = app.status()
                if state:
                    app.checkpoint(state)
            if health:
                tmp = health.with_name(health.name + ".next")
                tmp.write_text(json.dumps(status))
                tmp.replace(health)
    finally:
        if dst.is_connected():
            dst.publish(app.root + "/status", "offline", 1, True).wait_for_publish(3)
        for client in (src, dst):
            client.disconnect()
            client.loop_stop()
        if state:
            app.checkpoint(state)
