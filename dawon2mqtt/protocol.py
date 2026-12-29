"""Pure device parsing. Do not infer accumulated energy from an undocumented field."""

import json
import math
import re
from dataclasses import dataclass

from .profiles import B5, MODELS

_MODELS = "|".join(re.escape(k).replace("_", "[_-]") for k in MODELS)
KEY = re.compile(r"DAWONDNS-(" + _MODELS + r")-([A-Fa-f0-9]{12})")
SLUG = re.compile("[a-z][a-z0-9_]{0,39}")
VERSION = re.compile(r"[0-9]{1,2}(?:\.[0-9]{1,4}){2}")


def model_code(model):
    model = model.upper().replace("-", "").replace("_", "").removeprefix("PM")
    return next((code for code in MODELS if code.replace("_", "") == model), None)


def profile(model, firmware):
    code = model_code(model)
    if not code:
        return "unsupported"
    version = MODELS[code].experimental_firmware
    return "experimental" if version and firmware == version else "passive"


def _unique_keys(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("ambiguous MQTT object")
    return obj


def parse(payload, kind):
    if not payload or len(payload) > 16384:
        raise ValueError("invalid size")
    doc = json.loads(payload, object_pairs_hook=_unique_keys)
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


def readings(data, now, spec=B5):
    valid = {}
    for path, entry in data.items():
        field = spec.paths.get(path)
        if not field:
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
            if field.id == "relay":
                flag = str(raw).lower()
                if flag not in ("true", "false"):
                    continue
                value = "ON" if flag == "true" else "OFF"
            else:
                if isinstance(raw, bool):
                    continue
                value = float(raw)
                if not 0 <= value <= field.capability.raw_limit:
                    continue
                if field.id == "factor":
                    value = round(100 * value, 4)
        except (ValueError, TypeError, OverflowError):
            continue
        valid[field.key] = (value, stamp)
    return valid


def packet(sid, op, items):
    return json.dumps({"sid": str(sid), "msg": {"o": op, "e": items}}, separators=(",", ":"))


def read_request(sid, spec=B5):
    return packet(sid, "r", [{"n": path} for path in spec.paths])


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
    expected_firmware: str | None = None
    topic_model: str | None = None

    def __post_init__(self):
        if (
            not SLUG.fullmatch(self.alias)
            or not KEY.fullmatch(self.key)
            or not self.name.strip()
            or len(self.name) > 60
        ):
            raise ValueError("invalid device")
        if self.topic_model is not None and not (
            self.topic_model == "B5X" and self.model == "B530_W" and self.expected_firmware
        ):
            raise ValueError("shared B5X topics require a versioned B530-W trial")
        if self.expected_firmware is not None and (
            not isinstance(self.expected_firmware, str)
            or not VERSION.fullmatch(self.expected_firmware)
            or self.control
            or self.poll
            or self.sync_clock
        ):
            raise ValueError("firmware validation requires an exact version and read-only settings")
        if type(self.control) is not bool or type(self.sync_clock) is not bool:
            raise ValueError("use booleans")
        if type(self.ttl) is not int or not 30 <= self.ttl <= 86400:
            raise ValueError("invalid ttl")
        if type(self.poll) is not int or self.poll and not 15 <= self.poll <= self.ttl / 2:
            raise ValueError("invalid poll")
        if (self.control or self.poll or self.sync_clock) and not self.spec.experimental_firmware:
            raise ValueError("passive profile only")

    @property
    def model(self):
        return KEY.fullmatch(self.key)[1].replace("-", "_")

    @property
    def spec(self):
        return MODELS[self.model]

    @property
    def topic_key(self):
        if self.topic_model:
            return "DAWONDNS-" + self.topic_model + "-" + self.key.rsplit("-", 1)[1]
        return self.key

    @property
    def tx(self):
        return "dwd.v1/iot-server/" + self.topic_key

    @property
    def rx(self):
        return "dwd.v1/" + self.topic_key + "/iot-server/"


def discovery(device, root, field):
    endpoint = device.spec.by_key[field]
    capability = endpoint.capability
    entity = field.replace(":", "_")
    channel = f"{root}/{device.alias}"
    uid = channel.replace("/", "_")
    domain = "sensor"
    data = {
        "name": endpoint.id.title() + (" " + endpoint.channel if endpoint.channel else ""),
        "unique_id": uid + "_" + entity,
        "device": {
            "identifiers": [uid],
            "name": device.name,
            "manufacturer": "Dawon",
            "model": device.model,
        },
        "state_topic": channel + "/" + endpoint.topic,
        "availability_mode": "all",
        "availability": [
            {"topic": root + "/status"},
            {"topic": channel + "/" + endpoint.topic + "/available"},
        ],
    }
    if endpoint.id == "relay":
        # The only implemented command targets the original single relay.
        writable = (
            device.control and endpoint.channel is None and bool(device.spec.experimental_firmware)
        )
        domain = "switch" if writable else "binary_sensor"
        data["device_class"] = "outlet" if writable else "power"
        if writable:
            data["command_topic"] = channel + "/set"
    else:
        data.update(
            device_class=capability.device_class,
            unit_of_measurement=capability.unit,
            state_class="measurement",
        )
    return "homeassistant/" + domain + "/" + uid + "/" + entity + "/config", json.dumps(
        data, ensure_ascii=False
    )
