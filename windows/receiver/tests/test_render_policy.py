import unittest
from render_policy import update_interval, saved_bool, saved_threads, saved_url, gpu_retry_on_cpu


class RenderPolicyTests(unittest.TestCase):
    def test_active_rates(self):
        self.assertEqual(update_interval(active=True, preview=True, hidden=False, eco=False, closing=False), 1/120)
        self.assertEqual(update_interval(active=True, preview=True, hidden=False, eco=True, closing=False), 1/60)

    def test_idle_rates(self):
        for active, preview, hidden in [(False, True, False), (True, False, False), (True, True, True)]:
            self.assertEqual(update_interval(active=active, preview=preview, hidden=hidden, eco=False, closing=False), 0.1)
        self.assertEqual(update_interval(active=True, preview=True, hidden=False, eco=False, closing=True), 0.05)

    def test_invalid_settings(self):
        self.assertFalse(saved_bool({"x": "false"}, "x", False))
        self.assertTrue(saved_bool({"x": True}, "x", False))
        self.assertEqual(saved_threads({"decoder_threads": True}), 2)
        self.assertEqual(saved_threads({"decoder_threads": 4.0}), 2)
        self.assertEqual(saved_threads({"decoder_threads": 4}), 4)
        self.assertEqual(saved_url({"url": []}, "default"), "default")
        self.assertEqual(saved_url({"url": "x"*2049}, "default"), "default")
        self.assertEqual(saved_url({"url": "rtsp://localhost/"}, "default"), "rtsp://localhost/")

    def test_gpu_failure_stage(self):
        self.assertTrue(gpu_retry_on_cpu("gpu_setup"))
        self.assertTrue(gpu_retry_on_cpu("decode"))
        self.assertFalse(gpu_retry_on_cpu("transport"))
        self.assertFalse(gpu_retry_on_cpu("audio"))
