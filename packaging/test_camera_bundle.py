import json
from pathlib import Path
import struct
import tempfile
import unittest
from camera_bundle import BINARIES, SOURCE, source_key, publish, verify


def image(dll):
    b = bytearray(256)
    b[:2] = b'MZ'
    struct.pack_into('<I', b, 60, 64)
    b[64:68] = b'PE\0\0'
    struct.pack_into('<H', b, 68, 0x8664)
    struct.pack_into('<H', b, 86, 2 | (0x2000 if dll else 0))
    struct.pack_into('<H', b, 88, 0x20b)
    return b


class BundleTest(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = Path(t.name)
        self.src = self.root / 'src'; self.src.mkdir()
        for name in SOURCE:
            (self.src / name).write_bytes(name.encode())
        self.key = source_key(self.src)
        self.stage = self.root / 'stage'; self.stage.mkdir()
        self.cache = self.root / 'cache'
        for name in BINARIES:
            (self.stage / name).write_bytes(image(name.endswith('.dll')))

    def test_roundtrip_and_reuse(self):
        d = publish(self.cache, self.stage, self.key)
        self.assertEqual(verify(d, self.key)['key'], self.key)
        self.assertEqual(publish(self.cache, self.stage, self.key), d)

    def test_source_change(self):
        (self.src / SOURCE[0]).write_bytes(b'changed')
        self.assertNotEqual(source_key(self.src), self.key)

    def test_tamper(self):
        d = publish(self.cache, self.stage, self.key)
        p = d / BINARIES[0]; p.write_bytes(p.read_bytes() + b'x')
        with self.assertRaises(ValueError): verify(d, self.key)
        with self.assertRaises(ValueError): publish(self.cache, self.stage, self.key)

    def test_wrong_architecture(self):
        p = self.stage / BINARIES[0]; b = image(True)
        struct.pack_into('<H', b, 68, 0x14c); p.write_bytes(b)
        with self.assertRaises(ValueError): publish(self.cache, self.stage, self.key)

    def test_wrong_kind(self):
        (self.stage / BINARIES[0]).write_bytes(image(False))
        with self.assertRaises(ValueError): publish(self.cache, self.stage, self.key)

    def test_wrong_receipt(self):
        d = publish(self.cache, self.stage, self.key)
        p = d / 'receipt.json'; v = json.loads(p.read_bytes()); v['key'] = 'a'*64
        p.write_text(json.dumps(v))
        with self.assertRaises(ValueError): verify(d, self.key)

    def test_bad_key(self):
        with self.assertRaises(ValueError): publish(self.cache, self.stage, '../bad')

    def test_missing_binary(self):
        (self.stage / BINARIES[1]).unlink()
        with self.assertRaises(OSError): publish(self.cache, self.stage, self.key)


if __name__ == '__main__':
    unittest.main()
