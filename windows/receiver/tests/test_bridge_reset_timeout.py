import struct
import time
import unittest
from multiprocessing import shared_memory
from test_bridge_lifecycle import Bridge
from receiver_cleanup import release_session


class ResetTimeoutTests(unittest.TestCase):
    def setUp(self):
        self.bridge = Bridge()
        self.addCleanup(self.bridge.close)
        self.addCleanup(self.bridge.release.set)

    def test_timeout_is_terminal_and_keeps_mapping(self):
        b = self.bridge
        b.release.clear()
        b.submit_frame('inflight')
        self.assertTrue(b.entered.wait(2))
        b.submit_frame('pending')
        original_worker = b._thread
        reader = shared_memory.SharedMemory(name=b._shm.name)
        try:
            started = time.monotonic()
            with self.assertRaises(TimeoutError):
                b.reset(wait=0.02)
            self.assertLess(time.monotonic() - started, 0.5)
            self.assertEqual(b.lifecycle_snapshot(), {'closed': True, 'worker_alive': True, 'reset_timeouts': 1})
            b.start()
            b.submit_frame('rejected')
            b.note_video_packet()
            self.assertIs(b._thread, original_worker)
            self.assertEqual(b.stats.frames_submitted, 2)
            self.assertEqual(b.stats.video_packets_seen, 0)
            self.assertFalse(b.close(wait=0))
            self.assertIsNotNone(b._shm)
            b.release.set()
            original_worker.join(2)
            self.assertFalse(original_worker.is_alive())
            self.assertEqual(struct.unpack_from('<Q', reader.buf, 32)[0], 0)
            self.assertTrue(b.close())
            self.assertEqual(b.published, ['inflight'])
            self.assertEqual(struct.unpack_from('<Q', reader.buf, 32)[0], 0)
            self.assertEqual(b.lifecycle_snapshot(), {'closed': True, 'worker_alive': False, 'reset_timeouts': 1})
        finally:
            reader.close()

    def test_cleanup_timeout_does_not_skip_container(self):
        b = self.bridge
        b.release.clear()
        b.submit_frame('inflight')
        self.assertTrue(b.entered.wait(2))
        calls = []
        class Resource:
            def clear(self):
                calls.append('preview')
            def reset(self):
                calls.append('audio')
            def close(self):
                calls.append('container')
        resource = Resource()
        started = time.monotonic()
        self.assertEqual(release_session(resource, resource, b, resource), ['video'])
        self.assertLess(time.monotonic() - started, 2.0)
        self.assertEqual(calls, ['preview', 'audio', 'container'])
        self.assertTrue(b.lifecycle_snapshot()['closed'])
        self.assertFalse(b.close(wait=0))

    def test_normal_reset_does_not_close(self):
        b = self.bridge
        b.start()
        b.reset()
        self.assertEqual(b.lifecycle_snapshot(), {'closed': False, 'worker_alive': True, 'reset_timeouts': 0})
        self.assertEqual(b._generation, 1)
        b.submit_frame('new')
        self.assertTrue(b.entered.wait(2))

    def test_reset_releases_lock_on_exception(self):
        b = self.bridge
        b.start()
        old = b._invalidate_latest
        def fail():
            raise RuntimeError('test')
        b._invalidate_latest = fail
        try:
            with self.assertRaises(RuntimeError):
                b.reset()
            self.assertTrue(b._publish_lock.acquire(blocking=False))
            b._publish_lock.release()
        finally:
            b._invalidate_latest = old

    def test_reset_after_close_does_not_restart(self):
        b = self.bridge
        b.start()
        self.assertTrue(b.close())
        b.reset()
        self.assertEqual(b.lifecycle_snapshot(), {'closed': True, 'worker_alive': False, 'reset_timeouts': 0})
        self.assertIsNone(b._shm)
