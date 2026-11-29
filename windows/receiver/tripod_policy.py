"""Bounded screen setup; never restart or unlock a camera."""
from camera_controls import tripod_black_ready


class TripodSetup:
    def __init__(self):
        self.cancel()

    def begin(self, now, enabled):
        self.pending = bool(enabled)
        self.attempts = 0
        self.deadline = now + 120
        self.next_at = now

    def cancel(self):
        self.pending = False
        self.attempts = 0
        self.deadline = 0
        self.next_at = 0

    def observe(self, now, snapshot):
        if not self.pending:
            return False
        if now >= self.deadline:
            self.cancel()
            return False
        d = (snapshot or {}).get("diagnostics", {})
        if not isinstance(d, dict):
            return False
        if d.get("black_screen") is True or d.get("thermal_stopped") is True:
            self.cancel()
            return False
        if now < self.next_at or not tripod_black_ready(snapshot):
            return False
        self.attempts += 1
        self.pending = False
        return True

    def result(self, now, retryable):
        # Only a definite not-ready reply permits retry; ambiguous replies
        # might mean the user has already manually restored the display.
        self.pending = bool(retryable and 0 < self.attempts < 3 and now+8 < self.deadline)
        if self.pending:
            self.next_at = now+8
