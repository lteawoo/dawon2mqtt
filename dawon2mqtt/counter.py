"""Check an explicit candidate unit against a separate cumulative reference offline."""

import json
from decimal import Decimal

from .meter import number
from .protocol import _unique_keys


def compare(lines):
    """One device, one candidate field, ordered pairs of readings. Never infer a unit."""
    rows = changes = mismatches = reversals = resets = skewed = 0
    high = previous = unit = None
    tolerance = Decimal("0.0001")  # kWh, same rounding allowance as the meter audit
    maximum = Decimal(0)
    for line in lines:
        if not 0 < len(line) <= 1024:
            raise ValueError("invalid sample length")
        row = json.loads(line, object_pairs_hook=_unique_keys, parse_float=Decimal)
        if not isinstance(row, dict) or set(row) != {
            "unit",
            "value",
            "at",
            "reference_kwh",
            "reference_at",
        }:
            raise ValueError("expected paired measurements")
        if row["unit"] not in ("Wh", "kWh") or (unit and row["unit"] != unit):
            raise ValueError("unit missing or changed")
        unit = row["unit"]
        at, ref_at = (number(row[k], 10**11) for k in ("at", "reference_at"))
        if previous and (at <= previous[0] or ref_at <= previous[1]):
            raise ValueError("expected distinct chronological samples")
        if abs(at - ref_at) > 3:
            skewed += 1
        candidate = number(row["value"], 10**15) / (1000 if unit == "Wh" else 1)
        reference = number(row["reference_kwh"], 10**12)
        difference = abs(candidate - reference)
        mismatches += difference > tolerance
        maximum = max(maximum, difference)
        if previous:
            changes += candidate > previous[2] and reference > previous[3]
            if candidate < previous[2] or reference < previous[3]:
                reversals += 1
            if high[0] - candidate > tolerance or high[1] - reference > tolerance:
                resets += 1
        high = (
            (max(candidate, high[0]), max(reference, high[1])) if high else (candidate, reference)
        )
        previous = (at, ref_at, candidate, reference)
        rows += 1
    if mismatches or resets or skewed:
        verdict = "hold"
    elif reversals or rows < 3 or changes < 2:
        verdict = "review"
    else:
        verdict = "consistent_sample"
    return {
        "verdict": verdict,
        "pairs": rows,
        "increases": changes,
        "mismatches": mismatches,
        "decreases": reversals,
        "below_previous_peak": resets,
        "skewed_pairs": skewed,
        "max_difference_wh": str(maximum * 1000) if rows else None,
        "publishes_energy": False,
    }
