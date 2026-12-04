"""Exercise the builder's full update decision with fake ADB and real file hashes."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from builder_android import deploy, PACKAGE
from update_guard import pair
from dev_completion import publish
from release_integrity import record, read_json, sources


class AndroidOutcomeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.release = self.root / 'release'
        self.release.mkdir()
        self.sha = 'a' * 40
        self.version = '0.6.96-nikio'
        host, self.apk = sources(self.root, self.version)
        host.mkdir(parents=True)
        (host / 'NikioCam.exe').write_bytes(b'test receiver')
        self.apk.write_bytes(b'expected new APK')
        self.code = 696
        self.old = 695
        self.installed = b'old APK'
        self.installed_code = self.old
        self.outcome = self.apk.read_bytes()
        self.final_code = self.code
        self.serial = 'phone'
        self.final_serial = 'phone'
        self.final_path = 'package:/data/app/new/base.apk'
        self.pulls = 0
        self.installs = 0
        self.actions = []
        self.binding = pair(self.release / 'android-pair.json', self.serial, explicit=True)
        record(self.root, self.sha, self.version)
        receipt = read_json(self.release / 'dev-integrity.json')
        self.manifest = self.release / 'build-20261204-110000-000.json'
        self.manifest.write_text(json.dumps(dict(git_head=self.sha, version=self.version,
            tracked_changes=False, apk=receipt['apk'], exe=receipt['runtime']['NikioCam.exe'])), encoding='utf-8')
        publish(self.root, self.sha, self.version, self.manifest.name)
        modules = dict(
            usb_transport=SimpleNamespace(find_adb=lambda: 'adb', _run=self.run_adb),
            local_apk=SimpleNamespace(install_update=self.install))
        self.addCleanup(setattr, sys, 'path', sys.path.copy())
        for p in (patch.dict(sys.modules, modules), patch('builder_android.command', self.command)):
            p.start()
            self.addCleanup(p.stop)

    def run_adb(self, adb, *args):
        if args == ('-d', 'get-serialno'):
            return self.serial
        if args[:3] != ('-s', 'phone', 'shell'):
            raise AssertionError(args)
        if args[3:5] == ('dumpsys', 'package'):
            return 'versionCode=%d' % self.installed_code
        if args[3:5] == ('pm', 'path'):
            return self.final_path if self.installs else 'package:/data/app/old/base.apk'
        if args[3:5] == ('am', 'broadcast'):
            action = args[args.index('-a') + 1]
            self.actions.append(action)
            if action == PACKAGE + '.USB_UPDATE_RESERVE':
                return 'result=40 data=NIKIO_UPDATE:' + self.binding['token']
        raise AssertionError(args)

    def command(self, *args, timeout):
        if args[:3] == ('java', '-jar', 'jar'):
            return 'Signer #1 certificate SHA-256 digest: ' + 'b' * 64
        if args[:4] == ('adb', '-s', 'phone', 'pull'):
            self.pulls += 1
            args[-1].write_bytes(self.installed)
            return ''
        raise AssertionError(args)

    def install(self, adb, run, candidate, serial):
        self.assertEqual(serial, 'phone')
        self.assertEqual(candidate.read_bytes(), self.apk.read_bytes())
        self.installs += 1
        self.installed = self.outcome
        self.installed_code = self.final_code
        self.serial = self.final_serial
        return True

    def update(self):
        try:
            deploy(self.root, self.sha, self.version, self.code, 'java', 'jar', automatic=True)
        finally:
            self.assertNotIn(PACKAGE + '.USB_UPDATE_RELEASE', self.actions)

    def test_exact_installed_apk(self):
        self.update()
        self.assertEqual((self.installs, self.pulls), (1, 2))

    def test_same_version_wrong_bytes(self):
        self.outcome = b'other APK with same version'
        with self.assertRaises(ValueError):
            self.update()
        self.assertEqual(self.installs, 1)

    def test_wrong_version(self):
        self.final_code = self.old
        with self.assertRaises(ValueError):
            self.update()
        self.assertEqual(self.pulls, 1)

    def test_phone_changed_after_install(self):
        self.final_serial = 'other'
        with self.assertRaises(ValueError):
            self.update()
        self.assertEqual(self.pulls, 1)

    def test_unsupported_installed_layout(self):
        self.final_path += '\npackage:/data/app/new/split.apk'
        with self.assertRaises(ValueError):
            self.update()
        self.assertEqual(self.pulls, 1)

    def test_already_exact(self):
        self.installed = self.apk.read_bytes()
        self.installed_code = self.code
        self.update()
        self.assertEqual((self.installs, self.pulls), (0, 1))

    def test_already_different(self):
        self.installed_code = self.code
        with self.assertRaises(ValueError):
            self.update()
        self.assertEqual(self.installs, 0)

    def test_missing_completion_blocks_before_adb(self):
        (self.release / 'last-success-DEV.json').unlink()
        with self.assertRaises(OSError): self.update()
        self.assertEqual((self.installs, self.pulls, self.actions), (0, 0, []))

    def test_changed_manifest_blocks_before_adb(self):
        self.manifest.write_text(self.manifest.read_text() + '\n', encoding='utf-8')
        with self.assertRaises(ValueError): self.update()
        self.assertEqual((self.installs, self.pulls, self.actions), (0, 0, []))

    def test_changed_apk_blocks_before_install(self):
        self.apk.write_bytes(b'tampered')
        with self.assertRaisesRegex(ValueError, 'APK integrity mismatch'): self.update()
        self.assertEqual((self.installs, self.pulls, self.actions), (0, 0, []))


if __name__ == '__main__':
    unittest.main()
