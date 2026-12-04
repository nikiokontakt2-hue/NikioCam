import json
import unittest
from session_audit import SessionAudit


def phone(stamp, percent=80, temp=35, **kw):
    d = {"captured_at_ms":stamp,"streaming":True,"thermal_level":1,
         "encoder_fps":60,"sensor_metrics":{"fresh":True,"fps":59.8},
         "battery":{"percent":percent,"temp_c":temp,"plugged":2}}
    d.update(kw)
    return {"diagnostics":d}


class SessionAuditTests(unittest.TestCase):
    def test_long_session_constant_storage(self):
        a = SessionAudit()
        a.begin(0)
        for n in range(2880):
            a.phone(n*15,phone(n+1,80 if n<100 else 60,35 if n<100 else 42))
        s = a.summary(43200)
        self.assertEqual(s["elapsed_s"],43200)
        self.assertEqual(s["phone_observations"],2880)
        self.assertEqual(s["metrics"]["battery_percent"]["first"],80)
        self.assertEqual(s["metrics"]["battery_percent"]["last"],60)
        self.assertEqual(s["metrics"]["battery_temp_c"]["max"],42)
        self.assertLess(len(json.dumps(s)),3000)

    def test_receiver_observations_not_uptime(self):
        a=SessionAudit(); a.begin(0)
        a.receiver(5,{"last_frame_at":4,"decode_fps":60,"reconnects":1})
        a.receiver(6,{"last_frame_at":5,"decode_fps":10})
        a.receiver(10,{"last_frame_at":4,"decode_fps":1,"reconnects":2})
        a.receiver(100,{},standby=True)
        s=a.summary(100)
        self.assertEqual(s["receiver_observations"],{"fresh":1,"no_frame":1,"standby":1})
        self.assertEqual(s["metrics"]["decode_fps"]["sample_mean"],60)
        self.assertEqual(s["receiver_counter_max"]["reconnects"],2)

    def test_finish_freezes(self):
        a=SessionAudit(); a.begin(0); a.phone(0,phone(1)); a.finish(10)
        s=a.summary(10)
        a.phone(30,phone(2)); a.receiver(30,{})
        a.finish(40)
        self.assertEqual(a.summary(100),s)
        a.begin(100)
        self.assertEqual(a.summary(100)["phone_observations"],0)

    def test_missing_and_nonfinite(self):
        a=SessionAudit(); a.begin(0)
        a.phone(0,phone(1,percent=float("nan"),temp=200,sensor_metrics=None))
        a.phone(15,phone(1))
        a.phone(16,phone(0))
        a.phone(20,phone(2,streaming=False,thermal_level=4))
        s=a.summary(20)
        self.assertEqual(s["phone_observations"],2)
        self.assertEqual(s["metrics"]["encoder_fps"]["count"],1)
        self.assertEqual(s["metrics"]["thermal_level"]["max"],4)
        self.assertNotIn("sensor_fps",s["metrics"])
        self.assertEqual(s["metrics"]["battery_percent"]["count"],1)
        json.dumps(s,allow_nan=False)

    def test_no_session(self):
        a=SessionAudit(); a.phone(1,phone(1)); a.receiver(1,{})
        self.assertEqual(a.summary(1),{})

    def test_terminal_between_samples_and_final_counter(self):
        a=SessionAudit(); a.begin(0)
        a.phone(0,phone(1))
        a.receiver(1,{"reconnects":1})
        a.phone(2,phone(2,streaming=False,thermal_stopped=True,thermal_level=4))
        a.phone(3,phone(3,streaming=False,thermal_stopped=True,thermal_level=4))
        a.finish(4,{"reconnects":2})
        s=a.summary(60)
        self.assertTrue(s["thermal_stop_seen"])
        self.assertEqual(s["metrics"]["thermal_level"]["max"],4)
        self.assertEqual(s["phone_observations"],2)
        self.assertEqual(s["receiver_counter_max"]["reconnects"],2)
        self.assertEqual(s["last_phone_sample_age_s"],2)
        self.assertEqual(s["last_receiver_sample_age_s"],3)

    def test_resource_samples_and_terminal_reason(self):
        a = SessionAudit(); a.begin(0)
        a.receiver(5, {'last_frame_at': 4, 'decode_ms_per_frame': 2.5,
                       'decode_busy_percent': 20, 'obs_video_drops': 3},
                   resources={'working_set_mib': 120, 'private_commit_mib': 180})
        a.receiver(10, {'last_frame_at': 4, 'decode_ms_per_frame': 99},
                   resources={'working_set_mib': 125})
        a.finish(12, {'obs_video_drops': 5}, reason='worker_exit')
        s = a.summary(100)
        self.assertEqual(s['metrics']['working_set_mib']['max'], 125)
        self.assertEqual(s['metrics']['decode_ms_per_frame']['max'], 2.5)
        self.assertEqual(s['receiver_counter_max']['obs_video_drops'], 5)
        self.assertEqual(s['end_reason'], 'worker_exit')
        self.assertTrue(s['finished'])

    def test_fractional_metrics_survive_report_filter(self):
        from runtime_evidence import normalize
        a = SessionAudit(); a.begin(0)
        a.receiver(5, {'last_frame_at': 4, 'decode_fps': 59.987},
                   resources={'working_set_mib': 120.0078125})
        report = normalize(dict(a.summary(5), version='0.7.10', utc='2026-12-04T08:00:00Z'))
        self.assertEqual(report['metrics']['decode_fps']['sample_mean'], 59.99)
        self.assertEqual(report['metrics']['working_set_mib']['sample_mean'], 120.01)
