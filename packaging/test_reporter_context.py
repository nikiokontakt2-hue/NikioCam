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

    def test_deferred_builder_status(self):
        import json
        path = self.root / 'release' / 'builder-state.json'
        record = dict(sha='a'*40, status='deferred', exit_code=75, reason='obs-running', raw='SECRET')
        path.write_text(json.dumps(record))
        fields = context(self.root, lambda _: None)
        self.assertEqual(fields['dev_wait_sha'], 'a'*40)
        self.assertEqual(fields['dev_wait_reason'], 'obs-running')
        self.assertNotIn('SECRET', str(fields))
        record.update(reason='SECRET')
        path.write_text(json.dumps(record))
        self.assertNotIn('dev_wait_reason', context(self.root, lambda _: None))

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

    def test_auto_state_bounded_and_redacted(self):
        import json
        directory = self.root / 'release'
        (directory / 'release-auto.enabled').touch()
        path = directory / 'release-auto.json'
        path.write_text(json.dumps(dict(sha='b'*40, status='failed', code=1, secret='never-export')))
        record = context(self.root, lambda _: None)
        self.assertTrue(record['release_auto_enabled'])
        self.assertEqual(record['release_auto_sha'], 'b'*40)
        self.assertEqual(record['release_auto_status'], 'failed')
        self.assertEqual(record['release_auto_code'], 1)
        self.assertNotIn('never-export', str(record))
        path.write_text('x'*4097)
        self.assertNotIn('release_auto_sha', context(self.root, lambda _: None))

    def test_sdk_setup_bounded(self):
        import json
        path = self.root / 'release' / 'sdk-setup.json'
        path.write_text(json.dumps(dict(status='failed', step='packages', code=1, secret='never-export')))
        record = context(self.root, lambda _: None)
        self.assertEqual(record['sdk_setup_status'], 'failed')
        self.assertEqual(record['sdk_setup_step'], 'packages')
        self.assertEqual(record['sdk_setup_code'], 1)
        self.assertNotIn('never-export', str(record))
        path.write_text('x'*4097)
        self.assertNotIn('sdk_setup_status', context(self.root, lambda _: None))


    def test_sdk_partial_package_failure(self):
        import json
        path = self.root / 'release' / 'sdk-setup.json'
        path.write_text(json.dumps(dict(status='failed', step='packages', code=1,
                            package='platforms;android-37', reason='manager-exit',
                            native_code=2, missing=['platform-tools'], raw='SECRET')))
        record = context(self.root, lambda _: None)
        self.assertEqual(record['sdk_setup_package'], 'platforms;android-37')
        self.assertEqual(record['sdk_setup_native_code'], 2)
        self.assertEqual(record['sdk_setup_missing'], ['platform-tools'])
        self.assertNotIn('SECRET', str(record))
