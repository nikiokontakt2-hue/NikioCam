from __future__ import annotations

import struct
import unittest
from multiprocessing import shared_memory

from video_bridge import (
    GLOBAL_HEADER_SIZE,
    MAGIC,
    MAX_PAYLOAD,
    PIXEL_FORMAT_I420,
    SHM_NAME,
    SLOT_COUNT,
    SLOT_HEADER_SIZE,
    VERSION,
    ObsVideoBridge,
)

_GLOBAL = struct.Struct("<4sIIIIIIIQQQII")
_SLOT = struct.Struct("<QQQIIIIIIIIQ")


class VideoBridgeTests(unittest.TestCase):
    def test_close_prevents_restart(self):
        bridge = ObsVideoBridge(enabled=True)
        self.assertTrue(bridge.close())
        bridge.submit_frame(object())
        bridge.start()
        self.assertIsNone(bridge._thread)
        self.assertIsNone(bridge._shm)
        self.assertTrue(bridge.close())

    def test_reset_invalidates_cadence(self):
        bridge = ObsVideoBridge(enabled=True)
        try:
            bridge._publish_i420(2, 2, 123, b"\x10" * 4 + b"\x80" * 2)
            generation = bridge._generation
            bridge.reset()
            self.assertGreater(bridge._generation, generation)
            self.assertEqual(bridge.snapshot_stats().publish_fps, 0)
            self.assertEqual(bridge.snapshot_stats().frames_published, 1)
        finally:
            bridge.close()

    def test_reset_clears_latest_sequence_without_reusing_ids(self):
        bridge = ObsVideoBridge(enabled=True)
        try:
            payload = b"\x10" * 4 + b"\x80" * 2
            bridge._publish_i420(2, 2, 123, payload)
            self.assertEqual(_GLOBAL.unpack_from(bridge._shm.buf, 0)[8], 1)
            bridge.reset()
            self.assertEqual(_GLOBAL.unpack_from(bridge._shm.buf, 0)[8], 0)
            bridge._publish_i420(2, 2, 456, payload)
            self.assertEqual(_GLOBAL.unpack_from(bridge._shm.buf, 0)[8], 2)
        finally:
            bridge.close()

    def test_close_invalidates_existing_reader(self):
        bridge = ObsVideoBridge(enabled=True)
        reader = shared_memory.SharedMemory(name=SHM_NAME, create=False)
        try:
            bridge._publish_i420(2, 2, 123, b"\x10" * 4 + b"\x80" * 2)
            self.assertTrue(bridge.close())
            self.assertEqual(_GLOBAL.unpack_from(reader.buf, 0)[8], 0)
        finally:
            reader.close()
            bridge.close()

    def test_shared_memory_roundtrip(self):
        bridge = ObsVideoBridge(enabled=True)
        try:
            width, height = 320, 180
            cw, ch = width // 2, height // 2
            payload = b"\x10" * (width * height) + b"\x80" * (cw * ch * 2)
            bridge._publish_i420(width, height, 123456789, payload)

            shm = shared_memory.SharedMemory(name=SHM_NAME, create=False)
            try:
                g = _GLOBAL.unpack_from(shm.buf, 0)
                self.assertEqual(g[0], MAGIC)
                self.assertEqual(g[1], VERSION)
                self.assertEqual(g[8], 1)
                slot = g[6]
                self.assertLess(slot, SLOT_COUNT)

                off = GLOBAL_HEADER_SIZE + slot * (SLOT_HEADER_SIZE + MAX_PAYLOAD)
                h = _SLOT.unpack_from(shm.buf, off)
                self.assertEqual(h[1], 1)
                self.assertEqual(h[2], 123456789)
                self.assertEqual(h[3:6], (width, height, PIXEL_FORMAT_I420))
                self.assertEqual(h[6], len(payload))
                self.assertEqual(h[0], h[-1])
                self.assertEqual(h[0] & 1, 0)
                payload_off = off + SLOT_HEADER_SIZE
                self.assertEqual(bytes(shm.buf[payload_off : payload_off + len(payload)]), payload)
            finally:
                shm.close()
        finally:
            bridge.close()

    def test_worker_wakes_on_frame_and_closes_idle(self):
        import threading
        from unittest.mock import patch
        bridge = ObsVideoBridge(enabled=True)
        done = threading.Event()
        received = []
        def publish(frame):
            received.append(frame)
            done.set()
        try:
            with patch.object(bridge, "_publish_frame", side_effect=publish):
                bridge.submit_frame("fresh")
                self.assertTrue(done.wait(2))
                bridge.reset()
                self.assertEqual(received, ["fresh"])
                self.assertTrue(bridge.close())
            self.assertIsNone(bridge._thread)
        finally:
            bridge.close()


if __name__ == "__main__":
    unittest.main()
