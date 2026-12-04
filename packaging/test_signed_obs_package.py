import json
import unittest
import zipfile
import test_production_release as prod
from test_production_release import SHA, VERSION, WINDOWS_PIN
import obs_deploy
import os
from release_integrity import digest
from signed_obs_package import stage_obs, install_verified, DLL, LOCALE, OBS_FILES


class SignedObsTests(unittest.TestCase):
    def setUp(self):
        # Exercise the actual production packager, not a separately invented manifest.
        fixture = prod.ProductionTests('test_complete_candidate')
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        fixture.seal()
        self.archive = fixture.package()
        self.root = fixture.root
        self.locale = fixture.target / LOCALE
        self.stage = self.root / 'obs-stage'
        self.stage.mkdir()
        self.checked = []

    def verify(self, path):
        self.checked.append(path.name)

    def run_stage(self, verify=None, sha=SHA, pin=WINDOWS_PIN):
        return stage_obs(self.archive, self.stage, self.locale, sha, VERSION, pin, verify or self.verify)

    def mutate_zip(self, name, data):
        with zipfile.ZipFile(self.archive) as z:
            files = {n: z.read(n) for n in z.namelist()}
        files[name] = data
        with zipfile.ZipFile(self.archive, 'w') as z:
            for n, value in files.items():
                z.writestr(n, value)

    def test_real_production_archive(self):
        result = self.run_stage()
        self.assertEqual(self.checked, [DLL])
        self.assertEqual(set(result), set(OBS_FILES.values()))
        for rel, sha in result.items():
            self.assertEqual(digest(self.stage / rel)['sha256'], sha)

    def test_wrong_sha(self):
        with self.assertRaises(ValueError): self.run_stage(sha='d'*40)
        self.assertFalse(list(self.stage.iterdir()))

    def test_wrong_pin(self):
        with self.assertRaises(ValueError): self.run_stage(pin='d'*64)

    def test_locale_modified(self):
        self.locale.write_bytes(b'changed source')
        with self.assertRaises(ValueError): self.run_stage()

    def test_plugin_modified(self):
        self.mutate_zip(DLL, b'wrong')
        with self.assertRaises(ValueError): self.run_stage()
        self.assertFalse(list(self.stage.iterdir()))

    def test_locale_zip_modified(self):
        self.mutate_zip(LOCALE, b'wrong')
        with self.assertRaises(ValueError): self.run_stage()
        self.assertFalse(list(self.stage.iterdir()))

    def test_wrong_signature(self):
        def reject(path): raise ValueError('bad signature')
        with self.assertRaises(ValueError): self.run_stage(verify=reject)
        self.assertFalse(list(self.stage.iterdir()))

    def test_signature_race(self):
        def mutate(path): path.write_bytes(b'changed')
        with self.assertRaises(ValueError): self.run_stage(verify=mutate)
        self.assertFalse(list(self.stage.iterdir()))

    def test_unexpected_member(self):
        self.mutate_zip('../unknown', b'extra')
        with self.assertRaises(ValueError): self.run_stage()
        self.assertFalse(list(self.stage.iterdir()))

    def test_nonempty_stage_preserved(self):
        (self.stage / 'keep').write_bytes(b'keep')
        with self.assertRaises(ValueError): self.run_stage()
        self.assertEqual((self.stage / 'keep').read_bytes(), b'keep')

    def test_locale_manifest_forgery(self):
        with zipfile.ZipFile(self.archive) as z:
            manifest = json.loads(z.read('manifest.json'))
        manifest['plugin_locale']['sha256'] = 'f'*64
        self.mutate_zip('manifest.json', json.dumps(manifest).encode())
        with self.assertRaises(ValueError): self.run_stage()

    def existing(self, legacy=False):
        root = self.root / 'obs-studio'
        target = root / 'plugins' / ('wifi-cam-obs-audio' if legacy else 'camdroid-audio')
        for rel in OBS_FILES.values():
            p = target / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b'old plugin')
        return root, target, obs_deploy.inventory(target)

    def test_signed_upgrade_and_real_rollback(self):
        root, target, old = self.existing()
        expected = self.run_stage()
        self.assertEqual(install_verified(root, self.stage, expected, lambda: True), 'installed')
        self.assertEqual(obs_deploy.inventory(target), expected)
        self.assertEqual(obs_deploy.inventory(root / 'nikio-plugin-previous'), old)
        self.assertEqual(obs_deploy.recover(root, lambda: True), 'restored')
        self.assertEqual(obs_deploy.inventory(target), old)

    def test_signed_legacy_migration(self):
        root, target, old = self.existing(legacy=True)
        expected = self.run_stage()
        self.assertEqual(install_verified(root, self.stage, expected, lambda: True, True), 'installed')
        self.assertFalse(target.exists())
        self.assertEqual(obs_deploy.inventory(root / 'nikio-plugin-previous'), old)

    def test_busy_preserves_current(self):
        root, target, old = self.existing()
        expected = self.run_stage()
        self.assertEqual(install_verified(root, self.stage, expected, lambda: False), 'deferred')
        self.assertEqual(obs_deploy.inventory(target), old)

    def test_staged_mutation_preserves_current(self):
        root, target, old = self.existing()
        expected = self.run_stage()
        (self.stage / OBS_FILES[DLL]).write_bytes(b'changed')
        with self.assertRaises(ValueError): install_verified(root, self.stage, expected, lambda: True)
        self.assertEqual(obs_deploy.inventory(target), old)

    def test_interrupted_publish_preserves_current(self):
        root, target, old = self.existing()
        expected = self.run_stage()
        def move(src, dest):
            if src.name == 'nikio-plugin-stage':
                raise OSError('injected failure')
            os.rename(src, dest)
        with self.assertRaises(OSError): install_verified(root, self.stage, expected, lambda: True, move=move)
        self.assertEqual(obs_deploy.inventory(target), old)
        self.assertEqual(obs_deploy.recover(root, lambda: True), 'restored')
        self.assertEqual(obs_deploy.inventory(target), old)
