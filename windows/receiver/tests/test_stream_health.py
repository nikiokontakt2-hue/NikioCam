import sys
from pathlib import Path
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from stream_health import VideoWatchdog, frame_state


class StreamHealthTests(unittest.TestCase):
    def test_startup(self):
        w = VideoWatchdog(10)
        self.assertFalse(w.stalled(17.99))
        self.assertTrue(w.stalled(18))

    def test_live_stall(self):
        w = VideoWatchdog(10)
        w.frame(12)
        self.assertFalse(w.stalled(16.99))
        self.assertTrue(w.stalled(17))

    def test_new_frame_restarts_timeout(self):
        w = VideoWatchdog(10)
        w.frame(12)
        w.frame(16)
        self.assertFalse(w.stalled(17))
        self.assertTrue(w.stalled(21))

    def test_health_display(self):
        self.assertEqual(frame_state(10, 0, True), "oczekiwanie")
        self.assertEqual(frame_state(10, 9, True), "obraz aktywny")
        self.assertEqual(frame_state(10, 8, True), "brak świeżych klatek")
        self.assertEqual(frame_state(10, 9, False), "rozłączony")
