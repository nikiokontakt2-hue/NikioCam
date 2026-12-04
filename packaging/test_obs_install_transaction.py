import hashlib
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from obs_install_transaction import migrate_legacy, replace

FILES = ('bin/64bit/camdroid-audio.dll', 'data/locale/en-US.ini')


def plugin(path, data):
    for rel in FILES:
        p = path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)


def inventory(path):
    if not path.is_dir() or path.is_symlink():
        raise ValueError('invalid directory')
    result = {}
    for p in path.rglob('*'):
        if p.is_symlink():
            raise ValueError('link')
        if p.is_file():
            result[p.relative_to(path).as_posix()] = hashlib.sha256(p.read_bytes()).hexdigest()
    if set(result) != set(FILES):
        raise ValueError('unexpected inventory')
    return result


class TransactionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.target = self.root / 'plugins/camdroid-audio'
        self.legacy = self.root / 'plugins/wifi-cam-obs-audio'
        self.backup = self.root / 'nikio-plugin-previous'
        self.stage = self.root / 'nikio-plugin-stage'
        self.source = self.root / 'source'
        plugin(self.source, b'new')
        plugin(self.target, b'current')
        plugin(self.backup, b'previous')
        self.current = inventory(self.target)
        self.previous = inventory(self.backup)

    def install(self, idle=lambda: True, move=os.rename):
        return replace(self.root, self.target, self.backup, self.stage, self.source,
                       inventory, FILES, idle, move)

    def test_keep_all_versions(self):
        self.assertEqual(self.install(), 'installed')
        self.assertEqual(inventory(self.target), inventory(self.source))
        self.assertEqual(inventory(self.backup), self.current)
        archive, = self.root.glob('nikio-plugin-archive-*')
        self.assertEqual(inventory(archive), self.previous)
        self.assertFalse(self.stage.exists())

    def test_busy_before(self):
        self.assertEqual(self.install(idle=lambda: False), 'deferred')
        self.assertEqual(inventory(self.target), self.current)
        self.assertEqual(inventory(self.backup), self.previous)

    def test_copy_failure_keeps_installations(self):
        with patch('obs_install_transaction.shutil.copyfile', side_effect=OSError('disk')):
            with self.assertRaises(OSError): self.install()
        self.assertEqual(inventory(self.target), self.current)
        self.assertEqual(inventory(self.backup), self.previous)
        self.assertFalse(self.stage.exists())

    def test_all_rename_failures_preserve_bytes(self):
        for after in (False, True):
            for index in (1, 2, 3, 4):
                with self.subTest(after=after, index=index), tempfile.TemporaryDirectory() as folder:
                    root = Path(folder)
                    target, backup, stage, source = (root / n for n in ('target', 'backup', 'stage', 'source'))
                    for p, data in ((target, b'current'), (backup, b'previous'), (source, b'new')):
                        plugin(p, data)
                    counter = 0
                    def move(src, dest):
                        nonlocal counter
                        counter += 1
                        if counter == index and not after:
                            raise OSError('before rename')
                        os.rename(src, dest)
                        if counter == index and after:
                            raise OSError('after rename')
                    with self.assertRaises(OSError):
                        replace(root, target, backup, stage, source, inventory, FILES, lambda: True, move)
                    dirs = [target, backup, stage, source, *root.glob('nikio-plugin-archive-*')]
                    surviving = {inventory(p)[FILES[0]] for p in dirs if p.exists()}
                    for data in (b'current', b'previous', b'new'):
                        self.assertIn(hashlib.sha256(data).hexdigest(), surviving)

    def test_late_busy_keeps_recoverable_stage(self):
        calls = iter((True, True, True, True, False, False))
        with self.assertRaises(RuntimeError): self.install(idle=lambda: next(calls))
        self.assertFalse(self.target.exists())
        self.assertEqual(inventory(self.backup), self.current)
        self.assertEqual(inventory(self.stage), inventory(self.source))
        archive, = self.root.glob('nikio-plugin-archive-*')
        self.assertEqual(inventory(archive), self.previous)

    def test_existing_stage_never_deleted(self):
        self.stage.mkdir()
        (self.stage / 'unknown').write_text('preserve')
        with self.assertRaises(ValueError): self.install()
        self.assertEqual((self.stage / 'unknown').read_text(), 'preserve')

    def test_identical_no_rotation(self):
        plugin(self.target, b'new')
        self.assertEqual(self.install(idle=lambda: False), 'unchanged')
        self.assertEqual(inventory(self.backup), self.previous)

    def test_migration_known_layout(self):
        self.target.rename(self.legacy)
        self.backup.rename(self.root / 'old-archive')
        self.assertEqual(migrate_legacy(self.root, inventory, lambda: True), 'migrated')
        self.assertEqual(inventory(self.target), self.current)
        self.assertFalse(self.legacy.exists())
        self.assertEqual(migrate_legacy(self.root, inventory, lambda: True), 'unchanged')

    def test_migration_conflict(self):
        plugin(self.legacy, b'legacy')
        with self.assertRaises(ValueError): migrate_legacy(self.root, inventory, lambda: True)
        self.assertEqual(inventory(self.target), self.current)
        self.assertTrue(self.legacy.exists())

    def test_migration_unknown_layout(self):
        self.target.rename(self.legacy)
        self.backup.rename(self.root / 'old-archive')
        (self.legacy / 'unknown').touch()
        with self.assertRaises(ValueError): migrate_legacy(self.root, inventory, lambda: True)
        self.assertTrue((self.legacy / 'unknown').exists())
        self.assertFalse(self.target.exists())

    def test_migration_busy(self):
        self.target.rename(self.legacy)
        self.backup.rename(self.root / 'old-archive')
        self.assertEqual(migrate_legacy(self.root, inventory, lambda: False), 'deferred')
        self.assertTrue(self.legacy.exists())
        self.assertFalse(self.target.exists())

    def test_migration_lost_response(self):
        self.target.rename(self.legacy)
        self.backup.rename(self.root / 'old-archive')
        def move(src, dest):
            os.rename(src, dest)
            raise OSError('lost response')
        with self.assertRaises(OSError): migrate_legacy(self.root, inventory, lambda: True, move)
        self.assertEqual(inventory(self.target), self.current)
        self.assertEqual(migrate_legacy(self.root, inventory, lambda: True), 'unchanged')
