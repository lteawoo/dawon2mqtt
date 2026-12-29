"""Compare private HA inventory with the adapter's actual Discovery payloads offline."""

import json
import re
from pathlib import Path

from .protocol import VERSION, discovery, profile
from .service import Adapter
from .setup import _INVALID, _parse, _read, _unique

_FIELDS = ("relay", "power", "energy")
_UNITS = {"power": "W", "energy": "kWh"}
_CLASSES = {"power": ("measurement",), "energy": ("total", "total_increasing")}


def _inventory(path, devices):
    doc = json.loads(_read(Path(path)), object_pairs_hook=_unique)
    if not isinstance(doc, dict) or set(doc) != {d.alias for d in devices}:
        raise ValueError("inventory must cover exactly the configured devices")
    return doc


def _generated(device, root):
    result = {}
    for key in _FIELDS:
        if key in device.spec.by_key:
            topic, body = discovery(device, root, key)
            result[key] = dict(json.loads(body), domain=topic.split("/")[1])
    return result


def _compare(field, previous, target, seen):
    issues = []
    domain = "switch" if field == "relay" else "sensor"
    if not isinstance(previous, dict):
        return ["missing_baseline"]
    entity = previous.get("entity_id")
    if not isinstance(entity, str) or not re.fullmatch(domain + r"\.[a-z0-9_]+", entity):
        issues.append("entity_id")
    if field in _UNITS:
        if previous.get("statistic_id") != entity or not entity:
            issues.append("statistic_id")
        if previous.get("unit_of_measurement") != _UNITS[field]:
            issues.append("unit")
        if previous.get("state_class") not in _CLASSES[field]:
            issues.append("state_class")
    keys = ["entity_id", "unique_id", "state_topic"]
    if field == "relay":
        keys.append("command_topic")
    for key in keys:
        value = previous.get(key)
        namespace = "topic" if key.endswith("_topic") else key
        if not isinstance(value, str) or not value.strip():
            issues.append("missing_" + key)
        elif (namespace, value) in seen:
            issues.append("duplicate_" + namespace)
        else:
            seen.add((namespace, value))
        if target and key != "entity_id" and value != target.get(key):
            issues.append("changed_" + key)
    if target and field in _UNITS:
        for key in ("state_class", "unit_of_measurement"):
            if target.get(key) != previous.get(key):
                issues.append("changed_" + key)
    return issues


def _review(device, root, previous, seen):
    targets = _generated(device, root)
    issues = []
    if previous is not None:
        if previous.get("key") != device.key:
            issues.append("device_key")
        firmware = previous.get("firmware")
        if not isinstance(firmware, str) or not VERSION.fullmatch(firmware):
            issues.append("firmware")
        elif device.expected_firmware and device.expected_firmware != firmware:
            issues.append("firmware_mismatch")
        elif device.control and profile(device.model, firmware) != "experimental":
            issues.append("firmware_control")
        old, new = previous.get("old_publishing"), previous.get("new_publishing")
        if type(old) is not bool or type(new) is not bool:
            issues.append("publisher_status_unknown")
        elif old and new:
            issues.append("overlapping_publishers")
        elif new:
            issues.append("candidate_already_publishing")
        elif old:
            issues.append("old_publisher_active")

    fields = {}
    for field in _FIELDS:
        target = targets.get(field)
        reasons = []
        if not target:
            reasons.append("unsupported")
        elif field == "relay":
            if target["domain"] != "switch" or not target.get("command_topic"):
                reasons.append("read_only")
        elif (
            target["domain"] != "sensor"
            or target["device_class"] != field
            or target.get("state_class") not in _CLASSES[field]
            or target.get("unit_of_measurement") != _UNITS[field]
        ):
            reasons.append("incompatible_sensor")
        if previous is not None:
            reasons.extend(_compare(field, previous.get(field), target, seen))
        fields[field] = {"domain": target["domain"] if target else None, "issues": reasons}
    return {"model": device.model, "issues": issues, "fields": fields}


def preflight(config, baseline=None):
    """Assess configuration shape only. Never read broker secrets or emit local identities."""
    report = {"offline": True, "ready": False, "issues": [], "devices": []}
    try:
        cfg, devices = _parse(_read(Path(config)))
        if not devices:
            raise ValueError("empty configuration")
        root = Adapter(cfg, None, None).root
    except _INVALID:
        report["issues"].append("invalid_config")
        return report
    previous = {}
    if baseline is None:
        report["issues"].append("baseline_required")
    else:
        try:
            previous = _inventory(baseline, devices)
            if any(not isinstance(row, dict) for row in previous.values()):
                raise ValueError("invalid device row")
        except _INVALID:
            report["issues"].append("invalid_baseline")
            previous = {}
    seen = set()
    rows = [_review(d, root, previous.get(d.alias), seen) for d in devices]
    report["devices"] = rows
    report["ready"] = not report["issues"] and not any(
        row["issues"] or any(field["issues"] for field in row["fields"].values()) for row in rows
    )
    return report
