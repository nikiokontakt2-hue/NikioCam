import unittest
from audio_epoch import AudioEpoch, FLAG_AUDIO_EPOCH


class AudioEpochTests(unittest.TestCase):
    def test_initial_and_reset(self):
        e = AudioEpoch()
        self.assertTrue(e.pending)
        self.assertEqual(e.sequence, 0)
        e.reserve()
        e.sent()
        self.assertFalse(e.pending)
        e.reset()
        self.assertTrue(e.pending)
        self.assertEqual(e.sequence, 1)

    def test_failed_send_keeps_marker(self):
        e = AudioEpoch()
        e.reserve()
        e.reserve()
        self.assertTrue(e.pending)
        self.assertEqual(e.sequence, 2)
        e.sent()
        self.assertFalse(e.pending)

    def test_wrap(self):
        e = AudioEpoch()
        e.sequence = 0xFFFFFFFF
        e.reserve()
        self.assertEqual(e.sequence, 0)
        self.assertEqual(FLAG_AUDIO_EPOCH & 1, 0)

    def test_many_epochs(self):
        e = AudioEpoch()
        for i in range(100000):
            if i % 100 == 0:
                e.reset()
            e.reserve()
            if i % 3:
                e.sent()
        self.assertEqual(e.sequence, 100000)
        self.assertEqual(len(vars(e)), 2)
