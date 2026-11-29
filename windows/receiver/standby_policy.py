"""Receiver-only standby and evidence-based power advice. No camera start."""
import math


class StandbyPolicy:
    def __init__(self):
        self.reset()

    def reset(self):
        self.state = None
        self.last_stamp = None
        self.stopped_count = 0

    def missing(self):
        self.stopped_count = 0

    def observe(self, snapshot, fresh_frame):
        d = snapshot.get("diagnostics", {}) if isinstance(snapshot, dict) else {}
        if not isinstance(d, dict):
            self.missing()
            return self.state
        stamp = d.get("captured_at_ms")
        if type(stamp) not in (int, float) or not math.isfinite(stamp):
            self.missing()
            return self.state
        if self.last_stamp is not None and stamp <= self.last_stamp:
            return self.state
        self.last_stamp = stamp
        if d.get("streaming") is True and d.get("thermal_stopped") is not True:
            self.state = None
            self.stopped_count = 0
        elif d.get("streaming") is False and not fresh_frame:
            self.stopped_count += 1
            if d.get("thermal_stopped") is True:
                self.state = "THERMAL_STOP"
            elif self.stopped_count >= 2 and self.state is None:
                self.state = "STOPPED"
        else:
            self.stopped_count = 0
        return self.state


def power_advice(summary):
    """Recent net battery current, not USB input watts or charger rating."""
    if summary.get("powered_samples", 0) < 3 or summary.get("powered_span_s", 0) < 60:
        return None
    current = summary.get("median_powered_current_ma")
    delta = summary.get("powered_percent_delta")
    if type(current) in (int, float) and math.isfinite(current):
        if current <= -300:
            return "POWER_DEFICIT"
        if current >= 100 and type(delta) in (int, float) and 0 <= delta <= 100:
            return "POWER_POSITIVE"
    return None
