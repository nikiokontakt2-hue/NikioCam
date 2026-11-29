import unittest
from types import SimpleNamespace
from preview_work import PreviewWork


class PreviewWorkTests(unittest.TestCase):
    def setUp(self):
        self.created = []
        def factory():
            converter = SimpleNamespace(reformat=lambda frame, **kw: kw)
            self.created.append(converter)
            return converter
        self.work = PreviewWork(factory)
        self.frame = SimpleNamespace(width=1920, height=1080, format=SimpleNamespace(name="yuv420p"))

    def test_context_reused(self):
        for _ in range(1000):
            self.assertEqual(self.work.convert(self.frame, False), dict(width=1920, height=1080, format="rgb24"))
        self.assertEqual(len(self.created), 1)

    def test_mode_change(self):
        self.work.convert(self.frame, False)
        self.assertEqual(self.work.convert(self.frame, True), dict(width=960, height=540, format="rgb24"))
        self.work.convert(self.frame, False)
        self.assertEqual(len(self.created), 3)

    def test_source_change(self):
        self.work.convert(self.frame, True)
        self.frame.format.name = "nv12"
        self.work.convert(self.frame, True)
        self.frame.width, self.frame.height = 1080, 1920
        self.assertEqual(self.work.convert(self.frame, True)["height"], 960)
        self.assertEqual(len(self.created), 3)

    def test_clear_releases_context(self):
        self.work.convert(self.frame, False)
        self.work.clear_converter()
        self.assertIsNone(self.work.converter)
        self.assertIsNone(self.work.signature)
        self.work.convert(self.frame, False)
        self.assertEqual(len(self.created), 2)

    def test_failure_backoff(self):
        now = 1.0
        for delay in (0.25, 0.5, 1.0, 2.0, 2.0):
            self.assertTrue(self.work.ready(now))
            self.work.failure(now)
            self.assertFalse(self.work.ready(now + delay / 2))
            now += delay
        self.assertTrue(self.work.ready(now))
        self.assertEqual(self.work.failures, 5)
        self.work.success(1, 2, 3)
        self.work.failure(now)
        self.assertEqual(self.work.retry_at, now + 0.25)

    def test_metrics_lifetime(self):
        self.assertIsNone(self.work.snapshot()["queue_wait_ms"])
        self.work.success(1, 2, 3)
        self.assertEqual(self.work.snapshot(), dict(queue_wait_ms=1, rgb_prepare_ms=2, texture_upload_ms=3, failures=0))
        self.work.failure(1)
        self.assertIsNone(self.work.snapshot()["rgb_prepare_ms"])
        self.work.reset()
        self.assertEqual(self.work.snapshot()["failures"], 0)

    def test_clear_does_not_cancel_backoff(self):
        self.work.failure(1)
        self.work.clear_converter()
        self.work.clear_metrics()
        self.assertFalse(self.work.ready(1.1))

    def test_failed_conversion_can_retry_new_context(self):
        self.work.convert(self.frame, False)
        self.work.failure(1)
        self.assertIsNone(self.work.converter)
        self.work.convert(self.frame, False)
        self.assertEqual(len(self.created), 2)
