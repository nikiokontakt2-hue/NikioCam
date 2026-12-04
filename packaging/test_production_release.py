import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from test_dev_completion import fixture
from release_integrity import digest, record, sources, write_json
from release_signing import stage_apk
from production_release import prepare, seal, package, apk_name, setup_name

SHA = 'a' * 40
VERSION = '0.7.05-nikio'
APK_PIN = 'b' * 64
WINDOWS_PIN = 'c' * 64


class ProductionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.host, self.debug = sources(self.root, VERSION)
        self.host.mkdir(parents=True)
        self.debug.parent.mkdir()
        (self.host / 'NikioCam.exe').write_bytes(b'dev exe')
        (self.host / 'runtime.dll').write_bytes(b'library')
        self.debug.write_bytes(b'debug apk')
        (self.root / 'LICENSE').write_text('MIT')
        record(self.root, SHA, VERSION)
        fixture(self.root, SHA, VERSION, json.loads((self.root / 'release/dev-integrity.json').read_text(encoding='utf-8')))
        self.apk_dir = self.debug.parent / 'production' / 'apk-verified'
        self.apk_dir.mkdir(parents=True)
        self.apk = self.apk_dir / apk_name(VERSION)
        self.apk.write_bytes(b'production apk fixture')
        self.receipt = dict(sha=SHA, version=VERSION, status='apk_verified_only', apk_sha256=digest(self.apk)['sha256'], signer_sha256=APK_PIN)
        write_json(self.apk_dir / 'receipt.json', self.receipt)
        self.target = self.debug.parent / 'stage'
        self.target.mkdir()
        self.signer_ok = True

    def verify(self, source, dest, java, jar, pin):
        def execute(*args, **kwargs):
            return SimpleNamespace(returncode=0 if self.signer_ok else 1, stdout='Signer #1 certificate SHA-256 digest: ' + APK_PIN)
        return stage_apk(source, dest, java, jar, pin, execute=execute)

    def prepare(self):
        prepare(self.root, self.target, SHA, VERSION, self.apk_dir, Path('java'), Path('jar'), APK_PIN, self.verify)

    def seal(self):
        self.prepare()
        (self.target / 'host/NikioCam.exe').write_bytes(b'signed host fixture')
        (self.target / 'camdroid-audio.dll').write_bytes(b'signed plugin fixture')
        (self.target / 'en-US.ini').write_bytes(b'locale fixture')
        self.host_hash = digest(self.target / 'host/NikioCam.exe')['sha256']
        self.plugin_hash = digest(self.target / 'camdroid-audio.dll')['sha256']
        seal(self.target, SHA, VERSION, WINDOWS_PIN, self.host_hash, self.plugin_hash)
        self.setup = self.target / setup_name(VERSION)
        self.setup.write_bytes(b'signed installer fixture')
        self.setup_hash = digest(self.setup)['sha256']

    def package(self):
        return package(self.root, self.target, SHA, VERSION, WINDOWS_PIN, self.setup_hash)

    def test_complete_candidate(self):
        self.seal()
        archive = self.package()
        with zipfile.ZipFile(archive) as z:
            m = json.loads(z.read('manifest.json'))
            self.assertEqual(m['status'], 'signed_candidate')
            self.assertEqual(m['device_test'], 'pending')
            self.assertEqual(m['uninstaller_signing'], 'unverified')
            self.assertEqual(m['uninstaller_compiler_policy'], 'signing_required')
            self.assertEqual(m['installer_layout'], 'versioned_side_by_side')
            self.assertEqual(m['android_signer_sha256'], APK_PIN)
            self.assertEqual(m['windows_signer_sha256'], WINDOWS_PIN)
            self.assertNotIn(self.debug.name, z.namelist())
            self.assertEqual(z.read(self.apk.name), self.apk.read_bytes())
            self.assertEqual(z.read(self.setup.name), self.setup.read_bytes())
        self.assertEqual((self.host / 'NikioCam.exe').read_bytes(), b'dev exe')
        self.assertEqual(self.debug.read_bytes(), b'debug apk')
        self.assertTrue((archive.parent / 'SHA256.txt').read_text().startswith(digest(archive)['sha256']))

    def test_wrong_sha(self):
        write_json(self.apk_dir / 'receipt.json', dict(self.receipt, sha='d'*40))
        with self.assertRaises(ValueError): self.prepare()
        self.assertEqual(list(self.target.iterdir()), [])

    def test_wrong_pin(self):
        write_json(self.apk_dir / 'receipt.json', dict(self.receipt, signer_sha256='d'*64))
        with self.assertRaises(ValueError): self.prepare()

    def test_wrong_apk_bytes(self):
        self.apk.write_bytes(b'changed')
        with self.assertRaises(ValueError): self.prepare()

    def test_verifier_failure(self):
        self.signer_ok = False
        with self.assertRaises(ValueError): self.prepare()
        self.assertFalse((self.target / 'production-apk.json').exists())

    def test_modified_dev(self):
        (self.host / 'runtime.dll').write_bytes(b'changed')
        with self.assertRaises(ValueError): self.prepare()

    def test_seal_rejects_runtime_mutation(self):
        self.seal()
        (self.target / 'host/runtime.dll').write_bytes(b'changed')
        with self.assertRaises(ValueError): seal(self.target, SHA, VERSION, WINDOWS_PIN, self.host_hash, self.plugin_hash)

    def test_seal_rejects_unverified_host(self):
        self.seal()
        (self.target / 'host/NikioCam.exe').write_bytes(b'changed')
        with self.assertRaises(ValueError): seal(self.target, SHA, VERSION, WINDOWS_PIN, self.host_hash, self.plugin_hash)

    def test_package_rejects_mutated_plugin(self):
        self.seal()
        (self.target / 'camdroid-audio.dll').write_bytes(b'changed')
        with self.assertRaises(ValueError): self.package()

    def test_package_rejects_mutated_setup(self):
        self.seal()
        self.setup.write_bytes(b'changed')
        with self.assertRaises(ValueError): self.package()

    def test_package_rejects_mutated_apk(self):
        self.seal()
        (self.target / self.apk.name).write_bytes(b'changed')
        with self.assertRaises(ValueError): self.package()

    def test_preserves_previous_distribution(self):
        self.seal()
        first = self.package()
        first_hash = digest(first)
        second = self.package()
        self.assertNotEqual(first, second)
        with patch('production_release.zipfile.ZipFile.write', side_effect=OSError('disk')):
            with self.assertRaises(OSError): self.package()
        self.assertEqual(digest(first), first_hash)
        self.assertEqual(len(list(first.parent.parent.glob('distribution-*'))), 2)

    def test_mutation_during_zip(self):
        self.seal()
        original = zipfile.ZipFile.write
        def mutate(z, path, name):
            if name == self.setup.name: path.write_bytes(b'changed')
            return original(z, path, name)
        with patch('production_release.zipfile.ZipFile.write', new=mutate):
            with self.assertRaises(ValueError): self.package()
        self.assertEqual(list(self.apk_dir.parent.glob('distribution-*')), [])
