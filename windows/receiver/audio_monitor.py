"""Bounded, event-driven local PCM playback; independent of OBS audio."""
from collections import deque
from threading import Condition, Thread, current_thread


class AudioMonitor:
    def __init__(self, factory=None):
        self.available = factory is not None
        self._factory = factory
        self._condition = Condition()
        self._pending = deque(maxlen=8)
        self._enabled = False
        self._closed = False
        self._generation = 0
        self._thread = None
        self.drops = 0
        self.last_error = ""

    @property
    def enabled(self):
        with self._condition:
            return self._enabled

    def set_enabled(self, enabled):
        with self._condition:
            enabled = bool(enabled and self.available and not self._closed)
            if enabled == self._enabled:
                return
            self._enabled = enabled
            self._generation += 1
            self._pending.clear()
            if enabled:
                self.last_error = ""
                if self._thread is None:
                    self._thread = Thread(target=self._run, name="nikio-audio-monitor", daemon=True)
                    self._thread.start()
            self._condition.notify_all()

    def submit_pcm(self, pcm):
        if not pcm:
            return
        with self._condition:
            if not self._enabled or self._closed:
                return
            if len(self._pending) == self._pending.maxlen:
                self.drops += 1
            self._pending.append(pcm)
            self._condition.notify()

    def _clear_queue(self):
        with self._condition:
            self._generation += 1
            self._pending.clear()
            self._condition.notify_all()

    def snapshot(self):
        with self._condition:
            return {"enabled": self._enabled, "pending_blocks": len(self._pending),
                    "capacity_blocks": self._pending.maxlen, "drops": self.drops,
                    "error": bool(self.last_error)}

    def stop(self, wait=1.0):
        with self._condition:
            self._closed = True
            self._enabled = False
            self._generation += 1
            self._pending.clear()
            self._condition.notify_all()
            thread = self._thread
        if thread is not None and thread is not current_thread():
            thread.join(timeout=wait)
        return thread is None or not thread.is_alive()

    def _run(self):
        while True:
            with self._condition:
                self._condition.wait_for(lambda: self._closed or (self._enabled and self._pending))
                if self._closed:
                    return
                generation = self._generation
            try:
                # Do not reserve the speaker until the first PCM block arrives.
                with self._factory() as stream:
                    while True:
                        with self._condition:
                            self._condition.wait_for(lambda: self._closed or generation != self._generation or self._pending)
                            if self._closed or generation != self._generation:
                                break
                            pcm = self._pending.popleft()
                        # Driver I/O must not hold the producer lock. One in-flight
                        # block may finish after reset; queued old blocks cannot.
                        stream.write(pcm)
            except Exception as exc:
                with self._condition:
                    if generation == self._generation and not self._closed:
                        self.last_error = str(exc)
                        self._enabled = False
                        self._pending.clear()
                        self._generation += 1
