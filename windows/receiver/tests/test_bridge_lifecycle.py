import struct
import threading
import unittest
from multiprocessing import shared_memory
from types import SimpleNamespace
from bridge_lifecycle import BridgeLifecycle
from latest_mailbox import LatestMailbox


class Bridge(BridgeLifecycle):
    def __init__(self):
        self.enabled = True
        self._closed = False
        self._thread = self._shm = None
        self._stop = threading.Event()
        self._mailbox = LatestMailbox()
        self._lifecycle_lock = threading.Lock()
        self._publish_lock = threading.Lock()
        self._lock = threading.Lock()
        self._generation = 0
        self.stats = SimpleNamespace(video_packets_seen=0, frames_submitted=0,
                                     frames_dropped=0, publish_fps=0, last_error='')
        self.starts = 0
        self.entered = threading.Event()
        self.release = threading.Event()
        self.release.set()
        self.published = []

    def _ensure_shared_memory(self):
        if self._shm is None:
            self._shm = shared_memory.SharedMemory(create=True, size=128)
        self.starts += 1

    def _invalidate_latest(self):
        struct.pack_into('<Q', self._shm.buf, 32, 0) if self._shm is not None else None

    def _run(self):
        while not self._stop.is_set():
            item = self._mailbox.take()
            if item is None:
                break
            generation, frame = item
            with self._publish_lock:
                if generation != self._generation or frame is None or self._stop.is_set():
                    continue
                self.entered.set()
                self.release.wait(3)
                self.published.append(frame)
                struct.pack_into('<Q', self._shm.buf, 32, 1)


class LifecycleTests(unittest.TestCase):
    def setUp(self):
        self.bridge = Bridge()
        self.addCleanup(self.bridge.close)
        self.addCleanup(self.bridge.release.set)

    def parallel(self, fn, count=8):
        barrier = threading.Barrier(count)
        errors = []
        def run():
            try:
                barrier.wait(2)
                fn()
            except Exception as exc:
                errors.append(exc)
        threads = [threading.Thread(target=run) for _ in range(count)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(4)
            self.assertFalse(t.is_alive())
        self.assertEqual(errors, [])

    def test_concurrent_start_single_worker(self):
        self.parallel(self.bridge.start)
        self.assertEqual(self.bridge.starts, 1)
        self.assertTrue(self.bridge._thread.is_alive())

    def test_close_during_publish_retains_mapping(self):
        b = self.bridge
        b.release.clear()
        b.submit_frame('first')
        self.assertTrue(b.entered.wait(2))
        self.assertFalse(b.close(wait=0))
        self.assertIsNotNone(b._shm)
        b.submit_frame('rejected')
        b.note_video_packet()
        self.assertEqual(b.stats.frames_submitted, 1)
        b.release.set()
        self.assertTrue(b.close())
        self.assertEqual(b.published, ['first'])
        self.assertIsNone(b._shm)

    def test_producer_independent_of_publish_lock(self):
        b = self.bridge
        b.release.clear()
        b.submit_frame('first')
        self.assertTrue(b.entered.wait(2))
        self.parallel(lambda: (b.note_video_packet(), b.submit_frame('pending')))
        self.assertEqual(b.stats.video_packets_seen, 8)
        self.assertEqual(b.stats.frames_submitted, 9)
        self.assertEqual(b.stats.frames_dropped, 7)

    def test_concurrent_close_and_producer(self):
        b = self.bridge
        b.start()
        reader = shared_memory.SharedMemory(name=b._shm.name)
        try:
            self.parallel(lambda: (b.note_video_packet(), b.submit_frame('x'), b.close()))
            self.assertTrue(b.close())
            self.assertEqual(struct.unpack_from('<Q', reader.buf, 32)[0], 0)
            b.start()
            b.reset()
            self.assertIsNone(b._thread)
            self.assertIsNone(b._shm)
        finally:
            reader.close()

    def test_reset_and_close_race(self):
        b = self.bridge
        b.start()
        self.parallel(lambda: (b.reset(), b.close()))
        self.assertTrue(b.close())
        self.assertIsNone(b._shm)

    def test_reset_invalidates_mapping_and_preserves_worker(self):
        b = self.bridge
        b.start()
        worker = b._thread
        struct.pack_into('<Q', b._shm.buf, 32, 99)
        b.reset()
        self.assertEqual(b._generation, 1)
        self.assertEqual(struct.unpack_from('<Q', b._shm.buf, 32)[0], 0)
        self.assertIs(b._thread, worker)
