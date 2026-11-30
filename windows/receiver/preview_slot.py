"""Single pending preview frame with a tracked GUI borrow and session drain."""
from threading import Condition
from time import monotonic


class LatestFrameSlot:
    """Single-frame handoff: freshness wins over completeness."""

    def __init__(self, enabled=True):
        self._lock = Condition()
        self._enabled = bool(enabled)
        self._frame = None
        self._seq = 0
        self._decoded_at = 0.0
        self._last_taken_seq = 0
        self._overwritten_total = 0
        self._epoch = 0
        self._borrowed = False
        self._draining = False

    def publish(self, frame):
        now = monotonic()
        with self._lock:
            if not self._enabled or self._draining:
                return self._seq
            if self._seq > self._last_taken_seq:
                self._overwritten_total += 1
            self._seq += 1
            self._frame = frame
            self._decoded_at = now
            return self._seq

    def _clear_locked(self):
        self._frame = None
        self._decoded_at = 0.0
        self._last_taken_seq = self._seq

    def clear(self):
        with self._lock:
            self._clear_locked()
            self._epoch += 1

    def drain(self):
        """Decoder owner only. Never close its container during a GUI borrow."""
        with self._lock:
            self._draining = True
            self._clear_locked()
            self._epoch += 1
            try:
                self._lock.wait_for(lambda: not self._borrowed)
            finally:
                self._draining = False

    def set_enabled(self, enabled):
        with self._lock:
            self._enabled = bool(enabled)
            if not self._enabled:
                self._clear_locked()

    def _take_locked(self, after_seq):
        if self._draining or self._borrowed or self._frame is None or self._seq <= after_seq:
            return None
        self._last_taken_seq = self._seq
        item = self._seq, self._frame, self._decoded_at, self._overwritten_total
        self._frame = None
        return item

    def take_if_new(self, after_seq):
        """Legacy synchronous tests; production GUI must use consume()."""
        with self._lock:
            return self._take_locked(after_seq)

    def consume(self, after_seq, render):
        """Call GUI renderer without holding lock. Renderer must not retain item."""
        with self._lock:
            item = self._take_locked(after_seq)
            if item is None:
                return False
            self._borrowed = True
        try:
            return render(item)
        finally:
            item = None
            with self._lock:
                self._borrowed = False
                self._lock.notify_all()

    @property
    def epoch(self):
        with self._lock:
            return self._epoch

    @property
    def overwritten_total(self):
        with self._lock:
            return self._overwritten_total

    def snapshot(self):
        with self._lock:
            return {"epoch": self._epoch, "borrowed": self._borrowed,
                    "draining": self._draining, "pending": self._frame is not None}
