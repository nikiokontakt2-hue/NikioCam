import unittest
from diagnostic_charts import TrendHistory, render_html, numeric


class TrendTests(unittest.TestCase):
    def test_bounded_and_detached(self):
        h = TrendHistory()
        for i in range(10000):
            h.add_receiver(i*5, {'decode_fps': 60}, True)
            h.add_phone(i*15, {'streaming':True, 'encoder_fps':60})
        s=h.snapshot()
        self.assertEqual(len(s['receiver']),120)
        self.assertEqual(len(s['phone']),120)
        self.assertEqual(s['receiver'][0]['s'],9880*5)
        s['receiver'][0]['s']=0
        self.assertNotEqual(h.receiver[0]['s'],0)

    def test_missing_and_stale_not_zero(self):
        h=TrendHistory()
        h.add_receiver(5,{'decode_fps':60},False)
        h.add_phone(5,{'streaming':True,'thermal_stopped':True,'encoder_fps':60,
                       'sensor_metrics':{'fresh':True,'fps':60}})
        self.assertIsNone(h.receiver[0]['decode_fps'])
        self.assertIsNone(h.phone[0]['sensor_fps'])
        self.assertIsNone(h.phone[0]['encoder_fps'])
        self.assertIsNone(numeric(10**1000,0,1000))

    def test_zero_and_current_fallback(self):
        h=TrendHistory()
        h.add_receiver(0,{'decode_fps':0},True)
        h.add_phone(0,{'streaming':True,'encoder_fps':0,'battery':{'average_ma':float('nan'),'current_ma':-400}})
        self.assertEqual(h.receiver[0]['decode_fps'],0)
        self.assertEqual(h.phone[0]['encoder_fps'],0)
        self.assertEqual(h.phone[0]['battery_current_ma'],-400)

    def test_graph_gaps(self):
        h=TrendHistory()
        for t,v in [(0,60),(5,61),(10,None),(15,60),(40,60)]:
            h.add_receiver(t,{'decode_fps':v},True)
        html=render_html(h.snapshot())
        self.assertEqual(html.count('<line '),1)
        self.assertEqual(html.count('<circle '),4)
        self.assertNotIn('<script',html)
        self.assertIn('not end-to-end latency',html)

    def test_no_data(self):
        html=render_html(TrendHistory().snapshot())
        self.assertEqual(html.count('No observations.'),7)
        self.assertNotIn('nan',html)

    def test_sensitive_fields_not_exported(self):
        h=TrendHistory()
        h.add_phone(1,{'serial':'secret123','url':'secret456','battery':{'temp_c':34}})
        self.assertNotIn('secret',render_html(h.snapshot()))
        self.assertNotIn('secret',str(h.snapshot()))
