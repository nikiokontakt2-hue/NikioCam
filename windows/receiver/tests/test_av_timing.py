import unittest
from fractions import Fraction
from types import SimpleNamespace
from unittest.mock import patch
from av_timing import AvTiming, audio_timestamp, media_timestamp_ns, MAX_TIMESTAMP_NS, frame_seconds


class TimingTests(unittest.TestCase):
    def pair(self, m, t, drift=0):
        m.observe('video', t + 500, t + 1000)
        m.observe('audio', t + 20, t + 1000 + drift)

    def test_different_epochs_and_drift(self):
        m = AvTiming()
        self.pair(m, 0)
        self.assertFalse(m.snapshot(1000)['comparable'])
        self.pair(m, 1, .15)
        s = m.snapshot(1001.15)
        self.assertTrue(s['comparable'])
        self.assertAlmostEqual(s['audio_minus_video_drift_ms'], 150)
        self.pair(m, 2)
        self.assertEqual(m.snapshot(1002)['audio_minus_video_drift_ms'], 0)

    def test_stale_or_not_contemporaneous(self):
        m = AvTiming()
        self.pair(m, 0)
        self.pair(m, 1, .5)
        self.assertFalse(m.snapshot(1001.5)['comparable'])
        self.assertIsNone(m.snapshot(1004)['audio_drift_ms'])

    def test_discontinuity_and_gap_reset_pair(self):
        m = AvTiming()
        self.pair(m, 0)
        self.pair(m, 1)
        m.observe('video', 1, 1001.1)
        self.assertEqual(m.discontinuities, 1)
        self.assertFalse(m.snapshot(1001.1)['comparable'])
        m.observe('video', 2, 1005)
        self.assertEqual(m.discontinuities, 2)

    def test_invalid_samples_and_rollback(self):
        m = AvTiming()
        self.pair(m, 0)
        self.pair(m, 1)
        m.observe('audio', float('nan'), 1001)
        self.assertEqual(m.snapshot(1001)['invalid_samples'], 1)
        self.assertFalse(m.snapshot(1001)['comparable'])
        m.observe('video', 1, 9)
        m.observe('video', 2, 8)
        self.assertEqual(m.discontinuities, 1)
        m.observe('audio', 10**500, 8)
        self.assertEqual(m.invalid, 2)

    def test_twelve_hour_simulation(self):
        m = AvTiming()
        for i in range(43200):
            self.pair(m, i)
        self.assertEqual(len(m._tracks), 2)
        self.assertEqual(m.snapshot(44199)['audio_minus_video_drift_ms'], 0)
        self.assertEqual(m.discontinuities, 0)

    def test_missing_frame_time(self):
        class Broken:
            @property
            def time(self):
                raise RuntimeError("missing time")
        self.assertIsNone(frame_seconds(Broken()))
        self.assertEqual(frame_seconds(SimpleNamespace(time=1.25)), 1.25)

    def test_exact_rational(self):
        frame = SimpleNamespace(pts=123456789123, time_base=Fraction(1, 48000))
        self.assertEqual(media_timestamp_ns(frame), 123456789123 * 10**9 // 48000)
        self.assertEqual(audio_timestamp(frame), (123456789123 * 10**9 // 48000, True))
        self.assertEqual(media_timestamp_ns(SimpleNamespace(pts=0, time_base=Fraction(1, 1))), 0)

    @patch('av_timing.monotonic_ns', return_value=123)
    def test_invalid_unsigned_timestamp(self, _clock):
        for pts in (-1, None, MAX_TIMESTAMP_NS, float('nan'), float('inf')):
            self.assertEqual(audio_timestamp(SimpleNamespace(pts=pts, time_base=Fraction(1, 1))), (123, False))
        for base in (None, 0, -1):
            self.assertEqual(audio_timestamp(SimpleNamespace(pts=1, time_base=base)), (123, False))


if __name__ == '__main__':
    unittest.main()
