import unittest
from ui_policy import preview_bounds, connection_state, display_address, clean_address, MIN_WIDTH, MIN_HEIGHT, SIDEBAR
from messages_pl import usb_error, camera_error, transport_error


class UiPolicyTests(unittest.TestCase):
    def test_layout(self):
        self.assertEqual(preview_bounds(1280, 720, True), (432, 0, 848, 720))
        self.assertEqual(preview_bounds(1280, 720, False), (0, 0, 1280, 720))
        self.assertGreater(MIN_WIDTH, SIDEBAR)
        self.assertGreaterEqual(MIN_HEIGHT, 540)

    def test_state(self):
        self.assertEqual(connection_state(False, False, False, None)[0], "ROZŁĄCZONO")
        self.assertEqual(connection_state(True, False, False, None)[1], "warning")
        self.assertEqual(connection_state(True, False, False, 0.2)[1], "success")
        self.assertEqual(connection_state(True, False, False, 2)[1], "warning")
        self.assertEqual(connection_state(True, True, False, 0.2)[0], "ROZŁĄCZANIE")
        self.assertEqual(connection_state(True, True, True, 0.2)[0], "ZAMYKANIE")

    def test_credentials(self):
        self.assertEqual(display_address("rtsp://user:secret@host:8554/"), "rtsp://***@host:8554/")
        self.assertNotIn("secret", display_address("user:secret@host"))
        self.assertEqual(display_address("rtsp://host/"), "rtsp://host/")

    def test_address_limit(self):
        self.assertEqual(clean_address("abc\n\r\t\x7f"), "abc")
        self.assertEqual(len(clean_address("x" * 3000)), 2048)

    def test_polish_errors(self):
        self.assertIn("Zezwól", usb_error("device SERIAL unauthorized"))
        self.assertNotIn("SERIAL", usb_error("device SERIAL unauthorized"))
        self.assertIn("sterownika", camera_error("driver not found"))
        self.assertIn("zajęta", camera_error("already in use"))
        self.assertIn("CPU", transport_error("unknown", "gpu_setup"))
        self.assertNotIn("secret", transport_error("rtsp://user:secret@host", "transport"))
