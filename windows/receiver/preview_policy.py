"""Preview scaling and inexpensive packet/window statistics."""
from __future__ import annotations


def preview_size(width: int, height: int, eco: bool) -> tuple[int, int]:
    if not eco or max(width, height) <= 960:
        return width, height
    scale = 960 / max(width, height)
    return max(2, round(width * scale)), max(2, round(height * scale))


class DecodeWindow:
    def __init__(self):
        self.reset()

    def reset(self):
        self.bytes = self.packets = self.frames = 0
        self.decode_seconds = 0.0

    def packet(self, size: int, seconds: float, frames: int):
        self.bytes += max(0, size)
        self.packets += 1
        self.frames += max(0, frames)
        self.decode_seconds += max(0.0, seconds)

    def metrics(self, elapsed: float) -> tuple[float, float, float]:
        if elapsed <= 0:
            return 0.0, 0.0, 0.0
        return (self.bytes * 8 / elapsed / 1_000_000,
                self.decode_seconds * 1000 / max(1, self.frames),
                min(100.0, self.decode_seconds / elapsed * 100))
