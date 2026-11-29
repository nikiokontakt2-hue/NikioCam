import unittest
from control_policy import AutoRollback, queue_screen, queue_explicit, pending_for_device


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

    def test_explicit_start_behind_read(self):
        for inflight in ("monitor", "report", "combined", "read"):
            self.assertEqual(queue_explicit("start", inflight, "a"), ("start", "a"))
        for command in ("start","open","status","black_on","black_off"):
            self.assertIsNone(queue_explicit(command,"apply","a"))
            self.assertIsNone(queue_explicit(command,"monitor",None))
        self.assertIsNone(queue_explicit("black_auto","monitor","a"))
        self.assertIsNone(queue_explicit("stop","monitor","a"))

    def test_start_priority_and_identity(self):
        queued = ("start","a")
        self.assertIsNone(queue_explicit("status","monitor","a",queued))
        self.assertIsNone(queue_explicit("black_off","monitor","a",queued))
        self.assertIsNone(queue_explicit("start","monitor","b",queued))
        self.assertEqual(queue_explicit("start","monitor","a",("status","a")),queued)

    def test_dispatch_cancellation(self):
        q = ("start","a")
        self.assertEqual(pending_for_device(q,"a",True,False,False,False),q)
        self.assertIsNone(pending_for_device(q,"b",True,False,False,False))
        self.assertIsNone(pending_for_device(q,"a",False,False,False,False))
        self.assertIsNone(pending_for_device(q,"a",True,True,False,False))
        self.assertIsNone(pending_for_device(q,"a",True,False,True,False))
        self.assertIsNone(pending_for_device(q,"a",True,False,False,True))
