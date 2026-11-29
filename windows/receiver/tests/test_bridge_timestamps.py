import unittest
from fractions import Fraction
from types import SimpleNamespace
from unittest.mock import patch
from av_timing import audio_timestamp, video_timestamp, VIDEO_TS_MEDIA, VIDEO_TS_LOCAL


class BridgeTimestampTests(unittest.TestCase):
    def test_zero_is_media(self):
        frame = SimpleNamespace(pts=0, time_base=Fraction(1, 90000))
        self.assertEqual(video_timestamp(frame), (0, VIDEO_TS_MEDIA))
        self.assertEqual(audio_timestamp(frame), (0, True))

    def test_rational_conversion_shared(self):
        frame = SimpleNamespace(pts=123456789123, time_base=Fraction(1, 90000))
        expected = frame.pts * 10**9 // 90000
        self.assertEqual(video_timestamp(frame), (expected, VIDEO_TS_MEDIA))
        self.assertEqual(audio_timestamp(frame), (expected, True))

    @patch('av_timing.monotonic_ns', return_value=123)
    def test_invalid_or_absent_pts_is_local(self, _clock):
        for pts in (None, -1, float('nan'), float('inf'), 2**64):
            frame = SimpleNamespace(pts=pts, time_base=Fraction(1, 1))
            self.assertEqual(video_timestamp(frame), (123, VIDEO_TS_LOCAL))
            self.assertEqual(audio_timestamp(frame), (123, False))

    @patch('av_timing.monotonic_ns', return_value=123)
    def test_property_error_falls_back(self, _clock):
        class Broken:
            @property
            def pts(self):
                raise RuntimeError('unavailable')
        self.assertEqual(video_timestamp(Broken()), (123, VIDEO_TS_LOCAL))
        self.assertEqual(audio_timestamp(Broken()), (123, False))
