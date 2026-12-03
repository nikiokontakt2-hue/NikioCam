import hashlib
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
from obs_recovery import Busy, deployment_lock, pending, recover

FILES = ('bin/64bit/camdroid-audio.dll', 'data/locale/en-US.ini')


def plugin(path, data):
    for rel in FILES:
        p = path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)


def inventory(path):
    result = {p.relative_to(path).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
              for p in path.rglob('*') if p.is_file()}
    if set(result) != set(FILES):
        raise ValueError('Invalid fixture')
    return result


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.target = self.root / 'plugins/camdroid-audio'
        self.backup = self.root / 'nikio-plugin-previous'
        self.stage = self.root / 'nikio-plugin-stage'
        plugin(self.target, b'new')
        plugin(self.backup, b'old')
        self.new = inventory(self.target)
        self.old = inventory(self.backup)

    def run_recovery(self, idle=lambda: True, move=os.rename):
        return recover(self.root, self.target, self.backup, self.stage, inventory, FILES, idle, move)

    def assert_restored(self):
        self.assertEqual(inventory(self.target), self.old)
        self.assertEqual(inventory(self.backup), self.new)
        self.assertFalse(pending(self.root))

    def test_swap(self):
        self.assertEqual(self.run_recovery(), 'restored')
        self.assert_restored()

    def test_resume_every_rename(self):
        for fail_at in (1, 2, 3):
            with self.subTest(fail_at=fail_at):
                count = 0
                def move(src, dst):
                    nonlocal count
                    count += 1
                    if count == fail_at:
                        raise OSError('injected')
                    os.rename(src, dst)
                with self.assertRaises(OSError):
                    self.run_recovery(move=move)
                self.assertTrue(pending(self.root))
                self.assertEqual(self.run_recovery(), 'restored')
                self.assert_restored()
                self.assertEqual(self.run_recovery(), 'restored')
                self.assertEqual(inventory(self.target), self.new)

    def test_resume_after_rename_completed(self):
        for fail_at in (1, 2, 3):
            with self.subTest(fail_at=fail_at):
                count = 0
                def move(src, dst):
                    nonlocal count
                    count += 1
                    os.rename(src, dst)
                    if count == fail_at:
                        raise OSError('injected after rename')
                with self.assertRaises(OSError):
                    self.run_recovery(move=move)
                self.assertEqual(self.run_recovery(), 'restored')
                self.assert_restored()
                self.run_recovery()

    def test_busy_before(self):
        self.assertEqual(self.run_recovery(idle=lambda: False), 'deferred')
        self.assertFalse(pending(self.root))
        self.assertEqual(inventory(self.target), self.new)

    def test_busy_mid_swap(self):
        self.assertEqual(self.run_recovery(idle=Mock(side_effect=[True, True, False])), 'deferred')
        self.assertTrue(pending(self.root))
        self.assertEqual(self.run_recovery(), 'restored')
        self.assert_restored()

    def test_tampered_journal(self):
        (self.root / 'nikio-rollback.json').write_text('{}')
        with self.assertRaises(ValueError):
            self.run_recovery()
        self.assertEqual(inventory(self.target), self.new)

    def test_tampered_swap(self):
        self.assertEqual(self.run_recovery(idle=Mock(side_effect=[True, True, False])), 'deferred')
        plugin(self.root / 'nikio-rollback-swap', b'bad')
        with self.assertRaises(ValueError):
            self.run_recovery()
        self.assertEqual(inventory(self.backup), self.old)
        self.assertFalse(self.target.exists())

    def test_legacy_interrupted(self):
        self.target.rename(self.stage)
        self.assertEqual(self.run_recovery(), 'restored')
        self.assertEqual(inventory(self.target), self.old)
        archive, = self.root.glob('nikio-plugin-interrupted-*')
        self.assertEqual(inventory(archive), self.new)
        self.assertFalse(self.stage.exists())

    def test_legacy_partial_stage(self):
        self.stage.mkdir()
        with self.assertRaises(ValueError):
            self.run_recovery()
        self.assertEqual(inventory(self.target), self.new)

    def test_lock(self):
        with deployment_lock(self.root):
            with self.assertRaises(Busy):
                with deployment_lock(self.root):
                    self.fail('unexpected second lock')
        with deployment_lock(self.root):
            pass

    def test_identical(self):
        plugin(self.target, b'old')
        self.assertEqual(self.run_recovery(), 'unchanged')
        self.assertFalse(pending(self.root))
