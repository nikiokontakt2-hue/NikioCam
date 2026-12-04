"""Local candidate packaging. Hashes prove byte integrity, not publisher identity."""
import argparse
import hashlib
import json
import os
import re
import shutil
import stat
import tempfile
import zipfile
from pathlib import Path

CHUNK = 1024 * 1024
MAX_FILES = 20000
MAX_RECEIPT = 8 * CHUNK


def identity(sha, version):
    if not re.fullmatch(r'[0-9a-f]{40}', sha) or not re.fullmatch(r'\d{1,3}\.\d{1,3}\.\d{1,3}-nikio', version):
        raise ValueError('Invalid source identity')
    return dict(sha=sha, version=version)


def regular(path, directory=False):
    info = path.lstat()
    if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 0x400:
        raise ValueError('Links/reparse points are not supported')
    if not (stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode)):
        raise ValueError('Unexpected file type')
    return info


def digest(path):
    before = regular(path)
    h = hashlib.sha256()
    size = 0
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(CHUNK), b''):
            size += len(chunk)
            h.update(chunk)
    after = regular(path)
    if size != before.st_size or size != after.st_size or before.st_mtime_ns != after.st_mtime_ns:
        raise ValueError('File changed while hashing')
    return dict(size=size, sha256=h.hexdigest())


def inventory(root):
    regular(root, True)
    files = {}
    seen = set()
    for folder, dirs, names in os.walk(root, onerror=lambda exc: (_ for _ in ()).throw(exc)):
        base = Path(folder)
        for name in dirs + names:
            path = base / name
            rel = path.relative_to(root).as_posix()
            key = rel.casefold()
            if key in seen or len(rel) > 500 or len(seen) >= MAX_FILES:
                raise ValueError('Invalid runtime inventory')
            seen.add(key)
            if name in dirs:
                regular(path, True)
            else:
                files[rel] = digest(path)
    if 'NikioCam.exe' not in files:
        raise ValueError('Receiver missing')
    return files


def read_json(path):
    regular(path)
    with path.open('rb') as stream:
        raw = stream.read(MAX_RECEIPT + 1)
    if len(raw) > MAX_RECEIPT:
        raise ValueError('Receipt too large')
    return json.loads(raw.decode('utf-8-sig'))


def write_json(path, value):
    data = json.dumps(value, sort_keys=True, indent=2).encode('utf-8')
    if len(data) > MAX_RECEIPT:
        raise ValueError('Receipt too large')
    tmp = path.with_suffix('.tmp')
    tmp.write_bytes(data)
    os.replace(tmp, path)


def sources(root, version):
    return (root / 'windows/receiver/dist/NikioCam',
            root / 'release' / ('NikioCam-Android-v' + version + '-debug.apk'))


def receipt(root, sha, version):
    host, apk = sources(root, version)
    return dict(identity(sha, version), runtime=inventory(host), apk=digest(apk))


def record(root, sha, version):
    write_json(root / 'release/dev-integrity.json', receipt(root, sha, version))


def verify_dev(root, sha, version):
    ident = identity(sha, version)
    dev = read_json(root / 'release/last-success-DEV.json')
    if not all(dev.get(k) == v for k, v in dict(ident, mode='DEV', stage='manifest', result='success', code=0).items()):
        raise ValueError('Current DEV success required')
    expected = read_json(root / 'release/dev-integrity.json')
    if expected != receipt(root, sha, version):
        raise ValueError('DEV files differ from recorded inventory')
    return expected


def stage(root, target, sha, version):
    expected = verify_dev(root, sha, version)
    host, apk = sources(root, version)
    regular(target, True)
    if any(target.iterdir()):
        raise ValueError('Stage must be empty')
    # Copy only verified inventory paths, derived from the actual tree above.
    for rel in expected['runtime']:
        dest = target / 'host' / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(host / rel, dest)
    shutil.copyfile(apk, target / apk.name)
    if inventory(target / 'host') != expected['runtime'] or digest(target / apk.name) != expected['apk']:
        raise ValueError('Snapshot differs from DEV receipt')
    write_json(target / 'dev-receipt.json', expected)


def package(root, target, sha, version):
    ident = identity(sha, version)
    expected = read_json(target / 'dev-receipt.json')
    if any(expected.get(k) != v for k, v in ident.items()) or inventory(target / 'host') != expected['runtime']:
        raise ValueError('Staged runtime changed')
    apk_name = 'NikioCam-Android-v' + version + '-debug.apk'
    setup_name = 'NikioCam-Setup-v' + version.removesuffix('-nikio') + '.exe'
    if digest(target / apk_name) != expected['apk']:
        raise ValueError('Staged APK changed')
    files = {name: target / name for name in (apk_name, setup_name)}
    files['LICENSE'] = root / 'LICENSE'
    manifest = dict(ident, status='incomplete', android_signing='debug', windows_signing='unverified',
                    device_test='pending', files={name: digest(path) for name, path in files.items()},
                    plugin_input=digest(target / 'camdroid-audio.dll'), runtime=expected['runtime'])
    manifest_bytes = json.dumps(manifest, sort_keys=True, indent=2).encode('utf-8')
    if len(manifest_bytes) > MAX_RECEIPT:
        raise ValueError('Manifest too large')
    out = root / 'release' / 'candidates'
    out.mkdir(exist_ok=True)
    regular(out, True)
    dest = Path(tempfile.mkdtemp(prefix='candidate-' + sha[:12] + '-', dir=out))
    try:
        temp = dest / 'candidate.tmp'
        with zipfile.ZipFile(temp, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=1) as z:
            for name, path in files.items():
                z.write(path, name)
            z.writestr('manifest.json', manifest_bytes)
        with zipfile.ZipFile(temp) as z:
            if set(z.namelist()) != set(files) | {'manifest.json'} or z.read('manifest.json') != manifest_bytes:
                raise ValueError('ZIP manifest mismatch')
            for name, info in manifest['files'].items():
                h = hashlib.sha256()
                size = 0
                with z.open(name) as stream:
                    for chunk in iter(lambda: stream.read(CHUNK), b''):
                        h.update(chunk)
                        size += len(chunk)
                if dict(size=size, sha256=h.hexdigest()) != info:
                    raise ValueError('ZIP integrity mismatch')
        final = dest / 'NikioCam-CANDIDATE.zip'
        checksum = digest(temp)['sha256']
        (dest / 'SHA256.txt').write_text(checksum + '  ' + final.name + '\n', encoding='ascii')
        os.replace(temp, final)
        return final
    except Exception:
        shutil.rmtree(dest)
        raise


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=('record', 'verify', 'stage', 'package'))
    parser.add_argument('root', type=Path)
    parser.add_argument('sha')
    parser.add_argument('version')
    parser.add_argument('target', type=Path, nargs='?')
    args = parser.parse_args()
    if args.action == 'record':
        record(args.root, args.sha, args.version)
    elif args.action == 'verify':
        verify_dev(args.root, args.sha, args.version)
    elif args.action == 'stage':
        stage(args.root, args.target, args.sha, args.version)
    else:
        print(package(args.root, args.target, args.sha, args.version))


if __name__ == '__main__':
    main()
