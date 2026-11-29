import unittest
from session_health import SessionHealth, trend_text


def snap(stamp, percent=70, temp=35, ma=-400, plugged=2, streaming=True):
    return {"diagnostics":{"streaming":streaming,"captured_at_ms":stamp,"thermal_level":2,
        "battery":{"percent":percent,"temp_c":temp,"average_ma":ma,"plugged":plugged}}}


class HealthTests(unittest.TestCase):
    def test_trend_and_stale(self):
        h=SessionHealth()
        for n in range(5):
            h.add(n*15,snap(n*15000,70-n,35+n/2))
        s=h.summary(60)
        self.assertEqual(s["samples"],5)
        self.assertEqual(s["percent_delta"],-4)
        self.assertEqual(s["temp_c_delta"],2)
        self.assertEqual(s["median_powered_current_ma"],-400)
        self.assertIn("-400 mA",trend_text(s))
        self.assertEqual(h.summary(96),{"samples":0})

    def test_sampling_and_missing(self):
        h=SessionHealth()
        h.add(0,snap(1))
        h.add(15,snap(1))
        h.add(5,snap(2))
        h.add(15,snap(3,ma=float("nan")))
        h.add(30,snap(4,streaming=False))
        self.assertEqual(len(h.samples),2)
        self.assertNotIn("median_powered_current_ma",h.summary(15))

    def test_bounded_and_clear(self):
        h=SessionHealth()
        for n in range(200):
            h.add(n*15,snap(n+1))
            h.event(n,"monitor")
        self.assertEqual(len(h.samples),120)
        self.assertEqual(len(h.events),32)
        h.clear()
        self.assertFalse(h.samples)
        self.assertFalse(h.events)

    def test_unplugged_no_powered_median(self):
        h=SessionHealth()
        for n in range(5):
            h.add(n*15,snap(n+1,plugged=0))
        self.assertNotIn("median_powered_current_ma",h.summary(60))

    def test_power_source_change_and_gap(self):
        h=SessionHealth()
        for n in range(5):
            h.add(n*15,snap(n+1))
        self.assertEqual(h.summary(60)["powered_span_s"],60)
        h.add(75,snap(6,plugged=0))
        self.assertNotIn("median_powered_current_ma",h.summary(75))
        for n in range(7,10):
            h.add(n*15,snap(n,plugged=1))
        self.assertEqual(h.summary(135)["powered_span_s"],30)
        h.add(180,snap(10,plugged=1))
        self.assertNotIn("median_powered_current_ma",h.summary(180))
