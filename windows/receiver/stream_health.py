"""Cheap video cadence watchdog, independent of audio activity."""
from __future__ import annotations


class VideoWatchdog:
    def __init__(self, now: float, startup_timeout: float = 8.0, frame_timeout: float = 5.0):
        self.started = now
        self.last_frame = None
        self.startup_timeout = startup_timeout
        self.frame_timeout = frame_timeout

    def frame(self, now: float) -> None:
        self.last_frame = now

    def stalled(self, now: float) -> bool:
        if self.last_frame is None:
            return now - self.started >= self.startup_timeout
        return now - self.last_frame >= self.frame_timeout


def frame_state(now: float, last_frame: float, connected: bool) -> str:
    if not connected:
        return "rozłączony"
    if last_frame <= 0:
        return "oczekiwanie"
    return "brak świeżych klatek" if now - last_frame >= 2.0 else "obraz aktywny"
