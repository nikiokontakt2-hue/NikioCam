from __future__ import annotations

from dataclasses import dataclass
from threading import Lock
from time import monotonic
from typing import Any, Optional, Tuple
from urllib.parse import urlparse


@dataclass(frozen=True)
class ReceiverConfig:
    rtsp_url: str
    decoder_threads: int = 2
    auto_usb: bool = False
    hardware_decode: bool = False
    latency_recovery: bool = False
    auto_decoder: bool = False

    @property
    def normalized_url(self) -> str:
        value = self.rtsp_url.strip()
        if value and not value.lower().startswith("rtsp://"):
            value = "rtsp://" + value
        return value

    def validate(self) -> None:
        url = self.normalized_url
        if len(url) > 2048 or any(c.isspace() or ord(c) < 32 for c in url) or "://" in url[7:]:
            raise ValueError("Nieprawidłowy adres RTSP.")
        try:
            parsed = urlparse(url)
            hostname = parsed.hostname
        except ValueError:
            raise ValueError("Nieprawidłowy adres RTSP.") from None
        if parsed.scheme.lower() != "rtsp" or not hostname:
            raise ValueError("Nieprawidłowy adres RTSP. Przykład: rtsp://192.168.0.5:8554/")
        try:
            port = parsed.port
        except ValueError:
            raise ValueError("Nieprawidłowy port RTSP.") from None
        if port is not None and not 1 <= port <= 65535:
            raise ValueError("Nieprawidłowy port RTSP.")

    @property
    def ffmpeg_options(self) -> dict[str, str]:
        return {
            "rtsp_transport": "tcp",
            "fflags": "nobuffer",
            "flags": "low_delay",
            "max_delay": "0",
            "reorder_queue_size": "0",
            "probesize": "32768",
            "analyzeduration": "100000",
            "buffer_size": "262144",
        }


class RelativeDelay:
    """Estimate extra delay since the freshest observed PTS/monotonic offset.
    This is not camera-to-screen latency. Reset per RTSP connection.
    """
    def __init__(self) -> None:
        self._best = None
        self._last_pts = None

    def observe(self, pts_seconds: Optional[float], now: float) -> Optional[float]:
        if pts_seconds is None:
            return None
        from math import isfinite
        if not isfinite(pts_seconds) or not isfinite(now):
            return None
        if self._last_pts is not None and (pts_seconds < self._last_pts - 0.5 or pts_seconds > self._last_pts + 10.0):
            self._best = None
        self._last_pts = pts_seconds
        offset = now - pts_seconds
        if self._best is None or offset < self._best:
            self._best = offset
        return max(0.0, (offset - self._best) * 1000.0)


class LatencyRecovery:
    """Bounded policy for persistent *relative* backlog, not absolute latency."""
    def __init__(self) -> None:
        self.count = 0
        self._last_recovery = None
        self.new_connection()

    def new_connection(self) -> None:
        self._slow_windows = 0
        self._valid = 0
        self._slow = 0

    def observe(self, delay_ms: Optional[float]) -> None:
        if delay_ms is None:
            return
        from math import isfinite
        if not isfinite(delay_ms) or delay_ms < 0:
            return
        self._valid += 1
        if delay_ms >= 750.0:
            self._slow += 1

    def finish_window(self, now: float) -> bool:
        slow = self._valid >= 8 and self._slow * 5 >= self._valid * 4
        self._valid = self._slow = 0
        self._slow_windows = self._slow_windows + 1 if slow else 0
        if self._slow_windows < 3 or self.count >= 3:
            return False
        if self._last_recovery is not None and now - self._last_recovery < 30.0:
            return False
        self._last_recovery = now
        self.count += 1
        self._slow_windows = 0
        return True


class LatestFrameSlot:
    """Single-frame handoff: freshness wins over completeness."""

    def __init__(self, enabled: bool = True) -> None:
        self._lock = Lock()
        self._enabled = bool(enabled)
        self._frame: Optional[Any] = None
        self._seq = 0
        self._decoded_at = 0.0
        self._last_taken_seq = 0
        self._overwritten_total = 0

    def publish(self, frame: Any) -> int:
        now = monotonic()
        with self._lock:
            if not self._enabled:
                return self._seq
            if self._seq > self._last_taken_seq:
                self._overwritten_total += 1
            self._seq += 1
            self._frame = frame
            self._decoded_at = now
            return self._seq

    def clear(self) -> None:
        with self._lock:
            self._frame = None
            self._decoded_at = 0.0
            self._last_taken_seq = self._seq

    def set_enabled(self, enabled: bool) -> None:
        with self._lock:
            self._enabled = bool(enabled)
            if not self._enabled:
                self._frame = None
                self._decoded_at = 0.0
                self._last_taken_seq = self._seq

    def take_if_new(self, after_seq: int) -> Optional[Tuple[int, Any, float, int]]:
        with self._lock:
            if self._frame is None or self._seq <= after_seq:
                return None
            self._last_taken_seq = self._seq
            item = self._seq, self._frame, self._decoded_at, self._overwritten_total
            # The preview owns the returned surface; the slot must not retain it.
            self._frame = None
            return item

    @property
    def overwritten_total(self) -> int:
        with self._lock:
            return self._overwritten_total
