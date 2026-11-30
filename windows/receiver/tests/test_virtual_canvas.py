import unittest
from types import SimpleNamespace
from virtual_canvas import pack_canvas


class Plane(bytearray):
    def __init__(self, w, h, value):
        self.line_size = w + 4
        # A valid plane need not expose padding after the last visible row.
        super().__init__([value] * ((h - 1) * self.line_size + w))


class Frame:
    def __init__(self, w, h):
        self.width, self.height = w, h

    def reformat(self, width, height, format):
        return SimpleNamespace(planes=[Plane(width, height, 50),
                                       Plane(width//2, height//2, 100),
                                       Plane(width//2, height//2, 150)])


class CanvasTests(unittest.TestCase):
    def test_landscape_bars_and_reuse(self):
        a, g = pack_canvas(Frame(4, 4), 8, 4, None, None)
        self.assertEqual(a[:8].tolist(), [16,16,50,50,50,50,16,16])
        self.assertEqual(a[32:36].tolist(), [128,100,100,128])
        self.assertEqual(a[40:44].tolist(), [128,150,150,128])
        b, g = pack_canvas(Frame(8, 4), 8, 4, a, g)
        self.assertIs(a, b)
        self.assertEqual(b[:8].tolist(), [50]*8)
        b, g = pack_canvas(Frame(4, 4), 8, 4, b, g)
        self.assertEqual(b[:8].tolist(), [16,16,50,50,50,50,16,16])

    def test_portrait_canvas_and_rotation(self):
        a, g = pack_canvas(Frame(4, 8), 4, 8, None, None)
        self.assertEqual(a[:32].tolist(), [50]*32)
        b, g = pack_canvas(Frame(4, 4), 4, 8, a, g)
        self.assertIs(a, b)
        self.assertEqual(b[:32].tolist(), [16]*8 + [50]*16 + [16]*8)
        self.assertEqual(b[32:40].tolist(), [128]*2 + [100]*4 + [128]*2)

    def test_missing_plane_does_not_modify_canvas(self):
        a, g = pack_canvas(Frame(8, 4), 8, 4, None, None)
        old = a.copy()
        f = Frame(4, 4)
        f.reformat = lambda **kw: SimpleNamespace(planes=[Plane(4,4,50), Plane(2,2,100)])
        with self.assertRaises(ValueError):
            pack_canvas(f, 8, 4, a, g)
        self.assertEqual(a.tolist(), old.tolist())

    def test_short_last_plane_does_not_modify_canvas(self):
        a, g = pack_canvas(Frame(8, 4), 8, 4, None, None)
        old = a.copy()
        f = Frame(4, 4)
        def bad(**kw):
            p = Plane(2,2,150)
            p.pop()
            return SimpleNamespace(planes=[Plane(4,4,50), Plane(2,2,100), p])
        f.reformat = bad
        with self.assertRaises(ValueError):
            pack_canvas(f, 8, 4, a, g)
        self.assertEqual(a.tolist(), old.tolist())

    def test_invalid_stride(self):
        f = Frame(4,4)
        def bad(**kw):
            p = Plane(4,4,50)
            p.line_size = 3
            return SimpleNamespace(planes=[p, Plane(2,2,100), Plane(2,2,150)])
        f.reformat = bad
        with self.assertRaises(ValueError):
            pack_canvas(f, 4, 4, None, None)
