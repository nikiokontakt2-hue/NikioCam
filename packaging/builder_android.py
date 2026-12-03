"""Explicit builder deployment of a verified DEV APK to an idle USB phone."""
import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from update_guard import pair, reservation, load_pair, MIN_GUARD_VERSION


class Deferred(RuntimeError):
    pass

PACKAGE = 'com.wificamobs.app'


def signer(output):
    matches = re.findall(r'^Signer #\d+ certificate SHA-256 digest: ([0-9a-fA-F]{64})\s*$', output, re.M)
    if len(matches) != 1:
        raise ValueError('Expected exactly one verified APK signer')
    return matches[0].lower()


def installed_version(output):
    codes = set(re.findall(r'^\s*versionCode=(\d+)\b', output, re.M))
    if len(codes) != 1:
        raise ValueError('Unknown installed version')
    return int(codes.pop())


def base_path(output):
    paths = [line[8:] for line in output.splitlines() if line.startswith('package:')]
    if len(paths) != 1 or not re.fullmatch(r'/[A-Za-z0-9_./~+=-]+/base\.apk', paths[0]):
        raise ValueError('Unsupported installed APK layout')
    return paths[0]


def command(*args, timeout=30):
    result = subprocess.run(list(map(str, args)), capture_output=True, text=True,
                            encoding='utf-8', errors='replace', timeout=timeout,
                            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    if result.returncode:
        raise ValueError('Local tool returned an error; no automatic retry')
    return result.stdout.strip()


def deploy(root, sha, version, code, java, jar, automatic=False, release=False):
    from release_integrity import read_json, digest, sources
    sys.path.insert(0, str(root / 'windows/receiver'))
    from usb_transport import find_adb, _run
    from local_apk import install_update
    if release:
        adb = find_adb()
        run = lambda *args: _run(adb, *args)
        serial = run('-d', 'get-serialno').strip()
        value = pair(root / 'release/android-pair.json', serial)
        if not reservation(run, value, 'RELEASE'):
            raise ValueError('Reservation release not confirmed')
        print('Android reservation released; camera not started.')
        return
    dev = read_json(root / 'release/last-success-DEV.json')
    expected = dict(sha=sha, version=version, mode='DEV', stage='manifest', result='success', code=0)
    if any(dev.get(k) != v for k, v in expected.items()):
        raise ValueError('Current successful DEV build required')
    receipt = read_json(root / 'release/dev-integrity.json')
    if receipt.get('sha') != sha or receipt.get('version') != version:
        raise ValueError('Stale DEV integrity receipt')
    _, apk = sources(root, version)
    adb = find_adb()
    run = lambda *args: _run(adb, *args)
    try:
        serial = run('-d', 'get-serialno').strip()
    except RuntimeError as exc:
        raise Deferred('USB phone unavailable') from exc
    if not serial or serial == 'unknown':
        raise Deferred('USB phone unavailable')
    binding = root / 'release/android-pair.json'
    existing = load_pair(binding)
    if existing is not None and existing['serial'] != serial:
        raise Deferred('Paired phone not connected')
    if automatic and existing is None:
        raise Deferred('Manual pairing required')
    target = ('-s', serial, 'shell')
    old = installed_version(run(*target, 'dumpsys', 'package', PACKAGE))
    if automatic and old < MIN_GUARD_VERSION:
        raise Deferred('Manual bootstrap to guarded APK required')
    if old > code:
        raise ValueError('Downgrade refused')
    with tempfile.TemporaryDirectory(prefix='nikio-apk-') as tmp:
        candidate = Path(tmp) / 'candidate.apk'
        current = Path(tmp) / 'installed.apk'
        shutil.copyfile(apk, candidate)
        if digest(candidate) != receipt.get('apk'):
            raise ValueError('APK integrity mismatch')
        path = base_path(run(*target, 'pm', 'path', PACKAGE))
        command(adb, '-s', serial, 'pull', path, current, timeout=120)
        def verify(path):
            return signer(command(java, '-jar', jar, 'verify', '--print-certs', path, timeout=120))
        if verify(candidate) != verify(current):
            raise ValueError('APK signing certificate differs; existing app preserved')
        value = pair(binding, serial, explicit=not automatic)
        if old == code:
            if digest(candidate) != digest(current):
                raise ValueError('Same version but different APK; refusing replacement')
            print('Android already up to date (verified).')
            return
        if installed_version(run(*target, 'dumpsys', 'package', PACKAGE)) != old:
            raise ValueError('Installed version changed during verification')
        if old >= MIN_GUARD_VERSION:
            if not reservation(run, value, 'RESERVE'):
                raise Deferred('Idle update reservation not granted')
        else:
            # One explicit bootstrap from the legacy APK; no unattended installation.
            status = run(*target, 'am', 'broadcast', '--receiver-foreground',
                         '-a', PACKAGE + '.USB_STATUS', '-p', PACKAGE)
            if not re.search(r'\bresult=18\b', status):
                raise Deferred('Legacy camera not confirmed idle')
        # Never release the reservation on an ambiguous install outcome.
        if digest(candidate) != receipt.get('apk'):
            raise ValueError('APK changed before installation')
        install_update(adb, run, candidate, serial)
        if run('-d', 'get-serialno').strip() != serial:
            raise ValueError('USB phone changed after installation')
        if installed_version(run(*target, 'dumpsys', 'package', PACKAGE)) != code:
            raise ValueError('Installation outcome not confirmed; inspect phone')
        installed = Path(tmp) / 'updated.apk'
        updated_path = base_path(run(*target, 'pm', 'path', PACKAGE))
        command(adb, '-s', serial, 'pull', updated_path, installed, timeout=120)
        if digest(installed) != receipt.get('apk'):
            raise ValueError('Installed APK differs from verified DEV')
        if (run('-d', 'get-serialno').strip() != serial
                or installed_version(run(*target, 'dumpsys', 'package', PACKAGE)) != code
                or base_path(run(*target, 'pm', 'path', PACKAGE)) != updated_path):
            raise ValueError('Installed package changed during verification')
        print('Android update verified; camera not started.')


def main():
    p = argparse.ArgumentParser()
    p.add_argument('root', type=Path)
    p.add_argument('sha')
    p.add_argument('version')
    p.add_argument('code', type=int)
    p.add_argument('java', type=Path)
    p.add_argument('jar', type=Path)
    p.add_argument('--automatic', action='store_true')
    p.add_argument('--release', action='store_true')
    args = p.parse_args()
    try:
        deploy(**vars(args))
    except Deferred as exc:
        print('Android deferred: ' + str(exc))
        return 75
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as exc:
        # Never publish raw ADB output, paths, or phone serials.
        print('Android update blocked or unconfirmed: ' + type(exc).__name__)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
