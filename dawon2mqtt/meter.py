"""Independent diagnostics. Never create HA statistics from inferred counters."""

import math
from collections import Counter, deque
from decimal import Decimal, InvalidOperation


def number(raw, limit):
    if isinstance(raw, bool) or len(str(raw)) > 32:
        raise ValueError("invalid measurement")
    try:
        n = Decimal(str(raw))
        if not n.is_finite() or not 0 <= n <= limit or n.as_tuple().exponent < -12:
            raise ValueError("invalid measurement")
        return n
    except InvalidOperation as exc:
        raise ValueError("invalid measurement") from exc


class Meter:
    def __init__(self):
        self.previous = None
        self.gaps = deque(maxlen=256)
        self.integral = 0.0
        self.covered = self.skipped = 0
        self.high = None
        self.counts = Counter()
        self.last = {}
        self.arrival = {}

    def disconnect(self):
        self.previous = None

    def sample(self, k, value, at, seen, ttl):
        self.arrival[k] = seen
        if k == "power":
            if self.previous:
                start, w = self.previous
                gap = at - start
                if gap < 0:
                    return
                if gap > 0:
                    self.gaps.append(gap)
                    if gap <= min(120, ttl):
                        self.integral += gap * (w + value) / 7200000
                        self.covered += gap
                    else:
                        self.skipped += gap
            self.previous = at, value

    def summary(self):
        gaps = sorted(self.gaps)
        p95 = gaps[math.ceil(0.95 * len(gaps)) - 1] if gaps else None
        return {
            "samples": len(gaps),
            "p95_s": p95,
            "max_s": max(gaps, default=None),
            "suggested_ttl_s": min(3600, max(60, math.ceil(p95 * 1.5)))
            if len(gaps) >= 20
            else None,
            "estimated_kwh": round(self.integral, 8) if self.covered else None,
            "covered_s": self.covered,
            "skipped_s": self.skipped,
        }

    def audit(self, rows, mode, baseline=None):
        if mode not in ("unknown", "total", "delta"):
            raise ValueError("declare counter type")
        if baseline is not None:
            self.high = number(baseline, 10**12)
        start = self.high
        added = Decimal(0)
        timing = {}
        largest_drop = Decimal(0)
        drops = 0
        for row in rows:
            k = row["field"]
            if k not in ("power", "energy") or row["unit"] != {"power": "W", "energy": "kWh"}[k]:
                raise ValueError("unit mismatch")
            at, seen = float(row["at"]), float(row["seen"])
            if not (
                math.isfinite(at)
                and math.isfinite(seen)
                and 0 <= at <= seen + 20
                and 0 <= seen <= 1e11
            ):
                raise ValueError("invalid time")
            n = number(row["value"], 100000 if k == "power" else 10**12)
            # A repeated snapshot is a new observation, not a new measurement.
            stats = timing.setdefault(
                k,
                {
                    "observations": 0,
                    "measurements": 0,
                    "last_seen": None,
                    "last_at": None,
                    "max_observation_gap_s": None,
                    "max_measurement_gap_s": None,
                    "max_age_s": None,
                    "clock_leads": 0,
                },
            )
            stats["observations"] += 1
            if at > seen:
                stats["clock_leads"] += 1
            else:
                stats["max_age_s"] = max(stats["max_age_s"] or 0, seen - at)
            if stats["last_seen"] is not None:
                gap = seen - stats["last_seen"]
                if gap < 0:
                    self.counts["observation_reversal"] += 1
                else:
                    stats["max_observation_gap_s"] = max(stats["max_observation_gap_s"] or 0, gap)
            stats["last_seen"] = seen
            previous = self.last.get(k)
            if previous and at <= previous[0]:
                self.counts["duplicate" if (at, n) == previous else "order_conflict"] += 1
                continue
            if previous:
                stats["max_measurement_gap_s"] = max(
                    stats["max_measurement_gap_s"] or 0, at - previous[0]
                )
                if k == "energy" and mode == "total" and n < previous[1]:
                    drops += 1
                    largest_drop = max(largest_drop, previous[1] - n)
            stats["last_at"] = at
            stats["measurements"] += 1
            self.last[k] = (at, n)
            self.sample(k, float(n), at, seen, 120)
            if k == "power":
                continue
            if mode == "unknown":
                self.counts["unclassified"] += 1
            elif mode == "delta":
                added += n
            elif self.high is None:
                start = self.high = n
            elif n < self.high:
                self.counts[
                    "possible_rounding"
                    if self.high - n <= Decimal("0.0001")
                    else "reset_or_conflict"
                ] += 1
            else:
                self.high = n
        if mode == "total" and self.high is not None:
            added = self.high - start
        valid = (
            "energy" in self.last
            and mode != "unknown"
            and not any(self.counts[k] for k in ("reset_or_conflict", "order_conflict"))
        )
        span = self.covered + self.skipped
        return self.summary() | {
            "timing": timing,
            "power_coverage": round(self.covered / span, 6) if span else None,
            "counter_decreases": drops if mode == "total" and "energy" in timing else None,
            "max_decrease_kwh": str(largest_drop) if drops else None,
            "counts": dict(self.counts),
            "change_kwh": str(added) if valid else None,
            "last_raw_kwh": str(self.last["energy"][1]) if "energy" in self.last else None,
            "migration": "review"
            if valid
            and mode == "total"
            and baseline is not None
            and not self.counts["observation_reversal"]
            and not any(t["clock_leads"] for t in timing.values())
            else "hold",
        }


def bridge_values(values):
    result = {}
    if "relay" in values:
        result["switch"] = (values["relay"].lower(), None)
    if "power" in values:
        result["power"] = (values["power"], "W")
    return result
