import json
from pathlib import Path
import tempfile
import unittest
from dev_resume import record, find, host_record, host_check, candidate_paths
from release_integrity import sources

SHA = 'a' * 40
VERSION = '0.7.30-nikio'


class ResumeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.directory = self.root / 'release/build-tests-20261205-140000-001'
        self.directory.mkdir(parents=True)
        self.installed, self.stage = candidate_paths(self.root, VERSION)
        self.stage.mkdir(parents=True)
        (self.stage / 'NikioCam.exe').write_bytes(b'candidate')
        _, self.apk = sources(self.root, VERSION)
        self.apk.write_bytes(b'apk')
        for name in ('android', 'deployment', 'reporter', 'receiver'):
            self.write_suite(name)
        record(self.root, SHA, VERSION, self.directory)

    def write_suite(self, name, **change):
        value = dict(run=11, failures=0, errors=0, skipped=0, expected_failures=0,
                     unexpected_successes=0, successful=True, failed_tests=[])
        value.update(change)
        (self.directory / (name + '.json')).write_text(json.dumps(value))

    def test_base_reuse(self):
        self.assertEqual(find(self.root, SHA, VERSION), self.directory)

    def test_changed_sha(self):
        with self.assertRaises(ValueError): find(self.root, 'b'*40, VERSION)

    def test_changed_apk(self):
        self.apk.write_bytes(b'changed')
        with self.assertRaises(ValueError): find(self.root, SHA, VERSION)

    def test_changed_test_evidence(self):
        self.write_suite('deployment', run=12)
        with self.assertRaises(ValueError): find(self.root, SHA, VERSION)

    def test_failed_tests(self):
        self.write_suite('android', failures=1, successful=False)
        with self.assertRaises(ValueError): record(self.root, SHA, VERSION, self.directory)

    def test_empty_tests(self):
        self.write_suite('deployment', run=0)
        with self.assertRaises(ValueError): record(self.root, SHA, VERSION, self.directory)

    def test_candidate_reuse_and_already_published(self):
        host_record(self.root, SHA, VERSION, self.directory)
        self.assertEqual(host_check(self.root, SHA, VERSION, self.directory), 'stage')
        self.installed.parent.mkdir(parents=True)
        self.stage.rename(self.installed)
        self.assertEqual(host_check(self.root, SHA, VERSION, self.directory), 'installed')

    def test_candidate_tampered(self):
        host_record(self.root, SHA, VERSION, self.directory)
        (self.stage / 'NikioCam.exe').write_bytes(b'bad')
        self.assertEqual(host_check(self.root, SHA, VERSION, self.directory), 'none')

    def test_candidate_test_tampered(self):
        host_record(self.root, SHA, VERSION, self.directory)
        self.write_suite('receiver', run=12)
        with self.assertRaises(ValueError): host_check(self.root, SHA, VERSION, self.directory)

    def test_bad_directory(self):
        with self.assertRaises(ValueError): record(self.root, SHA, VERSION, self.root)

    def test_pointer_traversal(self):
        (self.root / 'release/dev-resume.json').write_text(json.dumps({'directory': '../secret'}))
        with self.assertRaises(ValueError): find(self.root, SHA, VERSION)

    def test_missing_host_evidence(self):
        (self.directory / 'receiver.json').unlink()
        with self.assertRaises(OSError): host_record(self.root, SHA, VERSION, self.directory)


if __name__ == '__main__':
    unittest.main()
