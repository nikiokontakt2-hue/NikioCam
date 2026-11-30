"""Serialize bridge ownership without holding the lifecycle lock during publication/join."""
import struct
import threading
import time


class BridgeLifecycle:
    _thread_name = "camdroid-video-bridge"

    def _prepare_start(self):
        self._ensure_shared_memory()

    def _start_locked(self):
        if self._closed or not self.enabled:
            return False
        if self._thread is not None and self._thread.is_alive():
            return True
        self._prepare_start()
        self._stop.clear()
        worker = threading.Thread(target=self._run_owned, name=self._thread_name, daemon=True)
        worker.start()
        self._thread = worker
        return True

    def _run_owned(self):
        try:
            self._run()
        finally:
            # A timed-out reset can leave an in-flight publication alive. Once
            # it finishes, invalidate the last slot even before the next close.
            with self._lifecycle_lock:
                if self._closed and self._shm is not None:
                    self._invalidate_latest()

    def start(self):
        with self._lifecycle_lock:
            self._start_locked()

    def close(self, wait=1.5):
        with self._lifecycle_lock:
            self._closed = True
            self._stop.set()
            self._mailbox.close()
            worker = self._thread
        # Never join under either lock; a slow native send cannot block producers.
        if worker is threading.current_thread():
            return False
        if worker is not None:
            worker.join(timeout=wait)
        with self._lifecycle_lock:
            if self._thread is not None and self._thread.is_alive():
                return False
            self._thread = None
            shm = self._shm
            if shm is not None:
                try:
                    self._invalidate_latest()
                finally:
                    self._shm = None
                    try:
                        shm.close()
                    except Exception:
                        pass
                    try:
                        shm.unlink()
                    except Exception:
                        pass
            return True

    def wait_for_terminal_owner(self):
        """Receiver owner only: keep decoder resources until terminal output exits."""
        with self._lifecycle_lock:
            if not self._closed:
                return
            worker = self._thread
        if worker is not None:
            worker.join()

    def lifecycle_snapshot(self):
        with self._lifecycle_lock:
            return {"closed": self._closed,
                    "worker_alive": bool(self._thread and self._thread.is_alive()),
                    "reset_timeouts": getattr(self, "_reset_timeouts", 0)}

    def reset(self, wait=0.5):
        # Ordering: publication -> lifecycle -> stats. Never force native calls to exit.
        if not self._publish_lock.acquire(timeout=wait):
            with self._lifecycle_lock:
                self._reset_timeouts = getattr(self, "_reset_timeouts", 0) + 1
                self._closed = True
                self._stop.set()
                self._mailbox.close()
                with self._lock:
                    self.stats.publish_fps = 0.0
                    self.stats.last_error = "Video output reset timeout"
            raise TimeoutError("Video output reset timeout")
        try:
            with self._lifecycle_lock:
                if self._closed:
                    return
                self._generation = self._mailbox.reset()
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
        finally:
            self._publish_lock.release()

    def note_video_packet(self):
        with self._lifecycle_lock:
            if not self._start_locked():
                return
            with self._lock:
                self.stats.video_packets_seen += 1
                value = self.stats.video_packets_seen & 0xFFFFFFFF
            if self._shm is not None:
                struct.pack_into("<I", self._shm.buf, 28, value)

    def submit_frame(self, frame):
        if frame is None:
            return
        with self._lifecycle_lock:
            if not self._start_locked():
                return
            accepted, replaced = self._mailbox.offer(frame)
            if not accepted:
                return
            with self._lock:
                self.stats.frames_submitted += 1
                self.stats.frames_dropped += int(replaced)
                submitted = self.stats.frames_submitted & 0xFFFFFFFF
            if self._shm is not None:
                struct.pack_into("<I", self._shm.buf, 60, submitted)
