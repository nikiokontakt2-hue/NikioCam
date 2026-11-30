import struct
import threading
import unittest
from fractions import Fraction
from types import SimpleNamespace
from video_bridge import ObsVideoBridge, GLOBAL_HEADER_SIZE, SLOT_HEADER_SIZE, MAX_PAYLOAD
from virtual_camera import VirtualCameraBridge
from test_virtual_camera import FakeFrame, FakeCamera
from receiver_cleanup import release_session


class Plane(bytearray):
    def __init__(self, width, height, value):
        self.line_size = width + 4
        super().__init__([value] * (self.line_size * height))


def frame_with_bars(w, h):
    y = Plane(w, h, 16)
    cw, ch = (w + 1) // 2, (h + 1) // 2
    if w > h:
        x, top, content_w, content_h = (w - 100) // 2, 0, 100, h
    else:
        x, top, content_w, content_h = 0, (h - 100) // 2, w, 100
    for row in range(top, top + content_h):
        pos = row * y.line_size + x
        y[pos:pos + content_w] = bytes([90]) * content_w
    return SimpleNamespace(width=w, height=h, pts=0, time_base=Fraction(1, 90000),
                           format=SimpleNamespace(name='yuv420p'),
                           planes=[y, Plane(cw, ch, 100), Plane(cw, ch, 150)])


class OutputIntegrationTests(unittest.TestCase):
    def test_real_native_crop_and_zero_pts(self):
        bridge = ObsVideoBridge()
        self.addCleanup(bridge.close)
        for w, h, expected in ((320, 180, (100, 180)), (180, 320, (180, 100))):
            frame = frame_with_bars(w, h)
            for _ in range(3):
                bridge._publish_frame(frame)
            buf = bridge._shm.buf
            slot = struct.unpack_from('<I', buf, 24)[0]
            offset = GLOBAL_HEADER_SIZE + slot * (SLOT_HEADER_SIZE + MAX_PAYLOAD)
            header = struct.unpack_from('<QQQIIIIIIIIQ', buf, offset)
            self.assertEqual(header[2], 0)
            self.assertEqual(header[3:5], expected)
            self.assertEqual(header[10], 1)
            self.assertEqual(header[0], header[-1])
            pixels = expected[0] * expected[1]
            begin = offset + SLOT_HEADER_SIZE
            self.assertEqual(bytes(buf[begin:begin + pixels]), bytes([90]) * pixels)
            self.assertEqual(bytes(buf[begin + pixels:begin + pixels + pixels//4]), bytes([100]) * (pixels//4))

    def test_real_native_bad_plane_does_not_publish_new_slot(self):
        bridge = ObsVideoBridge()
        self.addCleanup(bridge.close)
        frame = frame_with_bars(320, 180)
        bridge._publish_frame(frame)
        previous = struct.unpack_from('<Q', bridge._shm.buf, 32)[0]
        frame.planes[2].clear()
        with self.assertRaises(ValueError):
            bridge._publish_frame(frame)
        self.assertEqual(struct.unpack_from('<Q', bridge._shm.buf, 32)[0], previous)
        self.assertEqual(bridge.snapshot_stats().frames_published, 1)

    def test_virtual_blocked_send_defers_decoder_close(self):
        entered, resume, waiting = threading.Event(), threading.Event(), threading.Event()
        calls, failures = [], []
        class Camera(FakeCamera):
            def send(self, frame):
                entered.set()
                resume.wait(4)
                calls.append('sent')
            def close(self):
                calls.append('driver_closed')
        class Container:
            def close(self):
                calls.append('container_closed')
        bridge = VirtualCameraBridge('obs', (8, 4, 60), lambda *args: Camera())
        self.addCleanup(bridge.close)
        self.addCleanup(resume.set)
        bridge.submit_frame(FakeFrame())
        self.assertTrue(entered.wait(2))
        def cleanup():
            failures.extend(release_session(None, None, bridge, Container(),
                                            on_video_wait=lambda stages: waiting.set()))
        owner = threading.Thread(target=cleanup)
        owner.start()
        try:
            self.assertTrue(waiting.wait(2))
            self.assertEqual(calls, [])
            self.assertTrue(bridge.lifecycle_snapshot()['closed'])
            self.assertFalse(bridge.close(wait=0))
        finally:
            resume.set()
            owner.join(3)
        self.assertFalse(owner.is_alive())
        self.assertEqual(failures, ['video'])
        self.assertEqual(calls, ['sent', 'driver_closed', 'container_closed'])
