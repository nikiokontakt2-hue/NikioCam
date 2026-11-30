from __future__ import annotations

from dataclasses import dataclass
from preview_slot import LatestFrameSlot
from urllib.parse import urlparse
from latency_policy import RelativeDelay, LatencyRecovery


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

