from __future__ import annotations

import os
import queue
import struct
import threading
import time
from dataclasses import dataclass
from multiprocessing import shared_memory
from typing import Optional

SHM_NAME = "CamDroidVideoV1"
MAGIC = b"CDV1"
VERSION = 1
PIXEL_FORMAT_I420 = 1
SLOT_COUNT = 3
GLOBAL_HEADER_SIZE = 128
SLOT_HEADER_SIZE = 64
MAX_WIDTH = 3840
MAX_HEIGHT = 2160
MAX_PAYLOAD = MAX_WIDTH * MAX_HEIGHT * 3 // 2
TOTAL_SIZE = GLOBAL_HEADER_SIZE + SLOT_COUNT * (SLOT_HEADER_SIZE + MAX_PAYLOAD)

# Global header (first 64 bytes used, full block reserved to 128 bytes):
# magic, version, header_size, slot_count, slot_header_size, max_payload,
# latest_slot, reserved, latest_sequence, frames_published, frames_dropped,
# writer_pid, reserved
_GLOBAL = struct.Struct("<4sIIIIIIIQQQII")

# Slot header (exactly 64 bytes):
# token_begin, sequence, timestamp_ns, width, height, pixel_format,
# payload_bytes, stride_y, stride_u, stride_v, reserved, token_end
_SLOT = struct.Struct("<QQQIIIIIIIIQ")
assert _SLOT.size == SLOT_HEADER_SIZE


@dataclass
class VideoBridgeStats:
    video_packets_seen: int = 0
    frames_submitted: int = 0
    frames_published: int = 0
    frames_dropped: int = 0
    last_width: int = 0
    last_height: int = 0
    last_timestamp_ns: int = 0
    publish_fps: float = 0.0
    last_error: str = ""


class ObsVideoBridge:
    """Latest-frame shared-memory bridge for raw I420 video.

    Decoder delivery never blocks on the bridge: submit_frame keeps only one pending
    PyAV frame. A dedicated worker converts/copies that newest frame into a three-slot
    shared-memory ring. OBS reads the ring from its native plugin.

    The Android camera/rotation pipeline is not involved here. Width/height are taken
    from the already-decoded RTSP frame, so portrait/landscape changes propagate to OBS
    exactly as received.
    """

    def __init__(self, enabled: bool = True) -> None:
        self.enabled = bool(enabled)
        self.stats = VideoBridgeStats()
        self._queue: queue.Queue = queue.Queue(maxsize=1)
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._shm: Optional[shared_memory.SharedMemory] = None
        self._sequence = 0
        self._window_frames = 0
        self._window_started = time.monotonic()
        self._lock = threading.Lock()
        self._publish_lock = threading.Lock()
        self._generation = 0
        self._closed = False
        self._last_publish_at = 0.0

        # Visible-orientation state. Android can keep the encoded stream at 16:9
        # while placing a true 9:16 image in the center with black side bars.
        # The local preview already detects that case; the bridge mirrors the same
        # behavior so OBS receives a real portrait frame instead of a 16:9 frame
        # that contains pillarbox pixels.
        self._visible_mode = "landscape"
        self._aspect_candidate: Optional[str] = None
        self._aspect_candidate_hits = 0
        self._aspect_source_size = (0, 0)

        if self.enabled:
            self.start()

    @property
    def endpoint(self) -> str:
        return f"shm:{SHM_NAME}"

    def start(self) -> None:
        if self._closed or not self.enabled or (self._thread and self._thread.is_alive()):
            return
        self._stop.clear()
        self._ensure_shared_memory()
        self._thread = threading.Thread(target=self._run, name="camdroid-video-bridge", daemon=True)
        self._thread.start()

    def close(self, wait: float = 1.5) -> bool:
        self._closed = True
        self._stop.set()
        if self._thread and self._thread is not threading.current_thread():
            self._thread.join(timeout=wait)
        if self._thread and self._thread.is_alive():
            return False
        self._thread = None
        self._clear_queue()
        shm = self._shm
        self._invalidate_latest()
        self._shm = None
        if shm is not None:
            try:
                shm.close()
            except Exception:
                pass
            try:
                shm.unlink()
            except FileNotFoundError:
                pass
            except Exception:
                # Windows removes a named mapping when the final handle closes;
                # unlink can be a no-op depending on Python/runtime version.
                pass
        return True

    def _invalidate_latest(self) -> None:
        # ABI v1 uses sequence zero for no published frame. Keep the internal
        # counter monotonic so existing OBS readers recognize the next frame.
        if self._shm is not None:
            struct.pack_into("<Q", self._shm.buf, 32, 0)

    def reset(self) -> None:
        # Serialize with the writer; a dequeued old frame carries its old generation.
        with self._publish_lock:
            self._generation += 1
            self._clear_queue()
            self._invalidate_latest()
            self._visible_mode = "landscape"
            self._aspect_candidate = None
            self._aspect_candidate_hits = 0
            self._aspect_source_size = (0, 0)
            self._window_frames = 0
            self._window_started = time.monotonic()
            with self._lock:
                self._last_publish_at = 0.0
                self.stats.publish_fps = 0.0
                self.stats.last_error = ""

    def note_video_packet(self) -> None:
        """Record one demuxed video packet before decode.

        Stored in a reserved global-header field so the probe can distinguish
        RTSP/server stalls from decoder/bridge stalls without changing the OBS
        shared-memory ABI.
        """
        if self._closed or not self.enabled:
            return
        self.start()
        with self._lock:
            self.stats.video_packets_seen += 1
            value = self.stats.video_packets_seen & 0xFFFFFFFF
        if self._shm is not None:
            struct.pack_into("<I", self._shm.buf, 28, value)

    def submit_frame(self, frame) -> None:
        if self._closed or not self.enabled or frame is None:
            return
        self.start()
        with self._lock:
            self.stats.frames_submitted += 1
            submitted = self.stats.frames_submitted & 0xFFFFFFFF
        if self._shm is not None:
            struct.pack_into("<I", self._shm.buf, 60, submitted)
        try:
            self._queue.put_nowait((self._generation, frame))
        except queue.Full:
            try:
                self._queue.get_nowait()
            except queue.Empty:
                pass
            with self._lock:
                self.stats.frames_dropped += 1
            try:
                self._queue.put_nowait((self._generation, frame))
            except queue.Full:
                with self._lock:
                    self.stats.frames_dropped += 1

    def snapshot_stats(self) -> VideoBridgeStats:
        with self._lock:
            snapshot = VideoBridgeStats(**vars(self.stats))
            if self._last_publish_at <= 0 or time.monotonic() - self._last_publish_at >= 2.0:
                snapshot.publish_fps = 0.0
            return snapshot

    def _clear_queue(self) -> None:
        while True:
            try:
                self._queue.get_nowait()
            except queue.Empty:
                return

    def _ensure_shared_memory(self) -> None:
        if self._shm is not None:
            return
        # Recover a stale POSIX segment left by a hard crash. On Windows, an active
        # mapping cannot be unlinked this way, so we simply reuse it if necessary.
        try:
            self._shm = shared_memory.SharedMemory(name=SHM_NAME, create=True, size=TOTAL_SIZE)
        except FileExistsError:
            old = shared_memory.SharedMemory(name=SHM_NAME, create=False)
            try:
                old.close()
                try:
                    old.unlink()
                except Exception:
                    pass
            finally:
                pass
            try:
                self._shm = shared_memory.SharedMemory(name=SHM_NAME, create=True, size=TOTAL_SIZE)
            except FileExistsError:
                self._shm = shared_memory.SharedMemory(name=SHM_NAME, create=False)
                if self._shm.size < TOTAL_SIZE:
                    raise RuntimeError(
                        f"Pamięć współdzielona {SHM_NAME} jest za mała ({self._shm.size} < {TOTAL_SIZE})"
                    )

        buf = self._shm.buf
        buf[:GLOBAL_HEADER_SIZE] = b"\0" * GLOBAL_HEADER_SIZE
        _GLOBAL.pack_into(
            buf,
            0,
            MAGIC,
            VERSION,
            GLOBAL_HEADER_SIZE,
            SLOT_COUNT,
            SLOT_HEADER_SIZE,
            MAX_PAYLOAD,
            0,
            0,
            0,
            0,
            0,
            os.getpid(),
            0,
        )

    @staticmethod
    def _timestamp_ns(frame) -> int:
        try:
            if frame.pts is not None and frame.time_base is not None:
                return max(0, int(float(frame.pts * frame.time_base) * 1_000_000_000))
        except Exception:
            pass
        return time.monotonic_ns()

    @staticmethod
    def _plane_view(plane):
        """Return a zero-copy view when PyAV exposes the buffer protocol."""
        try:
            return memoryview(plane)
        except TypeError:
            # Compatibility fallback for test doubles / older PyAV builds.
            return memoryview(bytes(plane))

    @classmethod
    def _copy_plane_into(cls, dest, dest_offset: int, plane, width: int, height: int) -> int:
        """Copy one Y/U/V plane straight into shared memory.

        The V0.6.1 bridge first materialized Y, U and V as Python ``bytes`` and
        then concatenated them into a fourth large ``payload`` object before
        copying to shared memory. At 720p60/1080p60 that creates hundreds of MB/s
        of temporary allocations and can starve the RTSP/decode thread. This
        version performs one copy from each PyAV plane directly into the ring.
        """
        src = cls._plane_view(plane)
        line_size = int(getattr(plane, "line_size", width) or width)
        needed = width * height
        if line_size == width:
            dest[dest_offset : dest_offset + needed] = src[:needed]
            return needed
        for row in range(height):
            src_start = row * line_size
            dst_start = dest_offset + row * width
            dest[dst_start : dst_start + width] = src[src_start : src_start + width]
        return needed

    @classmethod
    def _copy_plane_region_into(
        cls,
        dest,
        dest_offset: int,
        plane,
        src_x: int,
        src_y: int,
        width: int,
        height: int,
    ) -> int:
        """Copy a rectangular plane region directly into shared memory."""
        src = cls._plane_view(plane)
        line_size = int(getattr(plane, "line_size", width) or width)
        src_x = max(0, int(src_x))
        src_y = max(0, int(src_y))
        width = max(1, int(width))
        height = max(1, int(height))
        needed = width * height
        # Full-width tight planes are contiguous, including a vertical crop.
        if src_x == 0 and line_size == width:
            start = src_y * line_size
            dest[dest_offset : dest_offset + needed] = src[start : start + needed]
            return needed
        for row in range(height):
            src_start = (src_y + row) * line_size + src_x
            dst_start = dest_offset + row * width
            dest[dst_start : dst_start + width] = src[src_start : src_start + width]
        return needed

    @classmethod
    def _y_column_is_black(cls, plane, width: int, height: int, x: int) -> bool:
        """Detect a true black pillarbox column from the I420 luma plane.

        Limited-range YUV encodes black around Y=16 (rather than RGB 0), so a
        threshold near 28 reliably catches encoder-created black bars while still
        rejecting most real image content. Only a handful of samples are read.
        """
        if width <= 0 or height <= 0:
            return False
        x = max(0, min(width - 1, int(x)))
        src = cls._plane_view(plane)
        line_size = int(getattr(plane, "line_size", width) or width)
        samples = (0.08, 0.18, 0.30, 0.42, 0.50, 0.58, 0.70, 0.82, 0.92)
        dark = 0
        valid = 0
        for fy in samples:
            y = min(height - 1, max(0, int(height * fy)))
            off = y * line_size + x
            if off >= len(src):
                continue
            valid += 1
            if int(src[off]) <= 28:
                dark += 1
        return valid >= 8 and dark >= 8

    @classmethod
    def _y_row_is_black(cls, plane, width: int, height: int, y: int) -> bool:
        """Detect a true black letterbox row from the I420 luma plane."""
        if width <= 0 or height <= 0:
            return False
        y = max(0, min(height - 1, int(y)))
        src = cls._plane_view(plane)
        line_size = int(getattr(plane, "line_size", width) or width)
        samples = (0.08, 0.18, 0.30, 0.42, 0.50, 0.58, 0.70, 0.82, 0.92)
        dark = 0
        valid = 0
        for fx in samples:
            x = min(width - 1, max(0, int(width * fx)))
            off = y * line_size + x
            if off >= len(src):
                continue
            valid += 1
            if int(src[off]) <= 28:
                dark += 1
        return valid >= 8 and dark >= 8

    @classmethod
    def _looks_like_letterboxed_landscape_yuv(cls, yuv, width: int, height: int) -> bool:
        """Return True for a centered 16:9 image inside a portrait encoded frame."""
        if height <= width or width <= 0:
            return False

        expected_content_h = int(round(width * 9.0 / 16.0))
        if expected_content_h <= 0 or expected_content_h >= height:
            return False

        expected_top = (height - expected_content_h) // 2
        expected_bottom = expected_top + expected_content_h - 1
        margin = max(8, height // 100)

        top_probes = (
            margin,
            max(margin, expected_top // 2),
            max(margin, expected_top - margin),
        )
        bottom_probes = (
            min(height - 1 - margin, expected_bottom + margin),
            min(height - 1 - margin, (expected_bottom + height) // 2),
            height - 1 - margin,
        )

        y_plane = yuv.planes[0]
        top_black = sum(
            cls._y_row_is_black(y_plane, width, height, y)
            for y in top_probes
        )
        bottom_black = sum(
            cls._y_row_is_black(y_plane, width, height, y)
            for y in bottom_probes
        )
        if top_black < 2 or bottom_black < 2:
            return False

        content_probes = (
            expected_top + max(2, margin),
            height // 2,
            expected_bottom - max(2, margin),
        )
        active = sum(
            not cls._y_row_is_black(y_plane, width, height, y)
            for y in content_probes
        )
        return active >= 1

    @classmethod
    def _looks_like_letterboxed_portrait_yuv(cls, yuv, width: int, height: int) -> bool:
        """Return True for a centered 9:16 image inside a landscape 16:9 frame."""
        if width <= height or height <= 0:
            return False
        expected_content_w = int(round(height * 9.0 / 16.0))
        if expected_content_w <= 0 or expected_content_w >= width:
            return False
        expected_left = (width - expected_content_w) // 2
        expected_right = expected_left + expected_content_w - 1
        margin = max(8, width // 100)

        left_probes = (
            margin,
            max(margin, expected_left // 2),
            max(margin, expected_left - margin),
        )
        right_probes = (
            min(width - 1 - margin, expected_right + margin),
            min(width - 1 - margin, (expected_right + width) // 2),
            width - 1 - margin,
        )
        y_plane = yuv.planes[0]
        left_black = sum(cls._y_column_is_black(y_plane, width, height, x) for x in left_probes)
        right_black = sum(cls._y_column_is_black(y_plane, width, height, x) for x in right_probes)
        if left_black < 2 or right_black < 2:
            return False

        content_probes = (
            expected_left + max(2, margin),
            width // 2,
            expected_right - max(2, margin),
        )
        active = sum(not cls._y_column_is_black(y_plane, width, height, x) for x in content_probes)
        return active >= 1

    def _visible_geometry(self, yuv, width: int, height: int) -> tuple[int, int, int, int]:
        """Return x, y, width, height to publish to OBS.

        The encoded H.264 dimensions can remain from the previous phone
        orientation. Crop either black side bars (portrait inside landscape) or
        black top/bottom bars (landscape inside portrait) before publication.
        Three consecutive detections are required so a transient black rotation
        frame cannot flip the OBS source.
        """
        size = (width, height)
        if size != self._aspect_source_size:
            self._aspect_source_size = size
            self._visible_mode = "portrait" if height > width else "landscape"
            self._aspect_candidate = None
            self._aspect_candidate_hits = 0

        if height > width:
            if self._looks_like_letterboxed_landscape_yuv(yuv, width, height):
                candidate = "landscape_letterbox"
            else:
                candidate = "portrait"
        elif self._looks_like_letterboxed_portrait_yuv(yuv, width, height):
            candidate = "portrait_letterbox"
        else:
            candidate = "landscape"

        if candidate == self._aspect_candidate:
            self._aspect_candidate_hits += 1
        else:
            self._aspect_candidate = candidate
            self._aspect_candidate_hits = 1

        if self._aspect_candidate_hits >= 3:
            self._visible_mode = candidate

        if self._visible_mode == "portrait_letterbox":
            # Keep I420 chroma alignment: x and width are even. For 1280x720
            # this publishes 404x720; for 1920x1080 it publishes 608x1080.
            crop_w = max(2, int(round(height * 9.0 / 16.0)))
            crop_w &= ~1
            crop_w = min(crop_w, width & ~1)
            crop_x = max(0, (width - crop_w) // 2)
            crop_x &= ~1
            if crop_x + crop_w > width:
                crop_x = max(0, width - crop_w) & ~1
            return crop_x, 0, crop_w, height

        if self._visible_mode == "landscape_letterbox":
            # Symmetric inverse: e.g. a 720x1280 encoded portrait frame can
            # contain a centered 720x405 landscape image. Crop top/bottom bars
            # and keep even y/height for I420 chroma alignment.
            crop_h = max(2, int(round(width * 9.0 / 16.0)))
            crop_h &= ~1
            crop_h = min(crop_h, height & ~1)
            crop_y = max(0, (height - crop_h) // 2)
            crop_y &= ~1
            if crop_y + crop_h > height:
                crop_y = max(0, height - crop_h) & ~1
            return 0, crop_y, width, crop_h

        return 0, 0, width, height

    def _prepare_i420(self, frame):
        yuv = frame
        fmt = getattr(getattr(frame, "format", None), "name", "")
        if fmt not in ("yuv420p", "yuvj420p"):
            yuv = frame.reformat(format="yuv420p")

        source_w = int(yuv.width)
        source_h = int(yuv.height)
        if source_w <= 0 or source_h <= 0 or source_w > MAX_WIDTH or source_h > MAX_HEIGHT:
            raise ValueError(f"Rozdzielczość poza zakresem mostka: {source_w}x{source_h}")

        crop_x, crop_y, width, height = self._visible_geometry(yuv, source_w, source_h)
        cw = (width + 1) // 2
        ch = (height + 1) // 2
        payload_bytes = width * height + 2 * cw * ch
        if payload_bytes > MAX_PAYLOAD:
            raise ValueError(f"Za duża klatka I420: {payload_bytes} bytes")
        return (
            yuv,
            crop_x,
            crop_y,
            width,
            height,
            cw,
            ch,
            payload_bytes,
            self._timestamp_ns(frame),
        )

    def _slot_offset(self, slot: int) -> int:
        return GLOBAL_HEADER_SIZE + slot * (SLOT_HEADER_SIZE + MAX_PAYLOAD)

    def _publish_i420(self, width: int, height: int, timestamp_ns: int, payload: bytes) -> None:
        """Compatibility helper used by the existing protocol unit test.

        Runtime publication uses :meth:`_publish_frame` to avoid this temporary
        combined payload allocation.
        """
        self._ensure_shared_memory()
        assert self._shm is not None
        cw = (width + 1) // 2
        ch = (height + 1) // 2
        expected = width * height + 2 * cw * ch
        if len(payload) != expected or len(payload) > MAX_PAYLOAD:
            raise ValueError("payload I420 inválido")
        self._sequence += 1
        seq = self._sequence
        slot = seq % SLOT_COUNT
        offset = self._slot_offset(slot)
        payload_offset = offset + SLOT_HEADER_SIZE
        token_writing = seq * 2 + 1
        token_ready = seq * 2
        buf = self._shm.buf
        struct.pack_into("<Q", buf, offset, token_writing)
        _SLOT.pack_into(buf, offset, token_writing, seq, int(timestamp_ns), width, height,
                        PIXEL_FORMAT_I420, len(payload), width, cw, cw, 0, 0)
        buf[payload_offset : payload_offset + len(payload)] = payload
        struct.pack_into("<Q", buf, offset + 56, token_ready)
        struct.pack_into("<Q", buf, offset, token_ready)
        with self._lock:
            self._last_publish_at = time.monotonic()
            self.stats.frames_published += 1
            self.stats.last_width = width
            self.stats.last_height = height
            self.stats.last_timestamp_ns = timestamp_ns
            published = self.stats.frames_published
            dropped = self.stats.frames_dropped
        struct.pack_into("<I", buf, 24, slot)
        struct.pack_into("<Q", buf, 32, seq)
        struct.pack_into("<Q", buf, 40, published)
        struct.pack_into("<Q", buf, 48, dropped)

    def _publish_frame(self, frame) -> None:
        self._ensure_shared_memory()
        assert self._shm is not None
        (
            yuv,
            crop_x,
            crop_y,
            width,
            height,
            cw,
            ch,
            payload_bytes,
            timestamp_ns,
        ) = self._prepare_i420(frame)

        self._sequence += 1
        seq = self._sequence
        slot = seq % SLOT_COUNT
        offset = self._slot_offset(slot)
        payload_offset = offset + SLOT_HEADER_SIZE
        token_writing = seq * 2 + 1
        token_ready = seq * 2

        buf = self._shm.buf
        struct.pack_into("<Q", buf, offset, token_writing)
        _SLOT.pack_into(
            buf,
            offset,
            token_writing,
            seq,
            int(timestamp_ns),
            width,
            height,
            PIXEL_FORMAT_I420,
            payload_bytes,
            width,
            cw,
            cw,
            0,
            0,
        )

        # Y, U and V go straight from PyAV planes to the SHM slot. When the
        # visible image is portrait inside a landscape encoded frame, copy only
        # the centered crop so the OBS source itself becomes 9:16.
        pos = payload_offset
        pos += self._copy_plane_region_into(
            buf, pos, yuv.planes[0], crop_x, crop_y, width, height
        )
        chroma_x = crop_x // 2
        chroma_y = crop_y // 2
        pos += self._copy_plane_region_into(
            buf, pos, yuv.planes[1], chroma_x, chroma_y, cw, ch
        )
        pos += self._copy_plane_region_into(
            buf, pos, yuv.planes[2], chroma_x, chroma_y, cw, ch
        )
        if pos - payload_offset != payload_bytes:
            raise RuntimeError("tamanho I420 inconsistente durante publicação")

        struct.pack_into("<Q", buf, offset + 56, token_ready)
        struct.pack_into("<Q", buf, offset, token_ready)

        with self._lock:
            self._last_publish_at = time.monotonic()
            self.stats.frames_published += 1
            self.stats.last_width = width
            self.stats.last_height = height
            self.stats.last_timestamp_ns = timestamp_ns
            published = self.stats.frames_published
            dropped = self.stats.frames_dropped

        # Publish latest slot/sequence only after the slot seqlock is committed.
        struct.pack_into("<I", buf, 24, slot)
        struct.pack_into("<Q", buf, 32, seq)
        struct.pack_into("<Q", buf, 40, published)
        struct.pack_into("<Q", buf, 48, dropped)

        self._window_frames += 1
        now = time.monotonic()
        elapsed = now - self._window_started
        if elapsed >= 1.0:
            with self._lock:
                self.stats.publish_fps = self._window_frames / elapsed
            self._window_frames = 0
            self._window_started = now

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                generation, frame = self._queue.get(timeout=0.2)
            except queue.Empty:
                continue
            try:
                with self._publish_lock:
                    if generation != self._generation or self._stop.is_set():
                        continue
                    self._publish_frame(frame)
                    with self._lock:
                        self.stats.last_error = ""
            except Exception as exc:
                with self._lock:
                    self.stats.last_error = str(exc)
            finally:
                # Do not retain the last decoder surface while waiting for another frame.
                frame = None
