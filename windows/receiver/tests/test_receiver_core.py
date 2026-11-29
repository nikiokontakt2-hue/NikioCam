import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import unittest
from receiver_core import LatestFrameSlot, ReceiverConfig, RelativeDelay, LatencyRecovery


class ReceiverCoreTests(unittest.TestCase):
    def test_url_normalization(self):
        c = ReceiverConfig("192.168.0.5:8554/")
        self.assertEqual(c.normalized_url, "rtsp://192.168.0.5:8554/")
        c.validate()

    def test_invalid_url(self):
        with self.assertRaises(ValueError):
            ReceiverConfig("rtsp://").validate()

    def test_invalid_address_variants(self):
        for url in ("https://example.com", "rtsp://[bad", "rtsp://host:99999",
                    "rtsp://host:no", "rtsp://host:0", "rtsp://some host", "x" * 2050):
            with self.subTest(url=url[:40]):
                with self.assertRaisesRegex(ValueError, "Nieprawidłowy"):
                    ReceiverConfig(url).validate()
        ReceiverConfig("rtsp://[::1]:8554/").validate()

    def test_relative_delay_tracks_growth_and_recovery(self):
        delay = RelativeDelay()
        self.assertEqual(delay.observe(0.0, 10.0), 0.0)
        self.assertAlmostEqual(delay.observe(1.0, 11.3), 300.0)
        self.assertAlmostEqual(delay.observe(2.0, 12.1), 100.0)
        self.assertEqual(delay.observe(3.0, 13.0), 0.0)

    def test_relative_delay_discontinuity_and_missing_timestamp(self):
        delay = RelativeDelay()
        self.assertIsNone(delay.observe(None, 5.0))
        self.assertIsNone(delay.observe(float("nan"), 5.0))
        self.assertEqual(delay.observe(10.0, 20.0), 0.0)
        self.assertEqual(delay.observe(0.0, 21.0), 0.0)
        self.assertEqual(delay.observe(30.0, 22.0), 0.0)

    def test_decoder_threads_default(self):
        self.assertEqual(ReceiverConfig("127.0.0.1").decoder_threads, 2)
        self.assertEqual(ReceiverConfig("127.0.0.1", 4).decoder_threads, 4)

    def test_latency_recovery_persistent_backlog(self):
        p = LatencyRecovery()
        for t in (1, 2, 3):
            for _ in range(10):
                p.observe(900)
            self.assertEqual(p.finish_window(t), t == 3)
        self.assertEqual(p.count, 1)

    def test_latency_recovery_ignores_sparse_and_transient_samples(self):
        p = LatencyRecovery()
        for t in range(1, 10):
            for v in [None, float("nan"), 900, 900, 20, 20, 20, 20, 20, 20]:
                p.observe(v)
            self.assertFalse(p.finish_window(t))
        for t in range(10, 15):
            p.observe(900)
            self.assertFalse(p.finish_window(t))
        self.assertEqual(p.count, 0)

    def test_latency_recovery_cooldown_and_budget(self):
        p = LatencyRecovery()
        def window(t):
            for _ in range(10):
                p.observe(900)
            return p.finish_window(t)
        self.assertFalse(window(1))
        self.assertFalse(window(2))
        self.assertTrue(window(3))
        p.new_connection()
        for t in range(4, 33):
            self.assertFalse(window(t))
        self.assertTrue(window(33))
        p.new_connection()
        self.assertFalse(window(61))
        self.assertFalse(window(62))
        self.assertTrue(window(63))
        p.new_connection()
        for t in range(100, 110):
            self.assertFalse(window(t))
        self.assertEqual(p.count, 3)

    def test_latency_recovery_disabled_by_default(self):
        self.assertFalse(ReceiverConfig("127.0.0.1").latency_recovery)

    def test_clear_preserves_sequence(self):
        slot = LatestFrameSlot()
        first = slot.publish("old")
        slot.clear()
        self.assertIsNone(slot.take_if_new(0))
        second = slot.publish("new")
        self.assertGreater(second, first)
        self.assertEqual(slot.take_if_new(first)[1], "new")
        self.assertEqual(slot.overwritten_total, 0)

    def test_disabled_preview_releases_frame(self):
        slot = LatestFrameSlot()
        slot.publish("old")
        slot.set_enabled(False)
        self.assertIsNone(slot.take_if_new(0))
        slot.publish("ignored")
        self.assertIsNone(slot.take_if_new(0))
        slot.set_enabled(True)
        self.assertEqual(slot.publish("new"), 2)
        self.assertEqual(slot.take_if_new(1)[1], "new")

    def test_latest_frame_overwrites(self):
        slot = LatestFrameSlot()
        slot.publish("a")
        slot.publish("b")
        seq, frame, _, overwritten = slot.take_if_new(0)
        self.assertEqual(seq, 2)
        self.assertEqual(frame, "b")
        self.assertEqual(overwritten, 1)

    def test_consumed_preview_surface_released(self):
        import weakref
        class Frame: pass
        slot = LatestFrameSlot()
        frame = Frame(); ref = weakref.ref(frame)
        slot.publish(frame); del frame
        item = slot.take_if_new(0)
        self.assertIsNotNone(ref())
        del item
        self.assertIsNone(ref())
        self.assertIsNone(slot.take_if_new(0))
        slot.publish(Frame())
        self.assertEqual(slot.overwritten_total, 0)


if __name__ == "__main__":
    unittest.main()
