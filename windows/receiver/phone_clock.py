"""Recognize a clock rollback only after two independently received readings."""
import math


class PhoneClock:
    def __init__(self):
        self.reset()

    def reset(self):
        self.serial = self.last = self.candidate = None

    def observe(self, serial, snapshot):
        d = snapshot.get("diagnostics") if isinstance(snapshot,dict) else None
        stamp = d.get("captured_at_ms") if isinstance(d,dict) else None
        if not serial or type(stamp) not in (int,float) or not math.isfinite(stamp) or stamp < 0:
            self.candidate = None
            return "unknown"
        if serial != self.serial:
            self.reset()
            self.serial = serial
        if self.last is None or stamp >= self.last:
            self.last = stamp
            self.candidate = None
            return "normal"
        if self.candidate is not None and self.candidate < stamp:
            self.last = stamp
            self.candidate = None
            return "epoch"
        self.candidate = stamp
        return "reject"

    def missing(self):
        self.candidate = None
