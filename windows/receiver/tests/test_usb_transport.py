import sys
from pathlib import Path
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from usb_transport import prepare_usb


class UsbTransportTests(unittest.TestCase):
    def test_create_forward(self):
        run = Mock(side_effect=["serial", "", "18554"])
        self.assertEqual(prepare_usb(run), "serial")
        run.assert_called_with("-s", "serial", "forward", "--no-rebind", "tcp:18554", "tcp:8554")

    def test_reuse_forward(self):
        run = Mock(side_effect=["serial", "serial tcp:18554 tcp:8554"])
        self.assertEqual(prepare_usb(run), "serial")
        self.assertEqual(run.call_count, 2)

    def test_conflict_does_not_rebind(self):
        run = Mock(side_effect=["serial", "other tcp:18554 tcp:9999"])
        with self.assertRaises(RuntimeError):
            prepare_usb(run)
        self.assertEqual(run.call_count, 2)

    def test_missing_device(self):
        run = Mock(return_value="unknown")
        with self.assertRaises(RuntimeError):
            prepare_usb(run)
        self.assertEqual(run.call_count, 1)
