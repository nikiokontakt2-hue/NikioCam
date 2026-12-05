from link_test_fixture import real_link, reparse_file
import os
import tempfile
import unittest
from pathlib import Path
from host_transaction import fingerprint, publish, recover, rollback, JOURNAL


def runtime(path, value):
    path.mkdir(parents=True, exist_ok=True)
    (path / 'NikioCam.exe').write_bytes(value)
    (path / 'runtime.dll').write_bytes(value + b'lib')


class HostTransactionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / 'dist'
        self.root.mkdir()
        self.current = self.root / 'NikioCam'
        self.previous = self.root / 'NikioCam.previous'
        self.pending = self.root / 'NikioCam.pending'
        self.candidate = self.root.parent / 'build' / 'NikioCam'
        runtime(self.current, b'current')
        runtime(self.previous, b'previous')
        runtime(self.candidate, b'candidate')
        self.old = fingerprint(self.current)
        self.older = fingerprint(self.previous)
        self.new = fingerprint(self.candidate)
        self.settings = self.root.parent / '.camdroid_receiver.json'
        self.settings.write_text('keep settings')

    def assert_published(self):
        self.assertEqual(fingerprint(self.current), self.new)
        self.assertEqual(fingerprint(self.previous), self.old)
        archive, = self.root.glob('NikioCam.archive-*')
        self.assertEqual(fingerprint(archive), self.older)
        self.assertFalse((self.root / JOURNAL).exists())
        self.assertEqual(self.settings.read_text(), 'keep settings')

    def test_inventory_unavailable_is_error_not_busy(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        from host_transaction import idle
        with patch('host_transaction.subprocess.run', return_value=SimpleNamespace(returncode=1, stdout='')):
            with self.assertRaises(ValueError): idle()
        with patch('host_transaction.subprocess.run', return_value=SimpleNamespace(returncode=0, stdout='broken')):
            with self.assertRaises(ValueError): idle()
        self.assertEqual(fingerprint(self.current), self.old)

    def test_publish_with_obs_open(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        from host_transaction import idle
        output = '"obs64.exe","123","Console","1","123 K"\r\n'
        with patch('host_transaction.subprocess.run', return_value=SimpleNamespace(returncode=0, stdout=output)):
            self.assertEqual(publish(self.root, self.candidate, idle), 'published')
        self.assert_published()

    def test_receiver_running_with_obs_defers(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        from host_transaction import idle
        output = '"obs64.exe","123","Console","1","123 K"\r\n"NikioCam.exe","456","Console","1","123 K"\r\n'
        with patch('host_transaction.subprocess.run', return_value=SimpleNamespace(returncode=0, stdout=output)):
            self.assertEqual(publish(self.root, self.candidate, idle), 'deferred')
        self.assertEqual(fingerprint(self.current), self.old)
        self.assertTrue(self.candidate.exists())

    def test_publish(self):
        self.assertEqual(publish(self.root, self.candidate, lambda: True), 'published')
        self.assert_published()

    def test_busy_before(self):
        self.assertEqual(publish(self.root, self.candidate, lambda: False), 'deferred')
        self.assertEqual(fingerprint(self.current), self.old)
        self.assertTrue(self.candidate.exists())

    def test_all_publication_rename_interruptions(self):
        for after in (False, True):
            for index in (1, 2, 3, 4):
                with self.subTest(after=after, index=index), tempfile.TemporaryDirectory() as folder:
                    root = Path(folder) / 'dist'; root.mkdir()
                    candidate = root.parent / 'candidate'
                    current = root / 'NikioCam'; previous = root / 'NikioCam.previous'
                    for p, value in ((current, b'current'), (previous, b'previous'), (candidate, b'candidate')):
                        runtime(p, value)
                    expected = {fingerprint(p) for p in (current, previous, candidate)}
                    count = 0
                    def move(src, dest):
                        nonlocal count
                        count += 1
                        if count == index and not after:
                            raise OSError('before rename')
                        os.rename(src, dest)
                        if count == index and after:
                            raise OSError('after rename')
                    with self.assertRaises(OSError):
                        publish(root, candidate, lambda: True, move)
                    recover(root, lambda: True)
                    self.assertTrue(current.exists())
                    surviving = {fingerprint(p) for p in [candidate, *root.iterdir()] if p.is_dir()}
                    self.assertEqual(surviving, expected)
                    self.assertFalse((root / JOURNAL).exists())

    def test_deferred_mid_publish(self):
        calls = iter((True, True, False))
        self.assertEqual(publish(self.root, self.candidate, lambda: next(calls)), 'deferred')
        self.assertTrue((self.root / JOURNAL).exists())
        self.assertEqual(recover(self.root, lambda: True), 'published')
        self.assert_published()

    def test_rollback(self):
        self.assertEqual(rollback(self.root, lambda: True), 'restored')
        self.assertEqual(fingerprint(self.current), self.older)
        self.assertEqual(fingerprint(self.previous), self.old)
        self.assertFalse((self.root / JOURNAL).exists())

    def test_rollback_interruptions(self):
        for index in (1, 2, 3):
            with self.subTest(index=index):
                count = 0
                def move(src, dest):
                    nonlocal count
                    count += 1
                    os.rename(src, dest)
                    if count == index:
                        raise OSError('lost response')
                with self.assertRaises(OSError): rollback(self.root, lambda: True, move)
                self.assertEqual(recover(self.root, lambda: True), 'restored')
                self.assertEqual(fingerprint(self.current), self.older)
                self.assertEqual(rollback(self.root, lambda: True), 'restored')
                self.assertEqual(fingerprint(self.current), self.old)

    def test_tampered_pending(self):
        calls = iter((True, False))
        self.assertEqual(publish(self.root, self.candidate, lambda: next(calls)), 'deferred')
        (self.pending / 'runtime.dll').write_bytes(b'tampered')
        with self.assertRaises(ValueError): recover(self.root, lambda: True)
        self.assertEqual(fingerprint(self.current), self.old)
        self.assertEqual(fingerprint(self.previous), self.older)
        self.assertTrue((self.root / JOURNAL).exists())

    def test_legacy_interrupted(self):
        self.current.rename(self.root / 'CamDroid')
        self.assertEqual(recover(self.root, lambda: True), 'restored')
        self.assertEqual(fingerprint(self.current), self.older)
        self.assertEqual(fingerprint(self.root / 'CamDroid'), self.old)

    def test_fresh_install(self):
        self.current.rename(self.root / 'CamDroid')
        self.previous.rename(self.root / 'legacy-archive')
        self.assertEqual(publish(self.root, self.candidate, lambda: True), 'published')
        self.assertEqual(fingerprint(self.current), self.new)
        self.assertEqual(fingerprint(self.root / 'CamDroid'), self.old)

    def test_symlink_refused(self):
        real_link(self, self.candidate / 'link', self.settings)
        with self.assertRaises(ValueError): publish(self.root, self.candidate, lambda: True)
        self.assertEqual(fingerprint(self.current), self.old)

    def test_invalid_journal(self):
        (self.root / JOURNAL).write_text('{}')
        with self.assertRaises(ValueError): recover(self.root, lambda: True)
        self.assertEqual(fingerprint(self.current), self.old)

    def test_no_rollback_over_pending(self):
        runtime(self.pending, b'pending')
        with self.assertRaises(ValueError): rollback(self.root, lambda: True)
        self.assertEqual(fingerprint(self.current), self.old)

    def test_windows_reparse_refused(self):
        with reparse_file(self.candidate / 'link'):
            with self.assertRaisesRegex(ValueError, 'Unsafe runtime path'):
                publish(self.root, self.candidate, lambda: True)
        self.assertEqual(fingerprint(self.current), self.old)
        self.assertEqual(self.settings.read_text(), 'keep settings')
