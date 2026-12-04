"""Read-only acceptance of a locally built signed distribution and installed files.

The local manifest binds the expected bytes; independent pins authenticate binaries.
This does not certify the manifest as a signed document or prove hardware acceptance.
"""
import argparse
import hashlib
import json
import os
import re
import stat
import subprocess
import tempfile
import zipfile
from pathlib import Path

CHUNK = 1024 * 1024
MAX_MANIFEST = 8 * CHUNK
MAX_PACKAGE_FILE = 4 * 1024 * CHUNK


def pin(value):
    if not isinstance(value, str) or not re.fullmatch(r'[0-9a-fA-F]{64}', value):
        raise ValueError('Missing independent SHA256 pin')
    return value.lower()


def regular(path, directory=False):
    info = path.lstat()
    if not (stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode)) or getattr(info, 'st_file_attributes', 0) & 0x400:
        raise ValueError('Unexpected file or reparse point')
    return info


def plain_parents(path):
    for parent in path.absolute().parents:
        regular(parent, True)


def digest(path):
    before = regular(path)
    h = hashlib.sha256()
    size = 0
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(CHUNK), b''):
            h.update(chunk)
            size += len(chunk)
    after = regular(path)
    if size != before.st_size or size != after.st_size or before.st_mtime_ns != after.st_mtime_ns:
        raise ValueError('File changed during verification')
    return dict(size=size, sha256=h.hexdigest())


def expected_digest(value):
    if not isinstance(value, dict) or set(value) != {'size', 'sha256'} or type(value['size']) is not int or not 0 <= value['size'] <= MAX_PACKAGE_FILE or pin(value['sha256']) != value['sha256']:
        raise ValueError('Invalid file inventory')
    return value


def safe_relative(name):
    if not isinstance(name, str) or not name or len(name) > 500 or any(ord(c) < 32 or c in '\\:<>"|?*' for c in name):
        raise ValueError('Unsafe runtime path')
    parts = name.split('/')
    if any(not p or p in ('.', '..') or p.endswith(('.', ' ')) or p.split('.')[0].upper() in {'CON', 'PRN', 'AUX', 'NUL', *(f'COM{i}' for i in range(1, 10)), *(f'LPT{i}' for i in range(1, 10))} for p in parts):
        raise ValueError('Unsafe runtime path')
    return parts


def check_file(path, expected, verifier=None):
    plain_parents(path)
    if digest(path) != expected_digest(expected):
        raise ValueError('Artifact differs from local release manifest')
    if verifier is not None:
        verifier(path)
        if digest(path) != expected:
            raise ValueError('Artifact changed during signature verification')


def audit(archive, installed, plugin, sha, version, apk_pin, windows_pin, apk_verify, windows_verify):
    if not re.fullmatch(r'[0-9a-f]{40}', sha) or not re.fullmatch(r'\d{1,3}\.\d{1,3}\.\d{1,3}-nikio', version):
        raise ValueError('Invalid release identity')
    apk_pin, windows_pin = pin(apk_pin), pin(windows_pin)
    apk_name = 'NikioCam-Android-v' + version + '-release.apk'
    setup_name = 'NikioCam-Setup-v' + version.removesuffix('-nikio') + '.exe'
    names = {apk_name, setup_name, 'LICENSE', 'manifest.json', 'camdroid-audio.dll', 'en-US.ini'}
    plain_parents(archive)
    regular(archive)
    plain_parents(installed)
    regular(installed, True)
    # Never extract arbitrary names from a ZIP, or execute its contents.
    with tempfile.TemporaryDirectory(prefix='nikio-release-audit-') as tmp, zipfile.ZipFile(archive) as z:
        if len(z.infolist()) != len(names) or set(z.namelist()) != names:
            raise ValueError('Unexpected package inventory')
        if z.getinfo('manifest.json').file_size > MAX_MANIFEST:
            raise ValueError('Manifest too large')
        manifest = json.loads(z.read('manifest.json').decode('utf-8'))
        required = dict(sha=sha, version=version, status='signed_candidate', android_signer_sha256=apk_pin,
                        windows_signer_sha256=windows_pin, uninstaller_compiler_policy='signing_required')
        if not isinstance(manifest, dict) or any(manifest.get(k) != v for k, v in required.items()):
            raise ValueError('Release manifest identity mismatch')
        files = manifest['files']
        if not isinstance(files, dict) or set(files) != names - {'manifest.json'}:
            raise ValueError('Unexpected manifest inventory')
        if files['camdroid-audio.dll'] != manifest['plugin_input'] or files['en-US.ini'] != manifest['plugin_locale']:
            raise ValueError('OBS manifest inventory mismatch')
        for name in sorted(files):
            expected = expected_digest(files[name])
            if z.getinfo(name).file_size != expected['size']:
                raise ValueError('Package size mismatch')
            dest = Path(tmp) / name
            with z.open(name) as src, dest.open('xb') as dst:
                for block in iter(lambda: src.read(CHUNK), b''):
                    dst.write(block)
            check_file(dest, expected, apk_verify if name == apk_name else windows_verify if name in (setup_name, 'camdroid-audio.dll') else None)
        runtime = manifest['runtime']
        if not isinstance(runtime, dict) or 'NikioCam.exe' not in runtime or not 1 <= len(runtime) <= 20000:
            raise ValueError('Missing runtime inventory')
        seen = set()
        for name, info in runtime.items():
            parts = safe_relative(name)
            folded = name.casefold()
            if folded in seen or re.fullmatch(r'unins\d{3}\.(exe|dat|msg)', folded):
                raise ValueError('Conflicting runtime inventory')
            seen.add(folded)
            check_file(installed.joinpath(*parts), info, windows_verify if name == 'NikioCam.exe' else None)
        # Only known Inno uninstall entries may be outside the sealed runtime.
        found = []
        actual = set()
        for folder, dirs, filenames in os.walk(installed, onerror=lambda exc: (_ for _ in ()).throw(exc)):
            base = Path(folder)
            for name in dirs:
                regular(base / name, True)
            for name in filenames:
                path = base / name
                regular(path)
                rel = path.relative_to(installed).as_posix().casefold()
                if rel in actual:
                    raise ValueError('Duplicate installed path')
                actual.add(rel)
                if rel not in seen:
                    if not re.fullmatch(r'unins\d{3}\.(exe|dat|msg)', rel):
                        raise ValueError('Unexpected installed runtime file')
                    if rel.endswith('.exe'):
                        found.append(path)
        if len(found) != 1 or not seen.issubset(actual):
            raise ValueError('Missing or ambiguous installed uninstaller')
        uninstaller = found[0]
        regular(uninstaller.with_suffix('.dat'))
        if actual - seen - {uninstaller.name.casefold(), uninstaller.with_suffix('.dat').name.casefold(), uninstaller.with_suffix('.msg').name.casefold()}:
            raise ValueError('Conflicting uninstall files')
        check_file(uninstaller, digest(uninstaller), windows_verify)
        check_file(plugin, manifest['plugin_input'], windows_verify)
        check_file(plugin.parent.parent.parent / 'data/locale/en-US.ini', manifest['plugin_locale'])
    return dict(sha=sha, version=version, status='installed_files_verified', device_test='pending')


def main():
    p = argparse.ArgumentParser()
    for name in ('archive', 'installed', 'plugin'):
        p.add_argument(name, type=Path)
    p.add_argument('sha')
    p.add_argument('version')
    p.add_argument('java', type=Path)
    p.add_argument('jar', type=Path)
    p.add_argument('powershell', type=Path)
    a = p.parse_args()
    try:
        apk_pin = pin(os.environ.get('NIKIO_RELEASE_CERT_SHA256'))
        windows_pin = pin(os.environ.get('NIKIO_WINDOWS_CERT_SHA256'))
        def apk_verify(path):
            result = subprocess.run([str(a.java), '-jar', str(a.jar), 'verify', '--print-certs', str(path)], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=120)
            matches = re.findall(r'^Signer #\d+ certificate SHA-256 digest: ([0-9a-fA-F]{64})\s*$', result.stdout, re.M)
            if result.returncode or len(matches) != 1 or matches[0].lower() != apk_pin:
                raise ValueError('APK signer verification failed')
        def windows_verify(path):
            script = Path(__file__).with_name('verify_windows_signature.ps1')
            result = subprocess.run([str(a.powershell), '-NoProfile', '-NonInteractive', '-File', str(script), '-Path', str(path)], capture_output=True, timeout=120)
            if result.returncode:
                raise ValueError('Windows signature verification failed')
        print(json.dumps(audit(a.archive, a.installed, a.plugin, a.sha, a.version, apk_pin, windows_pin, apk_verify, windows_verify)))
    except (OSError, ValueError, TypeError, KeyError, AttributeError, zipfile.BadZipFile, subprocess.SubprocessError):
        print('Installed RELEASE audit failed; no acceptance granted.')
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
