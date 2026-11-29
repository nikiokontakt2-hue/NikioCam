"""One pending frame, atomic replacement and generation-aware wakeups."""
from threading import Condition


class LatestMailbox:
    def __init__(self):
        self._condition = Condition()
        self._frame = None
        self._generation = 0
        self._changed = False
        self._closed = False

    def offer(self, frame):
        """Return (accepted, replaced); never wait for consumer progress."""
        if frame is None:
            raise ValueError("Missing frame")
        with self._condition:
            if self._closed:
                return False, False
            replaced = self._frame is not None
            self._frame = frame
            self._condition.notify()
            return True, replaced

    def take(self):
        """Wait for frame/reset/close. None is terminal; (generation,None) is reset."""
        with self._condition:
            self._condition.wait_for(lambda: self._closed or self._changed or self._frame is not None)
            if self._closed:
                return None
            item = self._generation, self._frame
            self._frame = None
            self._changed = False
            return item

    def reset(self):
        with self._condition:
            self._generation += 1
            self._frame = None
            self._changed = True
            self._condition.notify_all()
            return self._generation

    def close(self):
        with self._condition:
            self._closed = True
            self._frame = None
            self._condition.notify_all()
