from link_test_fixture import real_link, reparse_file
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from installed_release_audit import audit, digest

SHA = 'a' * 40
VERSION = '0.7.15-nikio'
APK_PIN = 'b' * 64
WINDOWS_PIN = 'c' * 64
APK = 'NikioCam-Android-v' + VERSION + '-release.apk'
SETUP = 'NikioCam-Setup-v0.7.15.exe'


class InstalledReleaseTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.installed = self.root / 'installed'
        self.installed.mkdir()
        self.host = self.installed / 'NikioCam.exe'
        self.host.write_bytes(b'host')
        self.runtime = self.installed / '_internal/runtime.dll'
        self.runtime.parent.mkdir()
        self.runtime.write_bytes(b'runtime')
        self.uninstaller = self.installed / 'unins000.exe'
        self.uninstaller.write_bytes(b'uninstaller')
        self.uninstaller.with_suffix('.dat').write_bytes(b'data')
        self.plugin = self.root / 'obs/bin/64bit/camdroid-audio.dll'
        self.plugin.parent.mkdir(parents=True)
        self.locale = self.root / 'obs/data/locale/en-US.ini'
        self.locale.parent.mkdir(parents=True)
        self.locale.write_bytes(b'locale')
        self.plugin.write_bytes(b'plugin')
        self.payload = {APK: b'apk', SETUP: b'setup', 'LICENSE': b'MIT', 'camdroid-audio.dll': b'plugin', 'en-US.ini': b'locale'}
        for name, data in self.payload.items():
            (self.root / name).write_bytes(data)
        self.manifest = dict(sha=SHA, version=VERSION, status='signed_candidate', android_signer_sha256=APK_PIN,
                             windows_signer_sha256=WINDOWS_PIN, uninstaller_compiler_policy='signing_required',
                             files={n: digest(self.root / n) for n in self.payload},
                             runtime={'NikioCam.exe': digest(self.host), '_internal/runtime.dll': digest(self.runtime)},
                             plugin_input=digest(self.plugin), plugin_locale=digest(self.locale))
        self.archive = self.root / 'release.zip'
        self.checked = []

    def pack(self, extra=None):
        with zipfile.ZipFile(self.archive, 'w') as z:
            for name, data in self.payload.items():
                z.writestr(name, data)
            z.writestr('manifest.json', json.dumps(self.manifest))
            if extra:
                z.writestr(extra, b'extra')

    def verify(self, path):
        self.checked.append(path.name)

    def run_audit(self, win=None, apk=None):
        return audit(self.archive, self.installed, self.plugin, SHA, VERSION, APK_PIN, WINDOWS_PIN, apk or self.verify, win or self.verify)

    def test_complete_read_only(self):
        self.pack()
        before = {p: p.read_bytes() for p in self.installed.rglob('*') if p.is_file()}
        self.assertEqual(self.run_audit()['device_test'], 'pending')
        self.assertCountEqual(self.checked, [APK, SETUP, 'NikioCam.exe', 'unins000.exe', 'camdroid-audio.dll', 'camdroid-audio.dll'])
        self.assertEqual(before, {p: p.read_bytes() for p in before})

    def test_wrong_sha(self):
        self.manifest['sha'] = 'd'*40
        self.pack()
        with self.assertRaises(ValueError): self.run_audit()

    def test_wrong_pin(self):
        self.manifest['windows_signer_sha256'] = 'd'*64
        self.pack()
        with self.assertRaises(ValueError): self.run_audit()

    def test_modified_setup(self):
        self.payload[SETUP] = b'other'
        self.pack()
        with self.assertRaises(ValueError): self.run_audit()

    def test_modified_apk(self):
        self.payload[APK] = b'bad'
        self.pack()
        with self.assertRaises(ValueError): self.run_audit()

    def test_missing_runtime(self):
        self.pack()
        self.runtime.unlink()
        with self.assertRaises(OSError): self.run_audit()

    def test_modified_runtime(self):
        self.pack()
        self.runtime.write_bytes(b'altered')
        with self.assertRaises(ValueError): self.run_audit()

    def test_extra_runtime(self):
        self.pack()
        (self.installed / 'extra.dll').touch()
        with self.assertRaises(ValueError): self.run_audit()

    def test_missing_uninstaller(self):
        self.pack()
        self.uninstaller.unlink()
        with self.assertRaises(ValueError): self.run_audit()

    def test_uninstaller_bad_signature(self):
        self.pack()
        def verifier(path):
            if path == self.uninstaller:
                raise ValueError('bad signature')
        with self.assertRaises(ValueError): self.run_audit(win=verifier)

    def test_plugin_changed(self):
        self.pack()
        self.plugin.write_bytes(b'changed')
        with self.assertRaises(ValueError): self.run_audit()

    def test_installed_locale_changed(self):
        self.pack()
        self.locale.write_bytes(b'changed')
        with self.assertRaises(ValueError): self.run_audit()

    def test_zip_extra_traversal(self):
        self.pack('../escape')
        with self.assertRaises(ValueError): self.run_audit()

    def test_runtime_traversal(self):
        self.manifest['runtime']['../camdroid-audio.dll'] = digest(self.plugin)
        self.pack()
        with self.assertRaises(ValueError): self.run_audit()

    def test_signature_race(self):
        self.pack()
        def verifier(path):
            if path == self.host:
                path.write_bytes(b'race')
        with self.assertRaises(ValueError): self.run_audit(win=verifier)

    def test_symlink_rejected(self):
        self.pack()
        self.runtime.unlink()
        real_link(self, self.runtime, self.plugin)
        with self.assertRaises(ValueError): self.run_audit()

    def test_windows_reparse_refused(self):
        self.pack()
        with reparse_file(self.runtime):
            with self.assertRaisesRegex(ValueError, 'Unexpected file or reparse point'):
                self.run_audit()

    def test_ambiguous_uninstaller(self):
        self.pack()
        (self.installed / 'unins001.exe').touch()
        with self.assertRaises(ValueError): self.run_audit()


if __name__ == '__main__':
    unittest.main()
