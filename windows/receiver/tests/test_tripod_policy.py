import unittest
from tripod_policy import TripodSetup


def snap(**kw):
    d = {"streaming":True,"black_screen":False,"thermal_level":1,"encoder_fps":60}
    d.update(kw)
    return {"diagnostics":d}


class TripodTests(unittest.TestCase):
    def test_wait_and_confirm(self):
        p=TripodSetup()
        p.begin(0,True)
        self.assertFalse(p.observe(1,snap(encoder_fps=0)))
        self.assertTrue(p.observe(2,snap()))
        p.result(3,False)
        self.assertFalse(p.observe(20,snap()))

    def test_bounded_not_ready_retry(self):
        p=TripodSetup()
        p.begin(0,True)
        for now in (1,10,19):
            self.assertTrue(p.observe(now,snap()))
            p.result(now+1,True)
            self.assertFalse(p.observe(now+2,snap()))
        self.assertFalse(p.pending)

    def test_thermal_or_already_black(self):
        for data in (snap(thermal_stopped=True),snap(black_screen=True)):
            p=TripodSetup()
            p.begin(0,True)
            self.assertFalse(p.observe(1,data))
            self.assertFalse(p.pending)

    def test_expiration_and_manual_override(self):
        p=TripodSetup()
        p.begin(0,True)
        self.assertFalse(p.observe(121,snap()))
        p.begin(200,True)
        self.assertTrue(p.observe(201,snap()))
        p.cancel()
        p.result(202,True)
        self.assertFalse(p.pending)

    def test_disabled(self):
        p=TripodSetup()
        p.begin(0,False)
        self.assertFalse(p.observe(1,snap()))
