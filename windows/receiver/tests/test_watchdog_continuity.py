import unittest
from stream_health import VideoWatchdog
from receiver_cleanup import release_session


class WatchdogTests(unittest.TestCase):
    def test_no_packets_and_empty_flush(self):
        w = VideoWatchdog(0)
        for i in range(9):
            w.packet(i, 0)
        self.assertEqual(w.reason(8), "video_no_recent_packets")

    def test_continuous_packets_without_output(self):
        w = VideoWatchdog(0)
        for i in range(81):
            w.packet(i / 10, 100)
        self.assertEqual(w.reason(8), "video_packets_no_frames")
        self.assertEqual(w.snapshot(8)["recent_packets_without_frame"], 8)
        self.assertEqual(w.reason(9.01), "video_no_recent_packets")

    def test_burst_is_not_continuous_evidence(self):
        w = VideoWatchdog(0)
        for _ in range(100):
            w.packet(8, 100)
        self.assertEqual(w.reason(8), "video_insufficient_evidence")

    def test_gap_and_rollback_discard_evidence(self):
        w = VideoWatchdog(0)
        for i in range(21):
            w.packet(i / 10, 100)
        w.packet(8, 100)
        self.assertEqual(w.reason(8), "video_insufficient_evidence")
        w.packet(7, 100)
        self.assertEqual(w.packets_without_frame, 1)
        self.assertEqual(w.reason(6), None)

    def test_frame_resets_evidence(self):
        w = VideoWatchdog(0)
        for i in range(81):
            w.packet(i / 10, 100)
        w.frame(8)
        self.assertEqual(w.snapshot(8), {"reason": None, "recent_packets_without_frame": 0})
        self.assertEqual(w.reason(13), "video_no_recent_packets")

    def test_long_session_bounded(self):
        w = VideoWatchdog(0)
        for i in range(43200):
            w.packet(i, 100)
        self.assertEqual(w.packets_without_frame, 8)
        self.assertEqual(len(vars(w)), 7)


class CleanupTests(unittest.TestCase):
    def resources(self, fail):
        calls = []
        class Resource:
            def __init__(self, name):
                self.name = name
            def release(self):
                calls.append(self.name)
                if self.name in fail:
                    raise RuntimeError("private rtsp URL")
            clear = reset = close = release
        return calls, [Resource(n) for n in ("preview", "audio", "video", "container")]

    def test_every_release_even_after_failure(self):
        for stage in ("preview", "audio", "video", "container"):
            calls, resources = self.resources({stage})
            self.assertEqual(release_session(*resources), [stage])
            self.assertEqual(calls, ["preview", "audio", "video", "container"])

    def test_multiple_failures_redacted(self):
        calls, resources = self.resources({"preview", "video", "container"})
        self.assertEqual(release_session(*resources), ["preview", "video", "container"])
        self.assertEqual(len(calls), 4)

    def test_no_container_and_success(self):
        calls, resources = self.resources(set())
        self.assertEqual(release_session(*resources), [])
        self.assertEqual(len(calls), 4)
        calls.clear()
        self.assertEqual(release_session(*resources[:3], None), [])
        self.assertEqual(len(calls), 3)
