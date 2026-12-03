import tempfile
import unittest
from pathlib import Path
from reporter_context import context


class ReporterContextTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        (self.root / 'app').mkdir()
        (self.root / 'release').mkdir()
        self.gradle = self.root / 'app' / 'build.gradle'

    def test_identity(self):
        self.gradle.write_text("versionName '0.7.02-nikio'")
        result = context(self.root, lambda _: 'a' * 40)
        self.assertEqual(result['checkout_sha'], 'a' * 40)
        self.assertEqual(result['checkout_version'], '0.7.02-nikio')

    def test_missing_identity(self):
        result = context(self.root, lambda _: None)
        self.assertNotIn('checkout_sha', result)
        self.assertNotIn('checkout_version', result)

    def test_reject_private_data(self):
        self.gradle.write_text("versionName 'private-path'")
        result = context(self.root, lambda _: 'private-token')
        self.assertNotIn('private', str(result))

    def test_duplicate_version(self):
        self.gradle.write_text("versionName '0.7.02-nikio'\nversionName '0.7.03-nikio'")
        self.assertNotIn('checkout_version', context(self.root, lambda _: None))

    def test_oversized_version_file(self):
        self.gradle.write_text("versionName '0.7.02-nikio'\n" + 'x' * 65536)
        self.assertNotIn('checkout_version', context(self.root, lambda _: None))

    def test_snapshot_without_reading(self):
        (self.root / 'release' / 'deploy-obs.json').write_text('private-token')
        result = context(self.root, lambda _: None)
        self.assertTrue(result['obs_snapshot_present'])
        self.assertFalse(result['android_snapshot_present'])
        self.assertNotIn('private-token', str(result))

    def test_bounded_queue(self):
        spool = self.root / 'release' / 'report-queue-DEV'
        spool.mkdir()
        for i in range(140):
            (spool / (str(i) + '.json')).touch()
        result = context(self.root, lambda _: None)
        self.assertEqual(result['dev_queued'], 129)
        self.assertEqual(result['release_queued'], 0)

    def test_git_failure(self):
        def fail(_):
            raise OSError('private')
        self.assertNotIn('checkout_sha', context(self.root, fail))
