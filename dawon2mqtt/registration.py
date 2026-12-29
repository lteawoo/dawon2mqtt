"""Receive-only registration diagnostics for an explicitly versioned MQTT trial."""

import math
import re
from collections import Counter

from .profiles import MODELS
from .protocol import VERSION


class Registration:
    """An observation of a source session, never proof of physical provisioning."""

    def __init__(self, device):
        self.device = device
        self.counts = Counter()
        self.reset()

    def reset(self, status="waiting"):
        self.state = status
        self.unmapped = Counter()
        self.fields = Counter()

    def conflicts(self, data):
        if self.state != "matched":
            return False
        if "/3/0/1" in data and str(data["/3/0/1"].get("sv", "")).replace("-", "_") not in (
            self.device.model,
            "PM_" + self.device.model,
        ):
            self.reset("wrong_model")
            return True
        if "/3/0/3" in data:
            version = str(data["/3/0/3"].get("sv", ""))
            if version not in (
                self.device.expected_firmware,
                "V" + self.device.expected_firmware,
                "v" + self.device.expected_firmware,
            ):
                self.reset("wrong_firmware")
                return True
        return False

    def register(self, model, firmware):
        self.counts["registrations"] += 1
        if model == "B5X":
            state = "ambiguous_model"
        elif model not in (self.device.model, "PM_" + self.device.model):
            state = "wrong_model" if model else "missing_model"
        elif not VERSION.fullmatch(firmware):
            state = "missing_firmware"
        elif firmware != self.device.expected_firmware:
            state = "wrong_firmware"
        else:
            state = "matched"
        self.reset(state)

    def observe(self, data):
        # Bound metadata and never store values, serials or arbitrary paths.
        for name in data:
            if name in self.device.spec.paths or not re.fullmatch(r"/100/0/[0-9]{1,3}", name):
                continue
            if name in self.unmapped or len(self.unmapped) < 32:
                self.unmapped[name] += 1

    def summary(self):
        return {
            "state": self.state,
            "topic_model": self.device.topic_model or self.device.model,
            "expected": self.device.expected_firmware,
            "registrations": self.counts["registrations"],
            "ignored_before_match": self.counts["blocked"],
            "accepted": dict(self.fields),
            "unmapped_paths": dict(self.unmapped),
        }


def report(doc, now):
    """Do not expose aliases, IDs, raw data or private configuration."""
    age = now - doc["at"]
    if not math.isfinite(age) or not 0 <= age < 15 or doc.get("demo"):
        raise ValueError("requires a current collector report")
    source = doc["source"] is True
    result = []
    for index, row in enumerate(doc["devices"].values(), 1):
        reg = row.get("registration")
        if not reg:
            continue
        state = reg["state"]
        if state not in {
            "waiting",
            "wrong_model",
            "ambiguous_model",
            "missing_model",
            "wrong_firmware",
            "missing_firmware",
            "matched",
        }:
            raise ValueError("invalid registration")
        matched = source and state == "matched" and row["firmware"] == reg["expected"]
        fresh = [
            field
            for field in ("relay", "power")
            if matched
            and reg["accepted"].get(field, 0) > 0
            and field in row["current"]
            and row["age_s"][field] + age < row["ttl"]
        ]
        result.append(
            {
                "position": index,
                "registration": state if source else "disconnected",
                "model": row["model"] if row["model"] in MODELS else "unknown",
                "expected_firmware": reg["expected"]
                if VERSION.fullmatch(reg["expected"])
                else "unknown",
                "observed_firmware": row["firmware"]
                if source and state != "waiting" and VERSION.fullmatch(row.get("firmware") or "")
                else None,
                "blocked_messages": int(reg["ignored_before_match"]),
                "fresh": fresh,
                "receiving": len(fresh) == 2,
                "unmapped_paths": {
                    k: v
                    for k, v in reg["unmapped_paths"].items()
                    if re.fullmatch(r"/100/0/[0-9]{1,3}", k) and type(v) is int
                },
            }
        )
    return {
        "devices": result,
        "receiving": bool(result) and all(d["receiving"] for d in result),
        "scope": "versioned_mqtt_input_only",
    }
