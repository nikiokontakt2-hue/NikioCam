from link_test_fixture import real_link, reparse_file
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
from obs_deploy import FILES, inventory, replace_plugin, recover


def plugin(path, data):
    for rel in FILES:
        p = path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)


class ObsDeployTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / 'plugins').mkdir()
        self.target = self.root / 'plugins/camdroid-audio'
        self.source = self.root / 'source'
        self.backup = self.root / 'nikio-plugin-previous'
        plugin(self.source, b'new')
        plugin(self.target, b'old')

    def test_replace(self):
        old = inventory(self.target)
        self.assertEqual(replace_plugin(self.root, self.source, lambda: True), 'installed')
        self.assertEqual(inventory(self.target), inventory(self.source))
        self.assertEqual(inventory(self.backup), old)
        self.assertEqual(replace_plugin(self.root, self.source, lambda: False), 'unchanged')

    def test_busy(self):
        old = inventory(self.target)
        self.assertEqual(replace_plugin(self.root, self.source, lambda: False), 'deferred')
        self.assertEqual(inventory(self.target), old)
        self.assertFalse(self.backup.exists())

    def test_late_busy(self):
        old = inventory(self.target)
        with self.assertRaises(RuntimeError):
            replace_plugin(self.root, self.source, Mock(side_effect=[True, True, False]))
        self.assertEqual(inventory(self.target), old)
        self.assertFalse(self.backup.exists())

    def test_failed_rename(self):
        old = inventory(self.target)
        def move(src, dest):
            if src.name == 'nikio-plugin-stage':
                raise OSError('injected')
            os.rename(src, dest)
        with self.assertRaises(OSError):
            replace_plugin(self.root, self.source, lambda: True, move)
        self.assertEqual(inventory(self.target), old)

    def test_unknown_files(self):
        (self.target / 'other').touch()
        with self.assertRaises(ValueError):
            replace_plugin(self.root, self.source, lambda: True)
        self.assertTrue((self.target / 'other').exists())

    def test_legacy(self):
        (self.root / 'plugins/wifi-cam-obs-audio').mkdir()
        with self.assertRaises(ValueError):
            replace_plugin(self.root, self.source, lambda: True)

    def test_recover(self):
        old = inventory(self.target)
        self.target.rename(self.backup)
        self.assertEqual(recover(self.root, lambda: False), 'deferred')
        self.assertEqual(recover(self.root, lambda: True), 'restored')
        self.assertEqual(inventory(self.target), old)

    def test_interrupted(self):
        (self.root / 'nikio-plugin-stage').mkdir()
        with self.assertRaises(ValueError):
            replace_plugin(self.root, self.source, lambda: True)

    def test_link(self):
        p = self.source / FILES[0]
        p.unlink()
        real_link(self, p, self.target / FILES[0])
        with self.assertRaises(ValueError):
            replace_plugin(self.root, self.source, lambda: True)

    def test_windows_reparse_refused(self):
        old = inventory(self.target)
        with reparse_file(self.source / FILES[0]):
            with self.assertRaisesRegex(ValueError, 'Link or reparse point refused'):
                replace_plugin(self.root, self.source, lambda: True)
        self.assertEqual(inventory(self.target), old)
        self.assertFalse(self.backup.exists())
