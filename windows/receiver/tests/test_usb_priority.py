import subprocess
import sys
import threading
import time
import unittest
from usb_priority import PassiveCancelled, passive_read


class PassiveReadTests(unittest.TestCase):
    def test_completed(self):
        result = passive_read([sys.executable, "-c", "print('ready')"], threading.Event())
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.strip(), "ready")

    def test_pre_cancelled(self):
        cancel = threading.Event()
        cancel.set()
        with self.assertRaises(PassiveCancelled):
            passive_read(["no-such-program"], cancel)

    def test_cancel_during_wait(self):
        cancel = threading.Event()
        timer = threading.Timer(.2, cancel.set)
        timer.start()
        before = time.monotonic()
        try:
            with self.assertRaises(PassiveCancelled):
                passive_read([sys.executable, "-c", "import time; time.sleep(10)"], cancel)
            self.assertLess(time.monotonic()-before, 3)
        finally:
            timer.cancel()
            timer.join()

    def test_timeout(self):
        with self.assertRaises(subprocess.TimeoutExpired):
            passive_read([sys.executable, "-c", "import time; time.sleep(10)"], threading.Event(), timeout=.2)

    def test_error_exit_preserved(self):
        result = passive_read([sys.executable, "-c", "import sys; sys.exit(7)"], threading.Event())
        self.assertEqual(result.returncode, 7)
