import threading
import time
import unittest
from audio_monitor import AudioMonitor


class Stream:
    def __init__(self, gate=None):
        self.gate = gate
        self.entered = threading.Event()
        self.closed = threading.Event()
        self.written = []

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.closed.set()

    def write(self, pcm):
        self.entered.set()
        if self.gate is not None:
            self.gate.wait(2)
        self.written.append(pcm)


def wait_for(predicate):
    deadline = time.monotonic() + 2
    while not predicate() and time.monotonic() < deadline:
        time.sleep(0.005)
    return bool(predicate())


class MonitorTests(unittest.TestCase):
    def test_unavailable(self):
        m = AudioMonitor()
        m.set_enabled(True)
        self.assertFalse(m.enabled)
        self.assertTrue(m.stop())

    def test_lazy_open_and_idle_stop(self):
        calls = []
        m = AudioMonitor(lambda: calls.append(1))
        m.set_enabled(True)
        self.assertTrue(m.enabled)
        self.assertTrue(m.stop())
        self.assertEqual(calls, [])
        m.set_enabled(True)
        self.assertFalse(m.enabled)

    def test_order_and_disable_closes(self):
        s = Stream()
        m = AudioMonitor(lambda: s)
        try:
            m.set_enabled(True)
            for b in (b'a', b'b', b'c'):
                m.submit_pcm(b)
            self.assertTrue(wait_for(lambda: len(s.written) == 3))
            self.assertEqual(s.written, [b'a', b'b', b'c'])
            m.set_enabled(False)
            self.assertTrue(s.closed.wait(2))
        finally:
            self.assertTrue(m.stop())

    def test_bounded_overflow(self):
        gate = threading.Event()
        s = Stream(gate)
        m = AudioMonitor(lambda: s)
        try:
            m.set_enabled(True)
            m.submit_pcm(b'first')
            self.assertTrue(s.entered.wait(2))
            for i in range(20):
                m.submit_pcm(bytes([i]))
            self.assertEqual(m.snapshot(), {"enabled": True, "pending_blocks": 8,
                                            "capacity_blocks": 8, "drops": 12, "error": False})
            gate.set()
            self.assertTrue(wait_for(lambda: len(s.written) == 9))
            self.assertEqual(s.written, [b'first'] + [bytes([i]) for i in range(12, 20)])
        finally:
            gate.set()
            self.assertTrue(m.stop())

    def test_reset_discards_old_queue_and_reopens(self):
        gate = threading.Event()
        old, new = Stream(gate), Stream()
        streams = iter((old, new))
        m = AudioMonitor(lambda: next(streams))
        try:
            m.set_enabled(True)
            m.submit_pcm(b'first')
            self.assertTrue(old.entered.wait(2))
            m.submit_pcm(b'stale')
            m._clear_queue()
            m.submit_pcm(b'fresh')
            gate.set()
            self.assertTrue(old.closed.wait(2))
            self.assertTrue(wait_for(lambda: new.written == [b'fresh']))
            self.assertEqual(old.written, [b'first'])
        finally:
            gate.set()
            self.assertTrue(m.stop())

    def test_rapid_toggle_keeps_one_worker(self):
        gate = threading.Event()
        old, new = Stream(gate), Stream()
        streams = iter((old, new))
        m = AudioMonitor(lambda: next(streams))
        try:
            m.set_enabled(True)
            m.submit_pcm(b'first')
            self.assertTrue(old.entered.wait(2))
            thread = m._thread
            m.set_enabled(False)
            m.set_enabled(True)
            m.submit_pcm(b'new')
            self.assertIs(thread, m._thread)
            gate.set()
            self.assertTrue(old.closed.wait(2))
            self.assertTrue(wait_for(lambda: new.written == [b'new']))
        finally:
            gate.set()
            self.assertTrue(m.stop())

    def test_driver_failure_and_explicit_retry(self):
        s = Stream()
        def fail():
            raise RuntimeError('driver unavailable')
        m = AudioMonitor(fail)
        try:
            m.set_enabled(True)
            m.submit_pcm(b'a')
            self.assertTrue(wait_for(lambda: not m.enabled))
            self.assertEqual(m.last_error, 'driver unavailable')
            m._factory = lambda: s
            m.set_enabled(True)
            m.submit_pcm(b'b')
            self.assertTrue(wait_for(lambda: s.written == [b'b']))
            self.assertEqual(m.last_error, '')
        finally:
            self.assertTrue(m.stop())

    def test_stop_during_blocked_write(self):
        gate = threading.Event()
        s = Stream(gate)
        m = AudioMonitor(lambda: s)
        try:
            m.set_enabled(True)
            m.submit_pcm(b'a')
            self.assertTrue(s.entered.wait(2))
            m.submit_pcm(b'b')
            self.assertFalse(m.stop(wait=0))
            m.set_enabled(True)
            self.assertFalse(m.enabled)
        finally:
            gate.set()
            self.assertTrue(m.stop())
        self.assertEqual(s.written, [b'a'])
