import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import unittest
from receiver_core import LatestFrameSlot, ReceiverConfig, RelativeDelay


class ReceiverCoreTests(unittest.TestCase):
    def test_url_normalization(self):
        c = ReceiverConfig("192.168.0.5:8554/")
        self.assertEqual(c.normalized_url, "rtsp://192.168.0.5:8554/")
        c.validate()

    def test_invalid_url(self):
        with self.assertRaises(ValueError):
            ReceiverConfig("rtsp://").validate()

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

    def test_latest_frame_overwrites(self):
        slot = LatestFrameSlot()
        slot.publish("a")
        slot.publish("b")
        seq, frame, _, overwritten = slot.take_if_new(0)
        self.assertEqual(seq, 2)
        self.assertEqual(frame, "b")
        self.assertEqual(overwritten, 1)


if __name__ == "__main__":
    unittest.main()
