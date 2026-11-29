import unittest
from control_policy import AutoRollback, queue_screen


class ControlPolicyTests(unittest.TestCase):
    def test_multiple_auto_writes(self):
        r = AutoRollback()
        r.record("a", {"bitrate":30}, {"bitrate":20}, {"bitrate":20})
        r.record("a", {"bitrate":20,"hevc":True}, {"bitrate":12,"hevc":False}, {"bitrate":12,"hevc":False})
        self.assertEqual(r.patch("a", {"bitrate":12,"hevc":False}), {"bitrate":30,"hevc":True})

    def test_conflicting_manual_edit(self):
        r = AutoRollback()
        r.record("a", {"bitrate":30,"hevc":True}, {"bitrate":20,"hevc":False}, {"bitrate":20,"hevc":False})
        r.observe("a", {"bitrate":16,"hevc":False})
        self.assertEqual(r.patch("a", {"bitrate":20,"hevc":False}), {"hevc":True})

    def test_unconfirmed_and_wrong_phone(self):
        r = AutoRollback()
        r.record("a", {"bitrate":30}, {"bitrate":30}, {"bitrate":20})
        self.assertEqual(r.patch("a", {"bitrate":20}), {})
        r.record("a", {"bitrate":30}, {"bitrate":20}, {"bitrate":20})
        self.assertEqual(r.patch("b", {"bitrate":20}), {})
        r.observe("b", {"bitrate":20})
        self.assertFalse(r.entries)

    def test_return_to_baseline(self):
        r = AutoRollback()
        r.record("a", {"bitrate":30}, {"bitrate":20}, {"bitrate":20})
        r.record("a", {"bitrate":20}, {"bitrate":30}, {"bitrate":30})
        self.assertFalse(r.entries)

    def test_missing_field_does_not_restore(self):
        r = AutoRollback()
        r.record("a", {"bitrate":30}, {"bitrate":20}, {"bitrate":20})
        self.assertFalse(r.patch("a", {}))

    def test_screen_queue(self):
        for inflight in ("monitor","report","combined","read"):
            self.assertEqual(queue_screen("black_off", inflight, "a"), ("black_off","a"))
        for inflight in ("apply","auto_apply","start","stop",None):
            self.assertIsNone(queue_screen("black_on", inflight, "a"))
        self.assertIsNone(queue_screen("start","monitor","a"))
        self.assertIsNone(queue_screen("black_off","monitor",None))
