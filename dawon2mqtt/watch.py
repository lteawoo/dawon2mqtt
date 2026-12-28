"""Observe only compatible MQTT reports. Cleanup is separate and opt-in."""

import hashlib
import json
import os
import re
import secrets
import threading
import time
from pathlib import Path

from .protocol import KEY, VERSION, discovery, parse, readings
from .service import configure, endpoint, live_subscription
from .setup import Setup, _parse, _read, _write

TOPICS = ["dwd.v1/+/iot-server/" + kind + "/json" for kind in ("register", "notify")]


class Inventory:
    def __init__(self, cfg):
        self.cfg = cfg
        self.rows = {}
        self.rejected = set()

    def accept(self, msg):
        if msg.retain or msg.dup:
            return False
        parts = msg.topic.split("/")
        if len(parts) != 5 or "/".join([parts[0], "+", *parts[2:]]) not in TOPICS:
            return False
        key = parts[1]
        if not re.fullmatch(r"DAWONDNS-[A-Za-z0-9_-]{1,32}-[A-Fa-f0-9]{12}", key):
            return False
        kind = parts[3]
        try:
            _, data = parse(msg.payload, kind)
        except (ValueError, TypeError, RecursionError, OverflowError):
            return False
        serial = key.split("-")[-1].lower()
        if serial in self.rejected:
            return False
        model = key.removeprefix("DAWONDNS-")[:-13].replace("-", "_")
        reported = str(data.get("/3/0/1", {}).get("sv", "")).replace("-", "_")
        old = self.rows.get(serial)
        if (
            not KEY.fullmatch(key)
            or (reported and reported not in (model, "PM_" + model))
            or (old and old["key"] != key)
        ):
            if len(self.rejected) >= 256:
                return False
            self.rejected.add(serial)
            self.rows.pop(serial, None)
            return True
        if kind == "notify" and not readings(data, time.time()):
            return False
        if not old and len(self.rows) >= 64:
            return False
        version = str(data.get("/3/0/3", {}).get("sv", ""))
        if not VERSION.fullmatch(version):
            version = (old or {}).get("version")
        row = {"key": key, "version": version}
        self.rows[serial] = row
        return row != old

    def export(self):
        items = []
        versions = {}
        for serial, row in self.rows.items():
            alias = "found_" + hashlib.sha256(serial.encode()).hexdigest()[:10]
            items.append(
                {
                    "alias": alias,
                    "key": row["key"],
                    "name": KEY.fullmatch(row["key"])[1].replace("_", "-") + " · " + alias[-5:],
                }
            )
            if row["version"]:
                versions[alias] = row["version"]
        return {
            "scan": 1,
            "config": {**self.cfg, "devices": items},
            "versions": versions,
            "unsupported": len(self.rejected),
        }


def client_for(cfg, role):
    # Distinct client IDs prevent discovery from disconnecting the collector.
    return endpoint({**cfg, "instance": "scan" + secrets.token_hex(6)}, role)


def connect(cfg, role, client, topics=()):
    ready = threading.Event()

    def up(c, user, flags, code, props):
        if not code.is_failure:
            if topics:
                c.subscribe([(t, live_subscription()) for t in topics])
            else:
                ready.set()

    def subscribed(c, user, mid, codes, props):
        if codes and not any(code.is_failure for code in codes):
            ready.set()

    client.on_connect = up
    client.on_subscribe = subscribed
    client.connect(cfg[role]["host"], cfg[role]["port"])
    client.loop_start()
    if not ready.wait(8):
        raise TimeoutError("check MQTT login and topic permissions")


def observe(config, output, seconds):
    if output.exists() or output.is_symlink():
        raise ValueError("choose a new private inventory file")
    cfg = json.loads(_read(config))
    configure(cfg)
    inventory = Inventory(cfg)
    client = client_for(cfg, "source")
    dirty = threading.Event()
    lock = threading.Lock()

    def receive(c, u, msg):
        with lock:
            if inventory.accept(msg):
                dirty.set()

    client.on_message = receive
    try:
        connect(cfg, "source", client, TOPICS)

        os.close(os.open(output, os.O_CREAT | os.O_WRONLY | os.O_EXCL, 0o600))
        until = time.monotonic() + seconds
        dirty.set()
        while True:
            if dirty.wait(max(0, until - time.monotonic())):
                with lock:
                    data = inventory.export()
                    dirty.clear()
                _write(output, json.dumps(data).encode())
                print(
                    "candidates",
                    len(data["config"]["devices"]),
                    "unsupported",
                    data["unsupported"],
                    flush=True,
                )
            if time.monotonic() >= until:
                break
    finally:
        client.disconnect()
        client.loop_stop()


def retired(before, current):
    if before["instance"] != current["instance"] or before["destination"] != current["destination"]:
        raise ValueError("destination or instance changed")

    def topics(cfg):
        root = "dawon2mqtt/" + cfg["instance"]
        return {discovery(d, root, key)[0] for d in configure(cfg) for key in d.spec.by_key}

    return sorted(topics(before) - topics(current))


def cleanup(path, apply=False):
    setup = Setup(Path(path))
    with setup.writing():
        view, cfg, _, _, previous = setup._inspect()
        if not view["can_restore"] or previous is None:
            raise ValueError("need matching backup")
        topics = retired(_parse(previous)[0], cfg)
        print("retired Discovery topics", len(topics))
        if not apply or not topics:
            return
        client = client_for(cfg, "destination")
        try:
            connect(cfg, "destination", client)
            for topic in topics:
                result = client.publish(topic, b"", qos=1, retain=True)
                result.wait_for_publish(timeout=5)
                if not result.is_published():
                    raise TimeoutError("cleanup incomplete")
        finally:
            client.disconnect()
            client.loop_stop()
