"""Small bounded session history; no sensor inference from missing data."""
import math
from collections import deque
from statistics import median


def finite(value):
    return type(value) in (int, float) and math.isfinite(value)


class SessionHealth:
    def __init__(self):
        self.samples = deque(maxlen=120)
        self.events = deque(maxlen=32)

    def clear(self):
        self.samples.clear()
        self.events.clear()

    def event(self, now, kind):
        self.events.append({"monotonic_s": round(now, 2), "kind": kind})

    def add(self, now, snapshot):
        d = snapshot.get("diagnostics", {})
        if not isinstance(d, dict) or d.get("streaming") is not True:
            return
        battery = d.get("battery", {})
        if not isinstance(battery, dict):
            battery = {}
        stamp = d.get("captured_at_ms")
        if not finite(stamp):
            return
        if self.samples:
            last = self.samples[-1]
            if stamp <= last["stamp"]:
                return
            if now - last["monotonic_s"] < 14:
                return
        current = battery.get("average_ma")
        if not finite(current):
            current = battery.get("current_ma")
        sample = {"monotonic_s": now, "stamp": stamp,
                  "percent": battery.get("percent"), "temp_c": battery.get("temp_c"),
                  "current_ma": current, "plugged": battery.get("plugged"),
                  "thermal": d.get("thermal_level")}
        self.samples.append({k: v if finite(v) else None for k,v in sample.items()})

    def summary(self, now):
        recent = [s for s in self.samples if 0 <= now-s["monotonic_s"] <= 300]
        if not recent or now-recent[-1]["monotonic_s"] > 35:
            return {"samples": 0}
        span = recent[-1]["monotonic_s"] - recent[0]["monotonic_s"]
        out = {"samples": len(recent), "span_s": round(span, 1)}
        powered = [s["current_ma"] for s in recent
                   if s["plugged"] in (1, 2, 4, 8) and finite(s["current_ma"])]
        if len(powered) >= 3 and span >= 28:
            out["median_powered_current_ma"] = round(median(powered), 1)
        for key in ("percent", "temp_c"):
            valid = [s for s in recent if finite(s[key])]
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
