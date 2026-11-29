import unittest
from standby_policy import StandbyPolicy, power_advice


def snap(stamp, streaming=False, thermal=False):
    return {"diagnostics":{"captured_at_ms":stamp,"streaming":streaming,"thermal_stopped":thermal}}


class StandbyTests(unittest.TestCase):
    def test_two_distinct_stops(self):
        p=StandbyPolicy()
        self.assertIsNone(p.observe(snap(1),False))
        self.assertIsNone(p.observe(snap(1),False))
        self.assertEqual(p.observe(snap(2),False),"STOPPED")
        self.assertEqual(p.observe(None,False),"STOPPED")
        self.assertIsNone(p.observe(snap(3,True),False))

    def test_thermal_stop(self):
        p=StandbyPolicy()
        self.assertEqual(p.observe(snap(1,False,True),False),"THERMAL_STOP")
        self.assertEqual(p.observe(snap(2),False),"THERMAL_STOP")
        self.assertIsNone(p.observe(snap(3,True),False))

    def test_fresh_frames_and_unknown(self):
        p=StandbyPolicy()
        self.assertIsNone(p.observe(snap(1),True))
        self.assertIsNone(p.observe(snap(2),False))
        self.assertIsNone(p.observe(snap(3,None),False))
        self.assertIsNone(p.observe(snap(4),False))
        self.assertEqual(p.observe(snap(5),False),"STOPPED")

    def test_reset_and_old_stamp(self):
        p=StandbyPolicy()
        p.observe(snap(10,False,True),False)
        self.assertEqual(p.observe(snap(9,True),False),"THERMAL_STOP")
        p.reset()
        self.assertIsNone(p.observe(snap(1,True),False))

    def test_power_evidence(self):
        s={"powered_samples":5,"powered_span_s":60,"median_powered_current_ma":-400,"powered_percent_delta":-1}
        self.assertEqual(power_advice(s),"POWER_DEFICIT")
        s["median_powered_current_ma"]=200
        self.assertIsNone(power_advice(s))
        s["powered_percent_delta"]=0
        self.assertEqual(power_advice(s),"POWER_POSITIVE")
        s["powered_span_s"]=30
        self.assertIsNone(power_advice(s))
        self.assertIsNone(power_advice({}))

    def test_missing_breaks_stop_confirmation(self):
        p=StandbyPolicy()
        p.observe(snap(1),False)
        p.missing()
        self.assertIsNone(p.observe(snap(2),False))
        self.assertEqual(p.observe(snap(3),False),"STOPPED")
