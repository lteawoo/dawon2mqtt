"""Pure device parsing. Do not infer accumulated energy from an undocumented field."""

import json
import math
import re
from dataclasses import dataclass

FIELDS = {
    "relay": ("31", None, None, None),
    "power": ("11", "power", "W", 100000),
    "voltage": ("1", "voltage", "V", 500),
    "current": ("2", "current", "A", 100),
    "factor": ("3", "power_factor", "%", 1),
}
PATHS = {"/100/0/" + v[0]: k for k, v in FIELDS.items()}
KEY = re.compile(r"DAWONDNS-(B5(?:30|40)[_-]WE?)-([A-Fa-f0-9]{12})")
SLUG = re.compile("[a-z][a-z0-9_]{0,39}")
VERSION = re.compile(r"[0-9]{1,2}(?:\.[0-9]{1,4}){2}")


def profile(model, firmware):
    model = model.upper().replace("-", "").replace("_", "").removeprefix("PM")
    if model == "B540W" and firmware == "1.01.24":
        return "experimental"
    if model in {"B530W", "B530WE", "B540W", "B540WE"}:
        return "passive"
    return "unsupported"


def parse(payload, kind):
    if not payload or len(payload) > 16384:
        raise ValueError("invalid size")
    doc = json.loads(payload)
    if not isinstance(doc, dict) or not isinstance(doc.get("msg"), dict):
        raise TypeError("expected message")
    msg = doc["msg"]
    if msg.get("o") != {"register": "rg", "notify": "n", "timesync": "tisyn"}[kind]:
        raise ValueError("invalid operation")
    sid = str(doc.get("sid", ""))
    if not re.fullmatch("[0-9]{1,12}", sid):
        raise ValueError("invalid sid")
    items = msg.get("e", [])
    if not isinstance(items, list) or len(items) > 100:
        raise ValueError("invalid entries")
    data = {}
    for item in items:
        if not isinstance(item, dict) or not isinstance(item.get("n"), str):
            raise TypeError("invalid item")
        path = item["n"]
        if path in data:
            raise ValueError("duplicate field")
        data[path] = item
    return sid, data


def readings(data, now):
    valid = {}
    for path, entry in data.items():
        key = PATHS.get(path)
        if not key:
            continue
        raw = entry.get("sv")
        when = entry.get("ti")
        try:
            if when in (None, "", 0, "0"):
                stamp = None
            else:
                stamp = float(when)
                if not math.isfinite(stamp) or stamp > now + 20 or stamp < 1_500_000_000:
                    continue
            if key == "relay":
                flag = str(raw).lower()
                if flag not in ("true", "false"):
                    continue
                value = "ON" if flag == "true" else "OFF"
            else:
                if isinstance(raw, bool):
                    continue
                value = float(raw)
                if not 0 <= value <= FIELDS[key][3]:
                    continue
                if key == "factor":
                    value = round(100 * value, 4)
        except (ValueError, TypeError, OverflowError):
            continue
        valid[key] = (value, stamp)
    return valid


def packet(sid, op, items):
    return json.dumps({"sid": str(sid), "msg": {"o": op, "e": items}}, separators=(",", ":"))


def read_request(sid):
    return packet(sid, "r", [{"n": path} for path in PATHS])


def relay_request(sid, on):
    if type(on) is not bool:
        raise ValueError("explicit state required")
    return packet(sid, "e", [{"n": "/100/0/31", "sv": str(on).lower()}])


def clock_reply(sid, now):
    return packet(sid, "w", [{"n": "/99/0/1", "sv": str(int(now))}])


@dataclass(frozen=True)
class Device:
    alias: str
    name: str
    key: str
    poll: int = 0
    ttl: int = 240
    control: bool = False
    sync_clock: bool = False

    def __post_init__(self):
        if (
            not SLUG.fullmatch(self.alias)
            or not KEY.fullmatch(self.key)
            or not self.name.strip()
            or len(self.name) > 60
        ):
            raise ValueError("invalid device")
        if type(self.control) is not bool or type(self.sync_clock) is not bool:
            raise ValueError("use booleans")
        if type(self.ttl) is not int or not 30 <= self.ttl <= 86400:
            raise ValueError("invalid ttl")
        if type(self.poll) is not int or self.poll and not 15 <= self.poll <= self.ttl / 2:
            raise ValueError("invalid poll")
        if (self.control or self.poll or self.sync_clock) and self.model != "B540_W":
            raise ValueError("passive profile only")

    @property
    def model(self):
        return KEY.fullmatch(self.key)[1].replace("-", "_")

    @property
    def tx(self):
        return "dwd.v1/iot-server/" + self.key

    @property
    def rx(self):
        return "dwd.v1/" + self.key + "/iot-server/"


def discovery(device, root, field):
    _, dc, unit, _ = FIELDS[field]
    channel = f"{root}/{device.alias}"
    uid = channel.replace("/", "_")
    domain = "sensor"
    data = {
        "name": field.title(),
        "unique_id": uid + "_" + field,
        "device": {
            "identifiers": [uid],
            "name": device.name,
            "manufacturer": "Dawon",
            "model": device.model,
        },
        "state_topic": channel + "/" + field,
        "availability_mode": "all",
        "availability": [
            {"topic": root + "/status"},
            {"topic": channel + "/" + field + "/available"},
        ],
    }
    if field == "relay":
        domain = "switch" if device.control else "binary_sensor"
        data["device_class"] = "outlet" if device.control else "power"
        if device.control:
            data["command_topic"] = channel + "/set"
    else:
        data.update(device_class=dc, unit_of_measurement=unit, state_class="measurement")
    return "homeassistant/" + domain + "/" + uid + "/" + field + "/config", json.dumps(
        data, ensure_ascii=False
    )
