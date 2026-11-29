import sys
from pathlib import Path
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from usb_transport import prepare_usb, phone_command, PHONE_PACKAGE, PHONE_ACTIVITY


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

    def test_reconnect_keeps_same_device(self):
        run = Mock(return_value="other")
        with self.assertRaisesRegex(RuntimeError, "poprzedni telefon"):
            prepare_usb(run, expected_serial="serial")
        run.assert_called_once_with("-s", "serial", "get-serialno")

    def test_reconnect_reuses_original_device(self):
        run = Mock(side_effect=["serial", "serial tcp:18554 tcp:8554"])
        self.assertEqual(prepare_usb(run, expected_serial="serial"), "serial")

    def test_missing_device(self):
        run = Mock(return_value="unknown")
        with self.assertRaises(RuntimeError):
            prepare_usb(run)
        self.assertEqual(run.call_count, 1)


class PhoneCommandTests(unittest.TestCase):
    def test_start(self):
        run = Mock(return_value="Broadcast completed: result=10")
        self.assertIn("przyjął START", phone_command("start", run))
        run.assert_called_once_with("-d", "shell", "am", "broadcast", "--receiver-foreground", "-a", PHONE_PACKAGE + ".USB_START", "-p", PHONE_PACKAGE)

    def test_stop(self):
        run = Mock(return_value="Broadcast completed: result=11")
        self.assertIn("przyjął STOP", phone_command("stop", run))

    def test_not_ready(self):
        for code, expected in [(0, "Brak odpowiedzi"), (12, "Włącz sterowanie"), (13, "Odblokuj"), (14, "niegotowy"), (15, "powiadomienia")]:
            self.assertIn(expected, phone_command("start", Mock(return_value=f"Broadcast completed: result={code}")))

    def test_open(self):
        run = Mock(return_value="Status: ok")
        self.assertIn("otwarcia", phone_command("open", run))
        run.assert_called_once_with("-d", "shell", "am", "start", "-W", "-f", "0x20000000", "-n", PHONE_ACTIVITY)

    def test_no_unknown_command(self):
        run = Mock()
        with self.assertRaises(ValueError):
            phone_command("reboot", run)
        run.assert_not_called()

    def test_phone_status(self):
        for code, expected in [(16, "koduje"), (17, "uruchamia"), (18, "zatrzymana")]:
            run = Mock(return_value=f"Broadcast completed: result={code}")
            self.assertIn(expected, phone_command("status", run))
            run.assert_called_once_with("-d", "shell", "am", "broadcast", "--receiver-foreground", "-a", PHONE_PACKAGE + ".USB_STATUS", "-p", PHONE_PACKAGE)

    def test_remote_control_pins_session_device(self):
        run = Mock(return_value="Broadcast completed: result=11")
        self.assertIn("przyjął STOP", phone_command("stop", run, expected_serial="serial"))
        run.assert_called_once_with("-s", "serial", "shell", "am", "broadcast", "--receiver-foreground", "-a", PHONE_PACKAGE + ".USB_STOP", "-p", PHONE_PACKAGE)
