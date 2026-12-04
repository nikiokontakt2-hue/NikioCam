import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from link_test_fixture import real_link, reparse_file


class LinkFixtureTests(unittest.TestCase):
    def test_reparse_metadata_scoped_and_restored(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            path, other = root / 'fixture', root / 'other'
            path.write_bytes(b'original')
            other.touch()
            with reparse_file(path):
                self.assertEqual(path.lstat().st_file_attributes & 0x400, 0x400)
                self.assertFalse(getattr(other.lstat(), 'st_file_attributes', 0) & 0x400)
            self.assertFalse(getattr(path.lstat(), 'st_file_attributes', 0) & 0x400)
            self.assertEqual(path.read_bytes(), b'original')

    def test_missing_privilege_is_reported_as_skip(self):
        exc = OSError('fixture')
        exc.winerror = 1314
        from unittest.mock import Mock
        path = Mock()
        path.symlink_to.side_effect = exc
        with patch('link_test_fixture.os.name', 'nt'):
            with self.assertRaises(unittest.SkipTest):
                real_link(self, path, 'fixture')

    def test_unexpected_error_is_not_swallowed(self):
        from unittest.mock import Mock
        path = Mock()
        path.symlink_to.side_effect = OSError('unexpected')
        with self.assertRaises(OSError):
            real_link(self, path, 'fixture')
