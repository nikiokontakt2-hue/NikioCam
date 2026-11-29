import time
import unittest
import numpy as np
from virtual_camera import VirtualCameraBridge


class FakeCamera:
    device = "Test camera"

    def __init__(self):
        self.frames = []
        self.closed = False

    def send(self, frame):
        self.frames.append(frame.copy())

    def close(self):
        self.closed = True


class FakePlane(bytearray):
    def __init__(self, width, height, value):
        self.line_size = width + 4
        super().__init__([value] * (self.line_size * height))


class FakeFrame:
    width = 4
    height = 4

    def reformat(self, width, height, format):
        self.planes = [FakePlane(width, height, 50),
                       FakePlane(width//2, height//2, 100),
                       FakePlane(width//2, height//2, 150)]
        return self


class VirtualCameraTests(unittest.TestCase):
    def test_padded_planes_and_bars(self):
        bridge = VirtualCameraBridge("obs", (8, 4, 60))
        try:
            data = bridge._pack(FakeFrame())
            self.assertEqual(data.size, 48)
            self.assertEqual(data[:8].tolist(), [16,16,50,50,50,50,16,16])
            self.assertEqual(data[32:36].tolist(), [128,100,100,128])
            self.assertEqual(data[40:44].tolist(), [128,150,150,128])
            self.assertIs(data, bridge._pack(FakeFrame()))
            self.assertIsNone(bridge._shm)
        finally:
            bridge.close()

    def test_backend_lifecycle(self):
        cam = FakeCamera()
        bridge = VirtualCameraBridge("obs", (8, 4, 60), lambda *a: cam)
        try:
            bridge.submit_frame(FakeFrame())
            deadline = time.monotonic() + 2
            while not cam.frames and time.monotonic() < deadline:
                time.sleep(0.01)
            self.assertEqual(len(cam.frames), 1)
            bridge.reset()
            deadline = time.monotonic() + 2
            while not cam.closed and time.monotonic() < deadline:
                time.sleep(0.01)
            self.assertTrue(cam.closed)
            self.assertIsNone(bridge._shm)
        finally:
            self.assertTrue(bridge.close())

    def test_missing_driver_isolated(self):
        calls = []
        def fail(*args):
            calls.append(args)
            raise RuntimeError("Driver missing")
        bridge = VirtualCameraBridge("obs", (8, 4, 60), fail, clock=lambda: 1)
        try:
            bridge._publish_frame(FakeFrame())
            bridge._publish_frame(FakeFrame())
            self.assertEqual(len(calls), 1)
            self.assertEqual(bridge.snapshot_stats().frames_published, 0)
            self.assertIn("Nie znaleziono sterownika", bridge.snapshot_stats().last_error)
        finally:
            bridge.close()

    def test_geometry_change_reuses_canvas_and_clears_bars(self):
        bridge = VirtualCameraBridge("obs", (8, 4, 60))
        try:
            wide = FakeFrame()
            wide.width = 8
            data = bridge._pack(wide)
            self.assertEqual(data[:8].tolist(), [50]*8)
            self.assertIs(data, bridge._pack(FakeFrame()))
            self.assertEqual(data[:8].tolist(), [16,16,50,50,50,50,16,16])
        finally:
            bridge.close()
