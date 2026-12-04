"""Assemble an isolated signed distribution; device acceptance is a separate gate."""
import argparse
import hashlib
import json
import os
import tempfile
import zipfile
from pathlib import Path

from release_integrity import identity, regular, digest, inventory, read_json, write_json, stage, CHUNK, MAX_RECEIPT
from release_signing import fingerprint, stage_apk


def apk_name(version):
    return 'NikioCam-Android-v' + version + '-release.apk'


def setup_name(version):
    return 'NikioCam-Setup-v' + version.removesuffix('-nikio') + '.exe'


def prepare(root, target, sha, version, apk_dir, java, jar, pin, verify=stage_apk):
    ident = identity(sha, version)
    pin = fingerprint(pin)
    regular(apk_dir, True)
    receipt = read_json(apk_dir / 'receipt.json')
    if any(receipt.get(k) != v for k, v in dict(ident, status='apk_verified_only').items()):
        raise ValueError('Production APK receipt identity mismatch')
    if fingerprint(receipt.get('signer_sha256')) != pin:
        raise ValueError('Production APK signer receipt mismatch')
    source = apk_dir / apk_name(version)
    expected = digest(source)
    if expected['sha256'] != fingerprint(receipt.get('apk_sha256')):
        raise ValueError('Production APK differs from receipt')
    stage(root, target, sha, version)
    dest = target / source.name
    if verify(source, dest, java, jar, pin) != expected['sha256'] or digest(dest) != expected:
        raise ValueError('Production APK verification mismatch')
    (target / ('NikioCam-Android-v' + version + '-debug.apk')).unlink()
    write_json(target / 'production-apk.json', dict(ident, apk=expected, android_signer_sha256=pin))


def seal(target, sha, version, windows_pin, host_hash, plugin_hash):
    ident = identity(sha, version)
    pin = fingerprint(windows_pin)
    dev = read_json(target / 'dev-receipt.json')
    apk = read_json(target / 'production-apk.json')
    if any(x.get(k) != v for x in (dev, apk) for k, v in ident.items()):
        raise ValueError('Staged identity mismatch')
    runtime = inventory(target / 'host')
    original = dev['runtime']
    if set(runtime) != set(original) or any(runtime[k] != original[k] for k in runtime if k != 'NikioCam.exe'):
        raise ValueError('Unexpected runtime modification')
    plugin = digest(target / 'camdroid-audio.dll')
    locale = digest(target / 'en-US.ini')
    if runtime['NikioCam.exe']['sha256'] != fingerprint(host_hash) or plugin['sha256'] != fingerprint(plugin_hash):
        raise ValueError('Signed input differs from verified bytes')
    if digest(target / apk_name(version)) != apk['apk']:
        raise ValueError('Staged production APK changed')
    write_json(target / 'production-inputs.json', dict(ident, runtime=runtime, plugin=plugin, locale=locale,
               apk=apk['apk'], android_signer_sha256=fingerprint(apk['android_signer_sha256']),
               windows_signer_sha256=pin))


def package(root, target, sha, version, windows_pin, setup_hash):
    ident = identity(sha, version)
    inputs = read_json(target / 'production-inputs.json')
    if any(inputs.get(k) != v for k, v in ident.items()) or inputs.get('windows_signer_sha256') != fingerprint(windows_pin):
        raise ValueError('Sealed input identity mismatch')
    if inventory(target / 'host') != inputs['runtime'] or digest(target / 'camdroid-audio.dll') != inputs['plugin']:
        raise ValueError('Sealed installer inputs changed')
    if digest(target / 'en-US.ini') != inputs['locale']:
        raise ValueError('Sealed OBS locale changed')
    apk = target / apk_name(version)
    setup = target / setup_name(version)
    if digest(apk) != inputs['apk'] or digest(setup)['sha256'] != fingerprint(setup_hash):
        raise ValueError('Verified distribution bytes changed')
    files = {apk.name: apk, setup.name: setup, 'LICENSE': root / 'LICENSE',
             'camdroid-audio.dll': target / 'camdroid-audio.dll', 'en-US.ini': target / 'en-US.ini'}
    manifest = dict(ident, status='signed_candidate', device_test='pending',
                    windows_signed_files=['NikioCam.exe', 'camdroid-audio.dll', setup.name],
                    uninstaller_signing='unverified',
                    uninstaller_compiler_policy='signing_required',
                    installer_layout='versioned_side_by_side',
                    android_signer_sha256=fingerprint(inputs['android_signer_sha256']),
                    windows_signer_sha256=inputs['windows_signer_sha256'],
                    runtime=inputs['runtime'], plugin_input=inputs['plugin'], plugin_locale=inputs['locale'],
                    files={name: digest(path) for name, path in files.items()})
    if manifest['files'][apk.name] != inputs['apk'] or manifest['files'][setup.name]['sha256'] != fingerprint(setup_hash):
        raise ValueError('Distribution changed before packaging')
    if manifest['files']['camdroid-audio.dll'] != inputs['plugin'] or manifest['files']['en-US.ini'] != inputs['locale']:
        raise ValueError('OBS inputs changed before packaging')
    raw = json.dumps(manifest, sort_keys=True, indent=2).encode('utf-8')
    if len(raw) > MAX_RECEIPT:
        raise ValueError('Manifest too large')
    out = root / 'release' / 'production'
    out.mkdir(exist_ok=True)
    regular(out, True)
    with tempfile.TemporaryDirectory(prefix='.distribution-', dir=out) as folder:
        temp = Path(folder)
        archive = temp / 'NikioCam-SIGNED-CANDIDATE.zip'
        with zipfile.ZipFile(archive, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=1) as z:
            for name, path in files.items():
                z.write(path, name)
            z.writestr('manifest.json', raw)
        with zipfile.ZipFile(archive) as z:
            if len(z.namelist()) != len(files) + 1 or set(z.namelist()) != set(files) | {'manifest.json'} or z.read('manifest.json') != raw:
                raise ValueError('ZIP inventory mismatch')
            for name, expected in manifest['files'].items():
                h = hashlib.sha256()
                size = 0
                with z.open(name) as stream:
                    for chunk in iter(lambda: stream.read(CHUNK), b''):
                        h.update(chunk)
                        size += len(chunk)
                if dict(size=size, sha256=h.hexdigest()) != expected:
                    raise ValueError('ZIP byte mismatch')
        (temp / 'SHA256.txt').write_text(digest(archive)['sha256'] + '  ' + archive.name + '\n', encoding='ascii')
        dest = out / ('distribution-' + sha[:12] + '-' + temp.name.removeprefix('.distribution-'))
        if dest.exists():
            raise ValueError('Distribution destination exists')
        os.rename(temp, dest)
        return dest / archive.name


def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest='action', required=True)
    for action in ('prepare', 'seal', 'package'):
        q = sub.add_parser(action)
        q.add_argument('root', type=Path)
        q.add_argument('target', type=Path)
        q.add_argument('sha')
        q.add_argument('version')
        if action == 'prepare':
            for name in ('apk_dir', 'java', 'jar'):
                q.add_argument(name, type=Path)
        elif action == 'seal':
            q.add_argument('host_hash')
            q.add_argument('plugin_hash')
        else:
            q.add_argument('setup_hash')
    a = p.parse_args()
    try:
        if a.action == 'prepare':
            prepare(a.root, a.target, a.sha, a.version, a.apk_dir, a.java, a.jar, os.environ.get('NIKIO_RELEASE_CERT_SHA256'))
        elif a.action == 'seal':
            seal(a.target, a.sha, a.version, os.environ.get('NIKIO_WINDOWS_CERT_SHA256'), a.host_hash, a.plugin_hash)
        else:
            print(package(a.root, a.target, a.sha, a.version, os.environ.get('NIKIO_WINDOWS_CERT_SHA256'), a.setup_hash))
    except (OSError, ValueError, KeyError, TypeError):
        print('Production distribution gate failed: ' + a.action)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
