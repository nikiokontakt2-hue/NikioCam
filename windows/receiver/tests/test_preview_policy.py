import sys
from pathlib import Path
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from preview_policy import preview_size, DecodeWindow


class PreviewPolicyTests(unittest.TestCase):
    def test_dimensions(self):
        self.assertEqual(preview_size(1920, 1080, True), (960, 540))
        self.assertEqual(preview_size(1080, 1920, True), (540, 960))
        self.assertEqual(preview_size(1920, 1080, False), (1920, 1080))
        self.assertEqual(preview_size(640, 480, True), (640, 480))

    def test_window(self):
        w = DecodeWindow()
        w.packet(1000000, 0.1, 20)
        w.packet(1000000, 0.2, 40)
        mbps, cost, busy = w.metrics(1)
        self.assertAlmostEqual(mbps, 16)
        self.assertAlmostEqual(cost, 5)
        self.assertAlmostEqual(busy, 30)

    def test_reset(self):
        w = DecodeWindow()
        w.packet(100, 0.1, 1)
        w.reset()
        self.assertEqual(w.metrics(1), (0, 0, 0))
        self.assertEqual(w.metrics(0), (0, 0, 0))
