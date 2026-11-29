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
