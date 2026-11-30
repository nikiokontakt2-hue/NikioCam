import unittest
from latency_policy import RelativeDelay, LatencyRecovery


class DelayTests(unittest.TestCase):
    def test_growth_and_recovery(self):
        d = RelativeDelay()
        self.assertEqual(d.observe(0, 100), 0)
        self.assertAlmostEqual(d.observe(1, 101.9), 900)
        self.assertAlmostEqual(d.observe(2, 102.1), 100)
        self.assertEqual(d.observe(3, 103), 0)

    def test_discontinuities(self):
        d = RelativeDelay()
        d.observe(10, 100)
        self.assertEqual(d.observe(0, 101), 0)
        self.assertEqual(d.generation, 1)
        self.assertEqual(d.observe(1, 104), 0)
        self.assertEqual(d.generation, 2)
        self.assertEqual(d.observe(2, 103), 0)
        self.assertEqual(d.generation, 3)

    def test_missing_and_bad_pts(self):
        d = RelativeDelay()
        d.observe(0, 100)
        for bad in (None, float('nan'), float('inf'), 10**500, 'bad'):
            self.assertIsNone(d.observe(bad, 101))
        self.assertEqual(d.invalid_samples, 5)
        self.assertEqual(d.generation, 1)
        self.assertEqual(d.observe(2, 102), 0)
        self.assertIsNone(d.observe(2, 103))
        self.assertIsNone(d.current(103))

    def test_freshness(self):
        d = RelativeDelay()
        d.observe(1, 10)
        self.assertTrue(d.snapshot(12)['fresh'])
        self.assertFalse(d.snapshot(12.01)['fresh'])
        self.assertFalse(d.snapshot(9)['fresh'])

    def test_long_session_constant_state(self):
        d = RelativeDelay()
        for i in range(43200):
            self.assertEqual(d.observe(i, i + 100), 0)
        self.assertEqual(d.generation, 0)
        self.assertEqual(d.invalid_samples, 0)
        self.assertEqual(len(vars(d)), 6)


class RecoveryTests(unittest.TestCase):
    def window(self, p, now, generation=0, elapsed=1, valid=10, invalid=0):
        for _ in range(valid):
            p.observe(900, generation)
        for _ in range(invalid):
            p.observe(None, generation)
        return p.finish_window(now, elapsed)

    def test_persistent_and_budget(self):
        p = LatencyRecovery()
        for start in (1, 31, 61):
            p.new_connection()
            self.assertFalse(self.window(p, start))
            self.assertFalse(self.window(p, start + 1))
            self.assertTrue(self.window(p, start + 2))
        p.new_connection()
        for t in range(100, 110):
            self.assertFalse(self.window(p, t))
        self.assertEqual(p.count, 3)

    def test_interrupted_windows(self):
        p = LatencyRecovery()
        self.assertFalse(self.window(p, 1))
        self.assertFalse(self.window(p, 2))
        self.assertFalse(self.window(p, 20, elapsed=18))
        self.assertFalse(self.window(p, 21))
        self.assertFalse(self.window(p, 22))
        self.assertTrue(self.window(p, 23))

    def test_generation_change(self):
        p = LatencyRecovery()
        self.assertFalse(self.window(p, 1))
        self.assertFalse(self.window(p, 2))
        self.assertFalse(self.window(p, 3, generation=1))
        self.assertFalse(self.window(p, 4, generation=1))
        self.assertTrue(self.window(p, 5, generation=1))

    def test_invalid_coverage(self):
        p = LatencyRecovery()
        for t in range(1, 10):
            self.assertFalse(self.window(p, t, invalid=20))
        self.assertEqual(p.count, 0)

    def test_stale_window_cannot_trigger_recovery(self):
        p = LatencyRecovery()
        self.assertFalse(self.window(p, 1))
        self.assertFalse(self.window(p, 2))
        for _ in range(10):
            p.observe(900, 0)
        self.assertFalse(p.finish_window(3, 1, fresh=False))
        self.assertFalse(self.window(p, 4))
        self.assertFalse(self.window(p, 5))
        self.assertTrue(self.window(p, 6))

    def test_cooldown_and_rollback(self):
        p = LatencyRecovery()
        for t in (1, 2):
            self.assertFalse(self.window(p, t))
        self.assertTrue(self.window(p, 3))
        self.assertFalse(self.window(p, 2))
        for t in range(3, 33):
            self.assertFalse(self.window(p, t))
        self.assertTrue(self.window(p, 33))


if __name__ == '__main__':
    unittest.main()
