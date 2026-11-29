import unittest
from decoder_policy import DecoderTrial


class DecoderTrialTests(unittest.TestCase):
    def arm(self):
        d = DecoderTrial(True)
        for n in range(4):
            self.assertIsNone(d.sample(n,48,95,100,"CPU","hevc"))
        self.assertEqual(d.sample(4,48,95,100,"CPU","hevc"),"gpu")
        d.reconnect()
        return d

    def test_disabled_and_low_load(self):
        for d in (DecoderTrial(False), DecoderTrial(True)):
            for n in range(20):
                self.assertIsNone(d.sample(n,60,50,0,"CPU","h264"))

    def test_accept_gpu(self):
        d = self.arm()
        for n in range(5):
            self.assertIsNone(d.sample(10+n,59,40,20,"GPU D3D11VA","hevc"))
        self.assertEqual(d.state,"gpu")

    def test_reject_slow_gpu_once(self):
        d = self.arm()
        for n in range(4):
            self.assertIsNone(d.sample(10+n,35,60,10,"GPU D3D11VA","hevc"))
        self.assertEqual(d.sample(14,35,60,10,"GPU D3D11VA","hevc"),"cpu")
        for n in range(20):
            self.assertIsNone(d.sample(20+n,48,95,100,"CPU","hevc"))
        self.assertEqual(d.attempts,1)

    def test_unconfirmed_or_changed_format(self):
        for backend, sig in (("GPU requested","hevc"),("GPU D3D11VA","h264")):
            d = self.arm()
            self.assertEqual(d.sample(10,59,20,0,backend,sig),"cpu")

    def test_failed_connections(self):
        d = self.arm()
        self.assertIsNone(d.failure())
        self.assertEqual(d.failure(),"cpu")

    def test_gap_resets_pressure(self):
        d = DecoderTrial(True)
        for n in (0,1,2,3,20):
            self.assertIsNone(d.sample(n,48,95,100,"CPU","h264"))
        self.assertEqual(len(d.pressure),1)

    def test_lag_rejects_trial(self):
        d = self.arm()
        for n in range(4):
            self.assertIsNone(d.sample(10+n,60,30,900,"GPU D3D11VA","hevc"))
        self.assertEqual(d.sample(14,60,30,900,"GPU D3D11VA","hevc"),"cpu")

    def accepted(self):
        d = self.arm()
        for n in range(10,15):
            d.sample(n,60,30,10,"GPU D3D11VA","hevc")
        self.assertEqual(d.state,"gpu")
        return d

    def test_late_degradation(self):
        d = self.accepted()
        for n in range(3600,3607):
            self.assertIsNone(d.sample(n,45,95,900,"GPU D3D11VA","hevc"))
        self.assertEqual(d.sample(3607,45,95,900,"GPU D3D11VA","hevc"),"cpu")
        self.assertEqual(d.attempts,1)
        self.assertIsNone(d.sample(3608,45,95,900,"CPU","hevc"))

    def test_low_light_or_missing_delay(self):
        d = self.accepted()
        for n in range(15,100):
            self.assertIsNone(d.sample(n,30,95,None,"GPU D3D11VA","hevc"))
        for n in range(100,200):
            self.assertIsNone(d.sample(n,30,50,100,"GPU D3D11VA","hevc"))
        self.assertEqual(d.state,"gpu")

    def test_gap_and_format_reset(self):
        d = self.accepted()
        for n in range(15,22):
            d.sample(n,45,95,900,"GPU D3D11VA","hevc")
        self.assertIsNone(d.sample(100,45,95,900,"GPU D3D11VA","hevc"))
        self.assertEqual(d.degraded,1)
        self.assertIsNone(d.sample(101,45,95,900,"GPU D3D11VA","h264"))
        self.assertEqual(d.degraded,0)

    def test_late_failures_and_transport(self):
        d = self.accepted()
        for _ in range(20):
            self.assertIsNone(d.failure(decoder_related=False))
        self.assertIsNone(d.failure())
        self.assertEqual(d.failure(),"cpu")
        self.assertIsNone(d.failure())

    def test_trial_transport_failures_do_not_consume_decoder_budget(self):
        d = self.arm()
        for _ in range(20):
            self.assertIsNone(d.failure(decoder_related=False))
        self.assertEqual(d.state, "trial")
        self.assertIsNone(d.failure())
        self.assertEqual(d.failure(), "cpu")
