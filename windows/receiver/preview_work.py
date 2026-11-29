"""Bounded preview conversion cache and recovery; independent of GUI/OBS."""
from preview_policy import preview_size


class PreviewWork:
    def __init__(self, factory):
        self.factory = factory
        self.clear_converter()
        self.reset()

    def clear_converter(self):
        self.converter = None
        self.signature = None

    def reset(self):
        self.clear_converter()
        self.failures = 0
        self.consecutive = 0
        self.retry_at = 0.0
        self.queue_wait_ms = None
        self.rgb_prepare_ms = None
        self.texture_upload_ms = None

    def ready(self, now):
        return now >= self.retry_at

    def convert(self, frame, eco):
        width, height = preview_size(frame.width, frame.height, eco)
        # Reuse a single context for the current source and target geometry.
        signature = (frame.width, frame.height, frame.format.name, width, height)
        if self.converter is None or signature != self.signature:
            self.clear_converter()
            self.converter = self.factory()
            self.signature = signature
        return self.converter.reformat(frame, width=width, height=height, format="rgb24")

    def failure(self, now):
        self.failures += 1
        self.consecutive = min(4, self.consecutive + 1)
        self.retry_at = now + min(2.0, 0.25 * (2 ** (self.consecutive - 1)))
        self.clear_converter()
        self.clear_metrics()

    def clear_metrics(self):
        self.queue_wait_ms = self.rgb_prepare_ms = self.texture_upload_ms = None

    def success(self, queue_wait_ms, rgb_prepare_ms, texture_upload_ms):
        self.consecutive = 0
        self.retry_at = 0.0
        self.queue_wait_ms = queue_wait_ms
        self.rgb_prepare_ms = rgb_prepare_ms
        self.texture_upload_ms = texture_upload_ms

    def snapshot(self):
        return {"queue_wait_ms": self.queue_wait_ms,
                "rgb_prepare_ms": self.rgb_prepare_ms,
                "texture_upload_ms": self.texture_upload_ms,
                "failures": self.failures}
