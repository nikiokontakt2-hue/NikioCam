import unittest
from phone_clock import PhoneClock


def snap(stamp):
    return {"diagnostics":{"captured_at_ms":stamp}}


class PhoneClockTests(unittest.TestCase):
    def test_rollback_confirmed(self):
        p=PhoneClock()
        self.assertEqual(p.observe("a",snap(100)),"normal")
        self.assertEqual(p.observe("a",snap(10)),"reject")
        self.assertEqual(p.observe("a",snap(11)),"epoch")
        self.assertEqual(p.observe("a",snap(12)),"normal")

    def test_single_old_or_duplicate(self):
        p=PhoneClock(); p.observe("a",snap(100))
        self.assertEqual(p.observe("a",snap(90)),"reject")
        self.assertEqual(p.observe("a",snap(90)),"reject")
        self.assertEqual(p.observe("a",snap(101)),"normal")
        self.assertEqual(p.observe("a",snap(101)),"normal")

    def test_missing_interrupts_confirmation(self):
        p=PhoneClock(); p.observe("a",snap(100)); p.observe("a",snap(10))
        p.missing()
        self.assertEqual(p.observe("a",snap(11)),"reject")
        self.assertEqual(p.observe("a",snap(12)),"epoch")

    def test_new_device_and_invalid(self):
        p=PhoneClock(); p.observe("a",snap(100))
        self.assertEqual(p.observe("b",snap(10)),"normal")
        for value in (None,True,float("nan"),-1,"x"):
            self.assertEqual(p.observe("b",snap(value)),"unknown")
        self.assertEqual(p.observe("b",snap(11)),"normal")

    def test_reset(self):
        p=PhoneClock(); p.observe("a",snap(100)); p.reset()
        self.assertEqual(p.observe("a",snap(1)),"normal")

    def test_huge_timestamp_does_not_poison_epoch(self):
        p=PhoneClock(); p.observe("a",snap(100)); p.observe("a",snap(10))
        for value in (10**1000, 10**16+1, float("inf"), -float("inf")):
            self.assertEqual(p.observe("a",snap(value)),"unknown")
        self.assertEqual(p.last,100)
        self.assertEqual(p.observe("a",snap(11)),"reject")
        self.assertEqual(p.observe("a",snap(12)),"epoch")

    def test_invalid_identity_does_not_switch_phone(self):
        p=PhoneClock(); p.observe("a",snap(100))
        for serial in (None, "", True, 42, ["b"]):
            self.assertEqual(p.observe(serial,snap(1000)),"unknown")
        self.assertEqual(p.serial,"a")
        self.assertEqual(p.last,100)
