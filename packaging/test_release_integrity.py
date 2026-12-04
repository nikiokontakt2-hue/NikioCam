from link_test_fixture import real_link, reparse_file
import hashlib
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
from test_dev_completion import fixture
from release_integrity import record, stage, package, sources, inventory, digest

SHA = 'a' * 40
VERSION = '0.6.86-nikio'


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.host, self.apk = sources(self.root, VERSION)
        self.host.mkdir(parents=True)
        self.apk.parent.mkdir()
        (self.host / 'NikioCam.exe').write_bytes(b'exe')
        (self.host / 'runtime.dll').write_bytes(b'library')
        self.apk.write_bytes(b'debug apk')
        (self.root / 'LICENSE').write_text('MIT')
        self.target = self.root / 'stage'
        self.target.mkdir()
        record(self.root, SHA, VERSION)
        fixture(self.root, SHA, VERSION, json.loads((self.root / 'release/dev-integrity.json').read_text(encoding='utf-8')))

    def prepare(self):
        stage(self.root, self.target, SHA, VERSION)
        (self.target / 'camdroid-audio.dll').write_bytes(b'plugin')
        (self.target / 'NikioCam-Setup-v0.6.86.exe').write_bytes(b'setup')

    def test_package_and_checksum(self):
        self.prepare()
        result = package(self.root, self.target, SHA, VERSION)
        with zipfile.ZipFile(result) as z:
            m = json.loads(z.read('manifest.json'))
            self.assertEqual(m['sha'], SHA)
            self.assertEqual(m['status'], 'incomplete')
            self.assertEqual(m['android_signing'], 'debug')
            self.assertEqual(m['windows_signing'], 'unverified')
            for name, info in m['files'].items():
                self.assertEqual(hashlib.sha256(z.read(name)).hexdigest(), info['sha256'])
        self.assertTrue((result.parent / 'SHA256.txt').read_text().startswith(digest(result)['sha256']))
        self.assertEqual((self.host / 'runtime.dll').read_bytes(), b'library')

    def test_wrong_sha(self):
        with self.assertRaises(ValueError): stage(self.root, self.target, 'b'*40, VERSION)

    def test_runtime_modified(self):
        (self.host / 'runtime.dll').write_bytes(b'changed')
        with self.assertRaises(ValueError): stage(self.root, self.target, SHA, VERSION)

    def test_runtime_extra_file(self):
        (self.host / 'extra.dll').write_bytes(b'extra')
        with self.assertRaises(ValueError): stage(self.root, self.target, SHA, VERSION)

    def test_apk_modified(self):
        self.apk.write_bytes(b'changed')
        with self.assertRaises(ValueError): stage(self.root, self.target, SHA, VERSION)

    def test_stage_not_empty(self):
        (self.target / 'existing').touch()
        with self.assertRaises(ValueError): stage(self.root, self.target, SHA, VERSION)

    def test_link_rejected(self):
        real_link(self, self.host / 'link', self.apk)
        with self.assertRaises(ValueError): inventory(self.host)

    def test_windows_reparse_refused(self):
        with reparse_file(self.host / 'link'):
            with self.assertRaisesRegex(ValueError, 'Links/reparse points'):
                inventory(self.host)

    def test_stage_runtime_modified(self):
        self.prepare()
        (self.target / 'host/runtime.dll').write_bytes(b'changed')
        with self.assertRaises(ValueError): package(self.root, self.target, SHA, VERSION)

    def test_stage_apk_modified(self):
        self.prepare()
        (self.target / self.apk.name).write_bytes(b'changed')
        with self.assertRaises(ValueError): package(self.root, self.target, SHA, VERSION)

    def test_prior_candidate_preserved(self):
        self.prepare()
        first = package(self.root, self.target, SHA, VERSION)
        before = digest(first)
        second = package(self.root, self.target, SHA, VERSION)
        self.assertNotEqual(first, second)
        self.assertEqual(digest(first), before)
        with patch('release_integrity.zipfile.ZipFile.write', side_effect=OSError('disk')):
            with self.assertRaises(OSError): package(self.root, self.target, SHA, VERSION)
        self.assertEqual(len(list(first.parent.parent.iterdir())), 2)
        self.assertEqual(digest(first), before)

    def test_mutation_during_zip_rejected(self):
        self.prepare()
        original = zipfile.ZipFile.write
        def mutate(z, path, name):
            if name.endswith('.apk'): path.write_bytes(b'changed')
            return original(z, path, name)
        with patch('release_integrity.zipfile.ZipFile.write', new=mutate):
            with self.assertRaises(ValueError): package(self.root, self.target, SHA, VERSION)
        self.assertEqual(list((self.root / 'release/candidates').iterdir()), [])
