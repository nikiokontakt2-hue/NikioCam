import unittest
from unittest.mock import Mock
from usb_setup import prepare_forward, UsbSetupError, valid_serial


class UsbSetupTests(unittest.TestCase):
    def test_initial_selection_and_pin_before_write(self):
        events = []
        def write(*args):
            events.append(args)
        read = Mock(side_effect=["phone", ""])
        self.assertEqual(prepare_forward(read, write, on_serial=events.append), "phone")
        self.assertEqual(events, ["phone", ("-s", "phone", "forward", "--no-rebind", "tcp:18554", "tcp:8554")])
        read.assert_any_call("-d", "get-serialno")

    def test_pinned_reconnect_ignores_other_devices(self):
        read = Mock(side_effect=["phone", "other tcp:19000 tcp:9000\nphone tcp:18554 tcp:8554"])
        write = Mock()
        self.assertEqual(prepare_forward(read, write, expected_serial="phone"), "phone")
        read.assert_any_call("-s", "phone", "get-serialno")
        write.assert_not_called()

    def test_wrong_phone_rejected(self):
        read = Mock(return_value="other")
        write = Mock(); pin = Mock()
        with self.assertRaisesRegex(UsbSetupError, "poprzedni telefon"):
            prepare_forward(read, write, expected_serial="phone", on_serial=pin)
        write.assert_not_called(); pin.assert_not_called()

    def test_pin_survives_forward_failure(self):
        read = Mock(side_effect=["phone", ""])
        pin = Mock()
        with self.assertRaises(OSError):
            prepare_forward(read, Mock(side_effect=OSError), on_serial=pin)
        pin.assert_called_once_with("phone")

    def test_conflicting_or_duplicate_rows(self):
        for rows in ("other tcp:18554 tcp:8554", "phone tcp:18554 tcp:8554\nother tcp:18554 tcp:8554", "phone tcp:18554"):
            with self.subTest(rows=rows):
                write = Mock()
                with self.assertRaises(UsbSetupError):
                    prepare_forward(Mock(side_effect=["phone", rows]), write)
                write.assert_not_called()

    def test_cancel_before_any_adb(self):
        read = Mock(); write = Mock()
        with self.assertRaises(InterruptedError):
            prepare_forward(read, write, check_cancel=Mock(side_effect=InterruptedError))
        read.assert_not_called(); write.assert_not_called()

    def test_cancel_after_forward_list(self):
        read = Mock(side_effect=["phone", ""]); write = Mock(); pin = Mock()
        with self.assertRaises(InterruptedError):
            prepare_forward(read, write, check_cancel=Mock(side_effect=[None,None,None,InterruptedError]), on_serial=pin)
        pin.assert_called_once_with("phone"); write.assert_not_called()

    def test_invalid_identity(self):
        for serial in (None, True, "", "unknown", "a b", "a\nb", "a"*257, "é"):
            self.assertFalse(valid_serial(serial))
        read = Mock(); write = Mock()
        with self.assertRaises(UsbSetupError):
            prepare_forward(read, write, expected_serial="a b")
        read.assert_not_called(); write.assert_not_called()

    def test_forward_list_error_preserves_pin(self):
        pin = Mock(); write = Mock()
        with self.assertRaises(OSError):
            prepare_forward(Mock(side_effect=["phone", OSError]), write, on_serial=pin)
        pin.assert_called_once_with("phone"); write.assert_not_called()
