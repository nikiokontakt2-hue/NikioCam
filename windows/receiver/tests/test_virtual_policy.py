import unittest
from virtual_policy import fit_even, FramePacer


class VirtualPolicyTests(unittest.TestCase):
    def test_fit(self):
        self.assertEqual(fit_even(1920, 1080, 1920, 1080), (0, 0, 1920, 1080))
        self.assertEqual(fit_even(1080, 1920, 1920, 1080), (656, 0, 606, 1080))
        self.assertEqual(fit_even(1920, 1080, 1280, 720), (0, 0, 1280, 720))
        with self.assertRaises(ValueError):
            fit_even(0, 10, 20, 20)

    def test_rate_cap(self):
        p = FramePacer(30)
        self.assertEqual(sum(p.accept(i / 60) for i in range(60)), 30)

    def test_no_burst(self):
        p = FramePacer(60)
        self.assertTrue(p.accept(0))
        self.assertTrue(p.accept(10))
        self.assertFalse(p.accept(10.001))

    def test_no_fake_fps(self):
        p = FramePacer(60)
        self.assertEqual(sum(p.accept(i / 30) for i in range(30)), 30)
