"""Cheap video cadence watchdog, independent of audio activity."""
from __future__ import annotations


class VideoWatchdog:
    def __init__(self, now: float, startup_timeout: float = 8.0, frame_timeout: float = 5.0):
        self.started = now
        self.last_frame = None
        self.startup_timeout = startup_timeout
        self.frame_timeout = frame_timeout
        self.first_packet = self.last_packet = None
        self.packets_without_frame = 0

    def packet(self, now: float, size: int) -> None:
        # FFmpeg can emit empty flush packets. They are not transport evidence.
        if size <= 0:
            return
        if self.last_packet is None or now < self.last_packet or now - self.last_packet > 1.0:
            self.first_packet = now
            self.packets_without_frame = 0
        self.last_packet = now
        self.packets_without_frame = min(8, self.packets_without_frame + 1)

    def frame(self, now: float) -> None:
        self.last_frame = now
        self.first_packet = self.last_packet = None
        self.packets_without_frame = 0

    def stalled(self, now: float) -> bool:
        if self.last_frame is None:
            return now - self.started >= self.startup_timeout
        return now - self.last_frame >= self.frame_timeout

    def reason(self, now: float) -> str | None:
        if not self.stalled(now):
            return None
        if self.last_packet is None or not 0 <= now - self.last_packet <= 1.0:
            return "video_no_recent_packets"
        if self.packets_without_frame >= 8 and self.last_packet - self.first_packet >= 1.0:
            return "video_packets_no_frames"
        return "video_insufficient_evidence"

    def snapshot(self, now: float) -> dict:
        return {"reason": self.reason(now),
                "recent_packets_without_frame": self.packets_without_frame if self.last_packet is not None and 0 <= now - self.last_packet <= 1.0 else 0}


def frame_state(now: float, last_frame: float, connected: bool) -> str:
    if not connected:
        return "rozłączony"
    if last_frame <= 0:
        return "oczekiwanie"
    return "brak świeżych klatek" if now - last_frame >= 2.0 else "obraz aktywny"
