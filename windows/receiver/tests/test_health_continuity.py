import unittest
from session_health import SessionHealth


def snap(n, **kw):
    battery = dict(percent=70, temp_c=35, average_ma=-400, plugged=2)
    battery.update(kw)
    return {"diagnostics": {"streaming": True, "captured_at_ms": n+1, "battery": battery}}


class HealthContinuityTests(unittest.TestCase):
    def populated(self):
        h = SessionHealth()
        for n in range(5):
            h.add(n*15, snap(n))
        self.assertEqual(h.summary(60)["powered_span_s"], 60)
        return h

    def test_missing_keeps_history_but_invalidates_trend(self):
        h = self.populated()
        h.missing()
        self.assertEqual(h.summary(61), {"samples": 0})
        self.assertEqual(len(h.samples), 5)
        h.add(62, snap(5))
        self.assertEqual(h.summary(62)["samples"], 1)

    def test_stopped_and_thermal(self):
        for field, value in (("streaming", False), ("thermal_stopped", True)):
            h = self.populated()
            s = snap(5); s["diagnostics"][field] = value
            h.add(75, s)
            self.assertEqual(h.summary(75), {"samples": 0})

    def test_large_and_invalid_numbers(self):
        h = SessionHealth()
        h.add(0, snap(0, average_ma=10**1000, current_ma=-123, percent=101, temp_c=float("inf"), plugged=True))
        s = h.samples[-1]
        self.assertEqual(s["current_ma"], -123)
        for k in ("percent", "temp_c", "plugged"):
            self.assertIsNone(s[k])
        h.add(15, {"diagnostics": {"streaming": True, "captured_at_ms": 10**1000}})
        self.assertEqual(h.summary(15), {"samples": 0})

    def test_gap_breaks_all_trends(self):
        h = self.populated()
        h.add(120, snap(5))
        self.assertEqual(h.summary(120)["samples"], 1)
        self.assertNotIn("percent_delta", h.summary(120))

    def test_power_delta_same_source(self):
        h = self.populated()
        for n in range(5, 10):
            h.add(n*15, snap(n, plugged=1, percent=60+n))
        s = h.summary(135)
        self.assertEqual(s["powered_percent_delta"], 4)
        self.assertEqual(s["percent_delta"], -1)

    def test_twelve_hour_simulation_bounded(self):
        h = SessionHealth()
        for n in range(2880):
            h.add(n*15, snap(n))
            h.event(n, "monitor")
        self.assertEqual(len(h.samples), 120)
        self.assertEqual(len(h.events), 32)
        self.assertEqual(h.summary(2879*15)["samples"], 21)

    def test_recovery_requires_new_stamp(self):
        h = self.populated(); h.missing()
        h.add(75, snap(4))
        self.assertEqual(h.summary(75), {"samples": 0})
        h.add(76, snap(5))
        self.assertEqual(h.summary(76)["samples"], 1)
