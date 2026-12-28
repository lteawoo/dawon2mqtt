"""Read-only projection for the shared local management UI."""

import math
import time

from .profiles import B5, DEMO_PROFILES, MODELS
from .protocol import KEY, SLUG, VERSION

COUNTERS = (
    "accepted",
    "ignored",
    "malformed",
    "old",
    "output_error",
    "model_conflict",
    "unclassified_energy",
)
METER_KEYS = ("estimated_kwh", "covered_s", "skipped_s", "p95_s", "max_s", "samples")


def unavailable(status):
    return {
        "schema": 1,
        "product": "dawon",
        "demo": False,
        "updated_at": None,
        "stale": True,
        "connections": [{"id": key, "status": status} for key in ("source", "destination")],
        "devices": [],
        "counts": {},
    }


def _number(value):
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


def _field(device, field, source, expired, elapsed):
    key = field.key
    received = device["received"].get(key)
    if received is not None and not _number(received):
        raise ValueError("invalid receipt time")
    age = device["age_s"].get(key)
    if age is not None and not _number(age):
        raise ValueError("invalid measurement age")
    value = device["values"].get(key)
    valid = value in ("ON", "OFF") if field.id == "relay" else _number(value)
    if expired:
        status = "stale"
    elif source != "current":
        status = source
    elif device["model_conflict"]:
        status = "error"
    elif received is None:
        status = "waiting"
    elif age is None or age + elapsed >= device["ttl"] or key not in device["current"]:
        status = "stale"
    elif valid:
        status = "current"
    else:
        status = "error"
    return {
        "id": field.id,
        **({"channel": field.channel} if field.channel else {}),
        "status": status,
        "value": value if status == "current" else None,
        "unit": field.capability.unit,
        "at": received,
    }


def public_status(doc, *, demo=False):
    """Only the CLI can select demo mode. Never forward arbitrary health fields."""
    updated = doc["at"]
    if not _number(updated) or not isinstance(doc["devices"], dict):
        raise ValueError("invalid report")
    elapsed = 0 if demo else time.time() - updated
    expired = not 0 <= elapsed < 15
    result = unavailable("stale")
    result.update(updated_at=updated, stale=expired, demo=demo)
    counts = doc.get("counts", {})
    result["counts"] = {
        key: value for key in COUNTERS if type(value := counts.get(key, 0)) is int and value >= 0
    }
    for connection in result["connections"]:
        online = doc[connection["id"]]
        if type(online) is not bool:
            raise ValueError("invalid broker status")
        if not expired:
            connection["status"] = "current" if online else "offline"
    source = result["connections"][0]["status"]
    for alias, device in doc["devices"].items():
        if not SLUG.fullmatch(alias) or not _number(device["ttl"]):
            raise ValueError("invalid device")
        name = device.get("name", alias)
        if not isinstance(name, str) or KEY.search(name) or not 1 <= len(name) <= 60:
            name = alias
        model = device["model"]
        spec = MODELS.get(model)
        if spec is None:
            # Preserve the v1 error rows without treating unknown telemetry as valid.
            device = dict(device, model_conflict=True)
        version = device.get("firmware")
        meter = device.get("meter", {})
        if type(device["model_conflict"]) is not bool:
            raise ValueError("invalid model status")
        result["devices"].append(
            {
                "id": alias,
                "name": name,
                "ttl": device["ttl"],
                "firmware": version
                if isinstance(version, str) and VERSION.fullmatch(version)
                else None,
                "model_conflict": device["model_conflict"],
                **(
                    {
                        "meter": {
                            key: meter[key] if _number(meter.get(key)) else None
                            for key in METER_KEYS
                        }
                    }
                    if spec and "power" in spec.by_key
                    else {}
                ),
                "model": model if spec else None,
                "kind": spec.kind if spec else None,
                "fields": [
                    _field(device, f, source, expired, elapsed) for f in (spec or B5).fields
                ],
            }
        )
    return result


def example_devices(now):
    """Additional dashboard-only examples with no device identities or MQTT paths."""
    samples = {
        "strip": (
            "Power strip",
            {"power": 34, "1:relay": "ON", "2:relay": "OFF", "3:relay": "ON", "4:relay": "OFF"},
        ),
        "switch": ("Wall switch", {"1:relay": "ON", "2:relay": "OFF"}),
        "meter": ("Power meter", {"power": 0, "voltage": 220, "current": 0, "factor": 0}),
    }
    for kind, (name, values) in samples.items():
        spec = DEMO_PROFILES[kind]
        measurements = {
            "ttl": 600,
            "current": list(values),
            "received": dict.fromkeys(values, now),
            "age_s": dict.fromkeys(values, 0),
            "values": values,
            "model_conflict": False,
        }
        yield {
            "id": "demo_" + kind,
            "kind": kind,
            "name": name,
            "model": None,
            "firmware": None,
            "model_conflict": False,
            "simulated": True,
            "ttl": measurements["ttl"],
            "fields": [_field(measurements, f, "current", False, 0) for f in spec.fields],
        }
