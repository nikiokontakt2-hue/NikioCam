import unittest
from session_audit import SessionAudit


class AuditTrendTests(unittest.TestCase):
    def test_session_gate_and_stop(self):
        a = SessionAudit()
        a.receiver(10, {'last_frame_at':9,'decode_fps':60})
        self.assertFalse(a.trends.receiver)
        a.begin(10)
        a.receiver(15, {'last_frame_at':14,'decode_fps':60})
        a.receiver(16, {'last_frame_at':15,'decode_fps':59})
        a.receiver(20, {'last_frame_at':19,'decode_fps':60}, standby=True)
        a.receiver(25, {'last_frame_at':19,'decode_fps':60})
        self.assertEqual([p['decode_fps'] for p in a.trends.receiver], [60,None,None])
        self.assertEqual([p['s'] for p in a.trends.receiver],[5,10,15])
        a.finish(25)
        a.receiver(30, {'last_frame_at':29,'decode_fps':60})
        self.assertEqual(len(a.trends.receiver),3)
        a.begin(30)
        self.assertFalse(a.trends.receiver)

    def test_phone_rate_terminal_and_missing(self):
        a=SessionAudit(); a.begin(10)
        def snap(stamp, **kw):
            return {'diagnostics':{'captured_at_ms':stamp,'streaming':True,'encoder_fps':60,**kw}}
        a.phone(10,snap(1)); a.phone(15,snap(2)); a.phone(25,snap(2))
        a.phone(26,snap(3,thermal_stopped=True,thermal_level=4))
        self.assertEqual(len(a.trends.phone),2)
        self.assertIsNone(a.trends.phone[-1]['encoder_fps'])
        self.assertEqual(a.trends.phone[-1]['thermal_level'],4)
        self.assertTrue(a.summary(26)['thermal_stop_seen'])

    def test_invalid_large_counter(self):
        a=SessionAudit(); a.begin(0)
        a.receiver(5,{'last_frame_at':4,'decode_fps':10**1000,'reconnects':10**1000})
        self.assertIsNone(a.trends.receiver[0]['decode_fps'])
        self.assertNotIn('reconnects',a.summary(5)['receiver_counter_max'])
