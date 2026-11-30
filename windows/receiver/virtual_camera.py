"""Optional Windows video output via an installed virtual camera driver."""
from __future__ import annotations

import time

from video_bridge import ObsVideoBridge
from virtual_policy import FramePacer
from virtual_canvas import pack_canvas
from messages_pl import camera_error


class VirtualCameraBridge(ObsVideoBridge):
    """Reuse the single newest-frame mailbox; never allocate the OBS I420 ring."""
    def __init__(self, backend, profile, camera_factory=None, clock=time.monotonic):
        super().__init__(enabled=False)
        self.backend = backend
        self.width, self.height, self.fps = profile
        self.enabled = True
        self._factory = camera_factory
        self._clock = clock
        self._camera = None
        self._device = ""
        self._canvas = None
        self._geometry = None
        self._pacer = FramePacer(self.fps)
        self._retry_at = 0.0

    @property
    def endpoint(self):
        return self._device or ("OBS Virtual Camera" if self.backend == "obs" else "Unity Video Capture")

    _thread_name = "nikio-virtual-camera"

    def _prepare_start(self):
        # The virtual backend never allocates the native shared-memory ring.
        pass

    def note_video_packet(self):
        with self._lifecycle_lock:
            if not self._closed and self.enabled:
                with self._lock:
                    self.stats.video_packets_seen += 1

    def _open(self):
        if self._factory is not None:
            self._camera = self._factory(self.width, self.height, self.fps, self.backend)
        else:
            import pyvirtualcam
            self._camera = pyvirtualcam.Camera(self.width, self.height, self.fps,
                                              fmt=pyvirtualcam.PixelFormat.I420, backend=self.backend)
        self._device = self._camera.device

    def _release_device(self):
        camera, self._camera = self._camera, None
        if camera is not None:
            try:
                camera.close()
            except Exception:
                pass
        self._canvas = None
        self._geometry = None
        self._pacer = FramePacer(self.fps)
        self._retry_at = 0.0

    def _pack(self, frame):
        self._canvas, self._geometry = pack_canvas(
            frame, self.width, self.height, self._canvas, self._geometry)
        return self._canvas

    def _publish_frame(self, frame):
        now = self._clock()
        if now < self._retry_at or not self._pacer.accept(now):
            with self._lock:
                self.stats.frames_dropped += 1
            return
        try:
            if self._camera is None:
                self._open()
            self._camera.send(self._pack(frame))
        except Exception as exc:
            self._release_device()
            self._retry_at = now + 5.0
            with self._lock:
                self.stats.last_error = camera_error(exc)
                self._last_publish_at = 0.0
                self._window_frames = 0
                self._window_started = time.monotonic()
                self.stats.frames_dropped += 1
                self.stats.publish_fps = 0.0
            return
        with self._lock:
            self._last_publish_at = time.monotonic()
            self.stats.frames_published += 1
            self.stats.last_width = self.width
            self.stats.last_height = self.height
            self.stats.last_error = ""
            self._window_frames += 1
            elapsed = self._last_publish_at - self._window_started
            if elapsed >= 1.0:
                self.stats.publish_fps = self._window_frames / elapsed
                self._window_frames = 0
                self._window_started = self._last_publish_at

    def _run(self):
        generation = self._generation
        try:
            while not self._stop.is_set() and self._mailbox.wait_ready():
                with self._publish_lock:
                    if self._stop.is_set():
                        break
                    if self._generation != generation:
                        self._release_device()
                        generation = self._generation
                    item = self._mailbox.take_ready()
                    try:
                        if item is not None and item[0] == generation and item[1] is not None:
                            self._publish_frame(item[1])
                    finally:
                        item = None
        finally:
            self._release_device()
