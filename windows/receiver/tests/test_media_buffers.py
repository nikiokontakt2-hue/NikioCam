import unittest
from media_buffers import copy_plane_region, pcm_bytes


class Plane(bytearray):
    def __init__(self, data, stride):
        super().__init__(data)
        self.line_size = stride


class MediaBufferTests(unittest.TestCase):
    def test_tight_vertical_crop(self):
        dest = bytearray(b"_" * 12)
        self.assertEqual(copy_plane_region(dest, 2, Plane(range(16), 4), 0, 1, 4, 2), 8)
        self.assertEqual(dest, b"__" + bytes(range(4, 12)) + b"__")

    def test_padded_crop(self):
        dest = bytearray(6)
        copy_plane_region(dest, 0, Plane(range(30), 6), 1, 1, 3, 2)
        self.assertEqual(dest, bytes([7, 8, 9, 13, 14, 15]))

    def test_last_row_without_padding(self):
        dest = bytearray(6)
        copy_plane_region(dest, 0, Plane(range(9), 6), 0, 0, 3, 2)
        self.assertEqual(dest, bytes([0, 1, 2, 6, 7, 8]))

    def test_reject_before_write(self):
        for args in ((0, 4, 0, 3, 2), (0, 0, 0, 4, 4), (7, 0, 0, 4, 2), (-1, 0, 0, 2, 2)):
            dest = bytearray(b"_" * 12)
            with self.assertRaises(ValueError):
                copy_plane_region(dest, args[0], Plane(range(12), 6), *args[1:])
            self.assertEqual(dest, b"_" * 12)

    def test_readonly_source_and_memoryview_destination(self):
        dest = bytearray(6)
        copy_plane_region(memoryview(dest), 0, bytes(range(6)), 0, 0, 3, 2)
        self.assertEqual(dest, bytes(range(6)))

    def test_pcm_padding_and_ownership(self):
        source = bytearray(b"abcdefghPAD")
        block = pcm_bytes(source, 8)
        source[0] = 0
        self.assertEqual(block, b"abcdefgh")
        self.assertIsInstance(block, bytes)

    def test_pcm_bad_size(self):
        for size in (-1, 5):
            with self.assertRaises(ValueError): pcm_bytes(b"abcd", size)
        self.assertEqual(pcm_bytes(b"abcd", 0), b"")

    def test_1080p_padded_plane_matches_reference(self):
        w, h, stride = 1920, 1080, 2048
        plane = Plane(bytes(range(256)) * (stride * h // 256), stride)
        dest = bytearray(w * h)
        copy_plane_region(dest, 0, plane, 0, 0, w, h)
        self.assertEqual(dest, b"".join(plane[i*stride:i*stride+w] for i in range(h)))
