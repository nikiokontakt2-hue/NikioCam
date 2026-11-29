import unittest
from draft_merge import merge_draft, draft_conflicts, confirmed_auto_write


FIELDS = {"bitrate", "fps", "hevc"}


class DraftMergeTests(unittest.TestCase):
    def test_nonconflicting_external_change(self):
        old = {"fps":60,"bitrate":30}
        draft = {**old,"bitrate":20}
        actual = {"fps":30,"bitrate":30,"hevc":True}
        self.assertEqual(merge_draft(old,draft,actual,FIELDS),
                         (actual,{**actual,"bitrate":20},()))

    def test_conflict_keeps_expected_value(self):
        old = {"fps":60,"bitrate":30}
        draft = {**old,"bitrate":20}
        actual = {"fps":30,"bitrate":12}
        baseline, edited, conflicts = merge_draft(old,draft,actual,FIELDS)
        self.assertEqual(baseline,{"fps":30,"bitrate":30})
        self.assertEqual(edited,{"fps":30,"bitrate":20})
        self.assertEqual(conflicts,("bitrate",))
        self.assertEqual(draft_conflicts(baseline,edited,actual,FIELDS),conflicts)

    def test_phone_already_matches_and_other_device(self):
        old = {"bitrate":30}
        draft = {"bitrate":20}
        actual = {"bitrate":20}
        self.assertEqual(merge_draft(old,draft,actual,FIELDS),(actual,actual,()))
        other = {"bitrate":12}
        self.assertEqual(merge_draft(old,draft,other,FIELDS,False),(other,other,()))

    def test_missing_and_empty(self):
        old = {"fps":60,"bitrate":30}
        draft = {**old,"bitrate":20}
        self.assertEqual(merge_draft(old,draft,{},FIELDS),(old,draft,()))
        self.assertEqual(merge_draft(old,draft,{"fps":60},FIELDS)[2],("bitrate",))

    def test_partial_apply_and_no_mutation(self):
        old = {"fps":60,"bitrate":30}
        draft = {"fps":30,"bitrate":20}
        actual = {"fps":60,"bitrate":20}
        self.assertEqual(merge_draft(old,draft,actual,FIELDS),(actual,draft,()))
        self.assertEqual(old,{"fps":60,"bitrate":30})
        self.assertEqual(draft,{"fps":30,"bitrate":20})

    def test_auto_confirmation(self):
        snap = {"config":{"bitrate":20},"diagnostics":{"streaming":True}}
        self.assertTrue(confirmed_auto_write(True,{"bitrate":20},snap))
        for bad in (None, {}, {"config":None}, {**snap,"diagnostics":{"streaming":False}},
                    {**snap,"diagnostics":{"streaming":True,"thermal_stopped":True}}):
            self.assertFalse(confirmed_auto_write(True,{"bitrate":20},bad))
        self.assertFalse(confirmed_auto_write(False,{"bitrate":20},snap))
        self.assertFalse(confirmed_auto_write(True,{"bitrate":12},snap))
        self.assertFalse(confirmed_auto_write(True,{},snap))
