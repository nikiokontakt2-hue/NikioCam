"""Small bounded session history; no sensor inference from missing data."""
import math
from collections import deque
from statistics import median


def finite(value, low=-1e16, high=1e16):
    return type(value) in (int, float) and low <= value <= high and math.isfinite(value)


def bounded(value, low, high):
    return value if finite(value, low, high) else None


class SessionHealth:
    def __init__(self):
        self.samples = deque(maxlen=120)
        self.events = deque(maxlen=32)
        self.active = False

    def clear(self):
        self.samples.clear()
        self.events.clear()
        self.active = False

    def missing(self):
        # Preserve the history for F8, but never bridge an unknown interval.
        self.active = False

    def event(self, now, kind):
        self.events.append({"monotonic_s": round(now, 2), "kind": kind})

    def add(self, now, snapshot):
        d = snapshot.get("diagnostics", {}) if isinstance(snapshot, dict) else {}
        if not isinstance(d, dict) or d.get("streaming") is not True or d.get("thermal_stopped") is True:
            self.missing()
            return
        battery = d.get("battery", {})
        if not isinstance(battery, dict):
            battery = {}
        stamp = d.get("captured_at_ms")
        if not finite(stamp, 0, 1e16) or not finite(now, 0, 1e16):
            self.missing()
            return
        if self.samples:
            last = self.samples[-1]
            if stamp <= last["stamp"] or now < last["monotonic_s"]:
                return
            if self.active and now - last["monotonic_s"] < 14:
                return
        current = bounded(battery.get("average_ma"), -20000, 20000)
        if current is None:
            current = bounded(battery.get("current_ma"), -20000, 20000)
        plugged = battery.get("plugged")
        sample = {"monotonic_s": now, "stamp": stamp,
                  "percent": bounded(battery.get("percent"), 0, 100),
                  "temp_c": bounded(battery.get("temp_c"), -40, 100),
                  "current_ma": current,
                  "plugged": plugged if type(plugged) is int and plugged in (0, 1, 2, 4, 8) else None,
                  "thermal": bounded(d.get("thermal_level"), 0, 6),
                  "segment_start": not self.active}
        self.samples.append(sample)
        self.active = True

    def summary(self, now):
        if not self.active or not finite(now, 0, 1e16):
            return {"samples": 0}
        recent = []
        for s in reversed(self.samples):
            age = now - s["monotonic_s"]
            if not 0 <= age <= 300 or (recent and recent[-1]["monotonic_s"]-s["monotonic_s"] > 35):
                break
            recent.append(s)
            if s["segment_start"]:
                break
        recent.reverse()
        if not recent or now-recent[-1]["monotonic_s"] > 35:
            return {"samples": 0}
        span = recent[-1]["monotonic_s"] - recent[0]["monotonic_s"]
        out = {"samples": len(recent), "span_s": round(span, 1)}
        powered = []
        for s in reversed(recent):
            if (s["plugged"] not in (1, 2, 4, 8)
                    or s["plugged"] != recent[-1]["plugged"]
                    or s["current_ma"] is None):
                break
            powered.append(s)
        if len(powered) >= 3:
            power_span = powered[0]["monotonic_s"]-powered[-1]["monotonic_s"]
            if power_span >= 28:
                out["median_powered_current_ma"] = round(median(s["current_ma"] for s in powered), 1)
                out["powered_span_s"] = round(power_span, 1)
                out["powered_samples"] = len(powered)
                valid = [s["percent"] for s in reversed(powered) if s["percent"] is not None]
                if len(valid) >= 2:
                    out["powered_percent_delta"] = round(valid[-1]-valid[0], 1)
        for key in ("percent", "temp_c"):
            valid = [s for s in recent if s[key] is not None]
            if len(valid) >= 3 and valid[-1]["monotonic_s"]-valid[0]["monotonic_s"] >= 60:
                out[key+"_delta"] = round(valid[-1][key]-valid[0][key], 1)
                out[key+"_span_s"] = round(valid[-1]["monotonic_s"]-valid[0]["monotonic_s"], 1)
        return out


def trend_text(summary):
    # Compact, language-neutral telemetry notation (not predicted runtime).
    parts = []
    if "temp_c_delta" in summary:
        parts.append(f"Δ °C {summary['temp_c_delta']:+.1f}")
    if "percent_delta" in summary:
        parts.append(f"Δ % {summary['percent_delta']:+.1f}")
    if "median_powered_current_ma" in summary:
        parts.append(f"~ {summary['median_powered_current_ma']:+.0f} mA")
    return " • ".join(parts)
