"""Bounded, continuity-aware relative delay and opt-in recovery policies."""
from math import isfinite
from typing import Optional


def finite(value):
    try:
        return value is not None and isfinite(value)
    except (TypeError, ValueError, OverflowError):
        return False


class RelativeDelay:
    """Extra delay since the freshest offset in one continuous PTS segment.

    Not absolute latency. Never infer backlog from stalled or missing timestamps.
    """
    def __init__(self) -> None:
        self.generation = 0
        self.invalid_samples = 0
        self._clear()

    def _clear(self):
        self._best = self._last_pts = self._last_at = self._value = None

    def _break(self):
        if self._last_pts is not None:
            self.generation += 1
        self._clear()

    def observe(self, pts_seconds: Optional[float], now: float) -> Optional[float]:
        if not finite(pts_seconds) or not finite(now) or not finite(now - pts_seconds):
            self.invalid_samples += 1
            self._break()
            return None
        if self._last_pts is not None:
            if (now < self._last_at or now - self._last_at > 2.5
                    or pts_seconds < self._last_pts - 0.5 or pts_seconds > self._last_pts + 10):
                self._break()
            elif pts_seconds <= self._last_pts:
                self.invalid_samples += 1
                self._break()
                return None
        offset = now - pts_seconds
        if self._best is None or offset < self._best:
            self._best = offset
        value = (offset - self._best) * 1000.0
        if not finite(value):
            self.invalid_samples += 1
            self._break()
            return None
        self._last_pts, self._last_at, self._value = pts_seconds, now, max(0.0, value)
        return self._value

    def current(self, now):
        if self._last_at is None or not finite(now) or not 0 <= now - self._last_at <= 2.0:
            return None
        return self._value

    def snapshot(self, now):
        return {"generation": self.generation, "invalid_samples": self.invalid_samples,
                "fresh": self.current(now) is not None}


class LatencyRecovery:
    """Require three consecutive reliable windows; preserve cooldown and budget."""
    def __init__(self) -> None:
        self.count = 0
        self._last_recovery = None
        self.new_connection()

    def new_connection(self) -> None:
        self._slow_windows = 0
        self._valid = self._slow = self._total = 0
        self._last_window = self._generation = None

    def observe(self, delay_ms: Optional[float], generation=None) -> None:
        if generation != self._generation:
            self._generation = generation
            self._slow_windows = 0
            self._valid = self._slow = self._total = 0
        self._total += 1
        if not finite(delay_ms) or delay_ms < 0:
            return
        self._valid += 1
        if delay_ms >= 750.0:
            self._slow += 1

    def finish_window(self, now: float, elapsed=None, *, fresh=True) -> bool:
        continuous = fresh and finite(now) and (elapsed is None or finite(elapsed) and 0.5 <= elapsed <= 2.5)
        if continuous and self._last_window is not None:
            continuous = 0.5 <= now - self._last_window <= 2.5
        self._last_window = now if finite(now) else None
        slow = (continuous and self._valid >= 8 and self._valid * 5 >= self._total * 4
                and self._slow * 5 >= self._valid * 4)
        self._valid = self._slow = self._total = 0
        self._slow_windows = min(3, self._slow_windows + 1) if slow else 0
        if self._slow_windows < 3 or self.count >= 3:
            return False
        if self._last_recovery is not None and now - self._last_recovery < 30.0:
            return False
        self._last_recovery = now
        self.count += 1
        self._slow_windows = 0
        return True
