"""Prepare verified production OBS bytes without touching the installed plugin."""
import argparse
import json
import os
import shutil
import subprocess
import zipfile
import obs_deploy
import obs_recovery
import obs_install_transaction
from pathlib import Path

from release_integrity import CHUNK, MAX_RECEIPT, digest, identity, regular
from release_signing import fingerprint

DLL = 'camdroid-audio.dll'
LOCALE = 'en-US.ini'
OBS_FILES = {DLL: 'bin/64bit/' + DLL, LOCALE: 'data/locale/' + LOCALE}
MAX_PLUGIN = 512 * CHUNK
MAX_LOCALE = CHUNK


def stage_obs(archive, target, trusted_locale, sha, version, windows_pin, verify):
    ident = identity(sha, version)
    windows_pin = fingerprint(windows_pin)
    regular(archive)
    regular(target, True)
    if any(target.iterdir()):
        raise ValueError('OBS stage must be empty')
    expected_names = {'NikioCam-Android-v' + version + '-release.apk',
                      'NikioCam-Setup-v' + version.removesuffix('-nikio') + '.exe',
                      'LICENSE', 'manifest.json', DLL, LOCALE}
    # The unsigned locale is tied to trusted current checkout bytes, not merely a ZIP claim.
    locale = digest(trusted_locale)
    if locale['size'] > MAX_LOCALE:
        raise ValueError('Unexpected locale size')
    try:
        with zipfile.ZipFile(archive) as z:
            if len(z.infolist()) != len(expected_names) or set(z.namelist()) != expected_names:
                raise ValueError('Unexpected signed package inventory')
            if z.getinfo('manifest.json').file_size > MAX_RECEIPT:
                raise ValueError('Manifest too large')
            manifest = json.loads(z.read('manifest.json'))
            if not isinstance(manifest, dict) or any(manifest.get(k) != v for k, v in dict(ident, status='signed_candidate', windows_signer_sha256=windows_pin).items()):
                raise ValueError('Signed package identity mismatch')
            if manifest.get('plugin_locale') != locale:
                raise ValueError('Locale differs from trusted checkout')
            files = manifest['files']
            if set(files) != expected_names - {'manifest.json'}:
                raise ValueError('Unexpected manifest inventory')
            for name, limit, expected in ((DLL, MAX_PLUGIN, manifest['plugin_input']), (LOCALE, MAX_LOCALE, locale)):
                if (not isinstance(expected, dict) or set(expected) != {'size', 'sha256'} or
                        type(expected['size']) is not int or not 0 < expected['size'] <= limit or
                        fingerprint(expected['sha256']) != expected['sha256'] or
                        files[name] != expected or z.getinfo(name).file_size != expected['size']):
                    raise ValueError('Invalid OBS file inventory')
                dest = target / OBS_FILES[name]
                dest.parent.mkdir(parents=True, exist_ok=True)
                with z.open(name) as source, dest.open('xb') as output:
                    shutil.copyfileobj(source, output, CHUNK)
                if digest(dest) != expected:
                    raise ValueError('OBS package bytes differ')
                if name == DLL:
                    verify(dest)
                    if digest(dest) != expected:
                        raise ValueError('OBS plugin changed during signature check')
            if digest(trusted_locale) != locale:
                raise ValueError('Trusted locale changed')
        return {rel: files[name]['sha256'] for name, rel in OBS_FILES.items()}
    except BaseException:
        # A failed staging operation never leaves an installable partial directory.
        for name in ('bin', 'data'):
            shutil.rmtree(target / name, ignore_errors=True)
        raise


def install_verified(root, source, expected, idle, migrate_legacy=False, move=os.rename):
    obs_deploy.regular(root, True)
    obs_deploy.regular(root / 'plugins', True)
    with obs_recovery.deployment_lock(root):
        def checked_inventory(path):
            result = obs_deploy.inventory(path)
            if path == source and result != expected:
                raise ValueError('Verified OBS stage changed')
            return result
        checked_inventory(source)
        if obs_recovery.pending(root):
            raise ValueError('Pending rollback; explicit recovery required')
        if not idle():
            return 'deferred'
        if migrate_legacy:
            result = obs_install_transaction.migrate_legacy(root, obs_deploy.inventory, idle, move)
            if result == 'deferred':
                return result
        target, backup, stage = obs_deploy.paths(root)
        # Reuse the same durable transaction. Bind its first inventory read to the
        # verified signature bytes rather than accepting a new baseline.
        result = obs_install_transaction.replace(root, target, backup, stage, source,
                                                 checked_inventory, obs_deploy.FILES, idle, move)
        if result != 'deferred' and obs_deploy.inventory(target) != expected:
            raise ValueError('Installed signed plugin differs from verified bytes')
        return result


def main():
    p = argparse.ArgumentParser()
    for name in ('archive', 'target', 'trusted_locale'):
        p.add_argument(name, type=Path)
    p.add_argument('sha')
    p.add_argument('version')
    p.add_argument('powershell', type=Path)
    p.add_argument('--install-root', type=Path)
    p.add_argument('--archive-sha256')
    p.add_argument('--migrate-legacy', action='store_true')
    args = p.parse_args()
    try:
        def verify(path):
            script = Path(__file__).with_name('verify_windows_signature.ps1')
            result = subprocess.run([str(args.powershell), '-NoProfile', '-NonInteractive', '-File', str(script), '-Path', str(path)], capture_output=True, timeout=120)
            if result.returncode:
                raise ValueError('OBS Windows signature verification failed')
        if args.install_root is not None and digest(args.archive)['sha256'] != fingerprint(args.archive_sha256):
            raise ValueError('Local archive checksum mismatch')
        expected = stage_obs(args.archive, args.target, args.trusted_locale, args.sha, args.version,
                             os.environ.get('NIKIO_WINDOWS_CERT_SHA256'), verify)
        if args.install_root is not None:
            if digest(args.archive)['sha256'] != fingerprint(args.archive_sha256):
                raise ValueError('Archive changed during staging')
            result = install_verified(args.install_root, args.target, expected, obs_deploy.obs_idle, args.migrate_legacy)
            print('Signed OBS: ' + result)
            return 75 if result == 'deferred' else 0
        print(json.dumps(expected, sort_keys=True))
    except obs_recovery.Busy:
        return 75
    except (OSError, ValueError, RuntimeError, TypeError, KeyError, AttributeError, zipfile.BadZipFile, subprocess.SubprocessError):
        print('Signed OBS operation failed; recover using builder if a transaction was interrupted.')
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
