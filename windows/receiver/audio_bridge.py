from __future__ import annotations

import socket
import struct
import threading
from dataclasses import dataclass
from typing import Optional, Tuple
from audio_epoch import AudioEpoch, FLAG_AUDIO_EPOCH

MAGIC = b"WCA1"
VERSION = 1
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 44560
FLAG_MEDIA_TIMESTAMP = 0x01
PCM_SAMPLE_RATE = 48_000
PCM_CHANNELS = 2
PCM_SAMPLE_BYTES = 2
PCM_FORMAT = "s16le"

# 32-byte fixed header, little-endian:
# magic[4], version[u8], flags[u8], channels[u16], sample_rate[u32],
# frame_count[u32], sequence[u32], timestamp_ns[u64], payload_bytes[u32]
HEADER = struct.Struct("<4sBBHIIIQI")


@dataclass(frozen=True)
class AudioBridgePacket:
    sequence: int
    timestamp_ns: int
    sample_rate: int
    channels: int
    frame_count: int
    payload: bytes
    media_timestamp: bool = False
    epoch: bool = False

    @property
    def payload_bytes(self) -> int:
        return len(self.payload)


@dataclass
class AudioBridgeStats:
    packets_sent: int = 0
    bytes_sent: int = 0
    frames_sent: int = 0
    drops: int = 0
    last_error: str = ""


def encode_packet(packet: AudioBridgePacket) -> bytes:
    if packet.sample_rate <= 0:
        raise ValueError("sample_rate must be positive")
    if packet.channels <= 0:
        raise ValueError("channels must be positive")
    if packet.frame_count < 0:
        raise ValueError("frame_count cannot be negative")
    expected = packet.frame_count * packet.channels * PCM_SAMPLE_BYTES
    if expected != len(packet.payload):
        raise ValueError(
            f"PCM payload size mismatch: expected {expected}, got {len(packet.payload)}"
        )
    flags = FLAG_MEDIA_TIMESTAMP if packet.media_timestamp else 0
    if packet.epoch:
        flags |= FLAG_AUDIO_EPOCH
    header = HEADER.pack(
        MAGIC,
        VERSION,
        flags,
        packet.channels,
        packet.sample_rate,
        packet.frame_count,
        packet.sequence & 0xFFFFFFFF,
        packet.timestamp_ns & 0xFFFFFFFFFFFFFFFF,
        len(packet.payload),
    )
    return header + packet.payload


def decode_packet(datagram: bytes) -> AudioBridgePacket:
    if len(datagram) < HEADER.size:
        raise ValueError("datagram shorter than audio bridge header")
    magic, version, flags, channels, sample_rate, frame_count, sequence, timestamp_ns, payload_bytes = HEADER.unpack_from(datagram)
    if magic != MAGIC:
        raise ValueError("invalid audio bridge magic")
    if version != VERSION:
        raise ValueError(f"unsupported audio bridge version {version}")
    payload = datagram[HEADER.size:]
    if len(payload) != payload_bytes:
        raise ValueError("audio bridge payload length mismatch")
    expected = frame_count * channels * PCM_SAMPLE_BYTES
    if expected != payload_bytes:
        raise ValueError("audio bridge frame count does not match PCM payload")
    return AudioBridgePacket(
        sequence=sequence,
        timestamp_ns=timestamp_ns,
        sample_rate=sample_rate,
        channels=channels,
        frame_count=frame_count,
        payload=payload,
        media_timestamp=bool(flags & FLAG_MEDIA_TIMESTAMP),
        epoch=bool(flags & FLAG_AUDIO_EPOCH),
    )


class ObsAudioBridge:
    """Best-effort localhost UDP transport for PCM destined to the OBS plugin.

    Sending never blocks the RTSP decode thread. If the OBS plugin/probe is not
    listening, UDP packets are simply discarded by the OS. This keeps the video
    path independent from OBS availability.
    """

    def __init__(self, host: str = DEFAULT_HOST, port: int = DEFAULT_PORT) -> None:
        self.host = host
        self.port = int(port)
        self.enabled = False
        self.stats = AudioBridgeStats()
        self._socket: Optional[socket.socket] = None
        self._epoch = AudioEpoch()
        self._lock = threading.Lock()

    @property
    def endpoint(self) -> str:
        return f"{self.host}:{self.port}"

    def set_enabled(self, enabled: bool) -> None:
        with self._lock:
            if enabled and not self.enabled:
                self._epoch.reset()
            self.enabled = bool(enabled)
            if self.enabled:
                self._ensure_socket_locked()
            else:
                self._close_socket_locked()

    def reset_epoch(self) -> None:
        with self._lock:
            self._epoch.reset()

    def close(self) -> None:
        with self._lock:
            self.enabled = False
            self._close_socket_locked()

    def submit_pcm(
        self,
        pcm: bytes,
        *,
        frame_count: int,
        timestamp_ns: int,
        media_timestamp: bool,
        sample_rate: int = PCM_SAMPLE_RATE,
        channels: int = PCM_CHANNELS,
    ) -> bool:
        if not self.enabled or not pcm:
            return False
        with self._lock:
            if not self.enabled:
                return False
            try:
                packet = AudioBridgePacket(
                    sequence=self._epoch.sequence,
                    timestamp_ns=int(timestamp_ns),
                    sample_rate=int(sample_rate),
                    channels=int(channels),
                    frame_count=int(frame_count),
                    payload=pcm,
                    media_timestamp=bool(media_timestamp),
                    epoch=self._epoch.pending,
                )
                datagram = encode_packet(packet)
                self._epoch.reserve()
                sock = self._ensure_socket_locked()
                sent = sock.sendto(datagram, (self.host, self.port))
                if sent != len(datagram):
                    raise OSError(f"partial UDP send {sent}/{len(datagram)}")
                self._epoch.sent()
                self.stats.packets_sent += 1
                self.stats.bytes_sent += len(pcm)
                self.stats.frames_sent += frame_count
                self.stats.last_error = ""
                return True
            except (BlockingIOError, InterruptedError) as exc:
                self.stats.drops += 1
                self.stats.last_error = str(exc)
                return False
            except Exception as exc:
                self.stats.drops += 1
                self.stats.last_error = str(exc)
                return False

    def _ensure_socket_locked(self) -> socket.socket:
        if self._socket is None:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.setblocking(False)
            # A larger send buffer makes short scheduling hiccups harmless while
            # remaining bounded and local-only.
            try:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 256 * 1024)
            except OSError:
                pass
            self._socket = sock
        return self._socket

    def _close_socket_locked(self) -> None:
        sock = self._socket
        self._socket = None
        if sock is not None:
            try:
                sock.close()
            except OSError:
                pass


def bind_probe_socket(host: str = DEFAULT_HOST, port: int = DEFAULT_PORT) -> socket.socket:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind((host, int(port)))
    return sock
