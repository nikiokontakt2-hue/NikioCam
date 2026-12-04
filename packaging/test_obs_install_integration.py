"""Exercise the real inventory, CLI, transaction and recovery together."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from obs_deploy import FILES, inventory, main, recover, replace_plugin


def plugin(path, data):
    for rel in FILES:
        p = path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)


class IntegrationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / 'plugins').mkdir()
        self.target = self.root / 'plugins/camdroid-audio'
        self.legacy = self.root / 'plugins/wifi-cam-obs-audio'
        self.backup = self.root / 'nikio-plugin-previous'
        self.stage = self.root / 'nikio-plugin-stage'
        self.source = self.root / 'source'
        plugin(self.source, b'new')

    def cli(self, *args):
        with patch('sys.argv', ['obs_deploy.py', str(self.root), str(self.source), *args]), patch('obs_deploy.obs_idle', return_value=True):
            return main()

    def test_explicit_migration_and_rollback(self):
        plugin(self.legacy, b'old')
        old = inventory(self.legacy)
        self.assertEqual(self.cli(), 1)
        self.assertEqual(inventory(self.legacy), old)
        self.assertEqual(self.cli('--migrate-legacy'), 0)
        self.assertFalse(self.legacy.exists())
        self.assertEqual(inventory(self.target), inventory(self.source))
        self.assertEqual(inventory(self.backup), old)
        self.assertEqual(recover(self.root, lambda: True), 'restored')
        self.assertEqual(inventory(self.target), old)

    def test_conflicting_installations(self):
        plugin(self.legacy, b'old')
        plugin(self.target, b'current')
        before = inventory(self.target), inventory(self.legacy)
        self.assertEqual(self.cli('--migrate-legacy'), 1)
        self.assertEqual((inventory(self.target), inventory(self.legacy)), before)

    def test_unknown_empty_directory(self):
        plugin(self.legacy, b'old')
        (self.legacy / 'unknown').mkdir()
        self.assertEqual(self.cli('--migrate-legacy'), 1)
        self.assertTrue((self.legacy / 'unknown').is_dir())
        self.assertFalse(self.target.exists())

    def test_interrupted_install_then_recovery(self):
        plugin(self.target, b'current')
        plugin(self.backup, b'previous')
        before, previous = inventory(self.target), inventory(self.backup)
        calls = iter((True, True, True, True, False, False))
        with self.assertRaises(RuntimeError):
            replace_plugin(self.root, self.source, lambda: next(calls))
        self.assertEqual(recover(self.root, lambda: True), 'restored')
        self.assertEqual(inventory(self.target), before)
        archive, = self.root.glob('nikio-plugin-archive-*')
        self.assertEqual(inventory(archive), previous)
        interrupted, = self.root.glob('nikio-plugin-interrupted-*')
        self.assertEqual(inventory(interrupted), inventory(self.source))
        self.assertFalse(self.stage.exists())

    def test_fresh_stage_abort_and_retry(self):
        plugin(self.stage, b'candidate')
        expected = inventory(self.stage)
        self.assertEqual(recover(self.root, lambda: True), 'aborted')
        self.assertFalse(self.target.exists())
        interrupted, = self.root.glob('nikio-plugin-interrupted-*')
        self.assertEqual(inventory(interrupted), expected)
        self.assertEqual(self.cli(), 0)
        self.assertEqual(inventory(self.target), inventory(self.source))

    def test_partial_stage_refused(self):
        self.stage.mkdir()
        (self.stage / 'unknown').touch()
        with self.assertRaises(ValueError):
            recover(self.root, lambda: True)
        self.assertTrue((self.stage / 'unknown').exists())
