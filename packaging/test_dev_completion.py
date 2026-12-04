import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from dev_completion import publish, verify

SHA = 'a' * 40
VERSION = '0.7.14-nikio'
NAME = 'build-20261204-110000-000.json'


def fixture(root, sha, version, receipt, name=NAME):
    manifest = dict(git_head=sha, version=version, tracked_changes=False,
                    apk={'sha256': receipt['apk']['sha256'].upper()},
                    exe={'sha256': receipt['runtime']['NikioCam.exe']['sha256'].upper()})
    (root / 'release' / name).write_text(json.dumps(manifest), encoding='utf-8')
    return publish(root, sha, version, name)


class CompletionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.release = self.root / 'release'
        self.release.mkdir()
        self.receipt = dict(sha=SHA, version=VERSION, apk={'sha256': 'b'*64},
                            runtime={'NikioCam.exe': {'sha256': 'c'*64}})
        self.integrity = self.release / 'dev-integrity.json'
        self.integrity.write_text(json.dumps(self.receipt), encoding='utf-8')
        self.marker = self.release / 'last-success-DEV.json'

    def complete(self):
        return fixture(self.root, SHA, VERSION, self.receipt)

    def test_roundtrip(self):
        self.assertEqual(self.complete(), verify(self.root, SHA, VERSION))

    def test_missing_completion(self):
        with self.assertRaises(OSError): verify(self.root, SHA, VERSION)

    def test_old_report_not_completion(self):
        self.marker.write_text(json.dumps(dict(sha=SHA, version=VERSION, result='success')))
        with self.assertRaises(ValueError): verify(self.root, SHA, VERSION)

    def test_same_sha_changed_receipt(self):
        self.complete()
        self.receipt['runtime']['new.dll'] = {'sha256': 'd'*64}
        self.integrity.write_text(json.dumps(self.receipt))
        with self.assertRaises(ValueError): verify(self.root, SHA, VERSION)

    def test_modified_manifest(self):
        self.complete()
        p = self.release / NAME
        p.write_text(p.read_text() + '\n')
        with self.assertRaises(ValueError): verify(self.root, SHA, VERSION)

    def test_wrong_identity(self):
        self.complete()
        with self.assertRaises(ValueError): verify(self.root, 'd'*40, VERSION)

    def test_dirty_manifest(self):
        self.complete()
        p = self.release / NAME
        m = json.loads(p.read_text())
        m['tracked_changes'] = True
        p.write_text(json.dumps(m))
        with self.assertRaises(ValueError): publish(self.root, SHA, VERSION, NAME)

    def test_mismatched_hash(self):
        self.complete()
        self.receipt['apk']['sha256'] = 'e'*64
        self.integrity.write_text(json.dumps(self.receipt))
        with self.assertRaises(ValueError): publish(self.root, SHA, VERSION, NAME)

    def test_atomic_failure_preserves_previous(self):
        self.complete()
        old = self.marker.read_bytes()
        with patch('dev_completion.os.replace', side_effect=OSError('disk')):
            with self.assertRaises(OSError): publish(self.root, SHA, VERSION, NAME)
        self.assertEqual(self.marker.read_bytes(), old)
        self.assertFalse(list(self.release.glob('.dev-completion-*')))

    def test_traversal_rejected(self):
        with self.assertRaises(ValueError): publish(self.root, SHA, VERSION, '../build-20261204-110000-000.json')


if __name__ == '__main__':
    unittest.main()
