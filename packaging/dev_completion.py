"""Mandatory local DEV completion record, independent of diagnostic delivery."""
import argparse
import hashlib
import json
import os
import re
import stat
import tempfile
from pathlib import Path


MAX_JSON = 8 * 1024 * 1024


def load(path):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 0x400:
        raise ValueError('Invalid DEV evidence file')
    with path.open('rb') as stream:
        raw = stream.read(MAX_JSON + 1)
    if len(raw) > MAX_JSON:
        raise ValueError('DEV evidence too large')
    obj = json.loads(raw.decode('utf-8-sig'))
    if not isinstance(obj, dict):
        raise ValueError('Invalid DEV evidence')
    return obj, hashlib.sha256(raw).hexdigest()


def expected(root, sha, version, manifest_name):
    if not re.fullmatch(r'[0-9a-f]{40}', sha) or not re.fullmatch(r'\d{1,3}\.\d{1,3}\.\d{1,3}-nikio', version):
        raise ValueError('Invalid DEV identity')
    if not re.fullmatch(r'build-\d{8}-\d{6}-\d{3}\.json', manifest_name):
        raise ValueError('Invalid DEV manifest name')
    release = root / 'release'
    receipt, rh = load(release / 'dev-integrity.json')
    manifest, mh = load(release / manifest_name)
    if receipt.get('sha') != sha or receipt.get('version') != version or manifest.get('git_head') != sha or manifest.get('version') != version or manifest.get('tracked_changes') is not False:
        raise ValueError('DEV evidence identity mismatch')
    for key, actual in (('apk', receipt['apk']), ('exe', receipt['runtime']['NikioCam.exe'])):
        value = actual['sha256']
        if not isinstance(value, str) or not re.fullmatch(r'[0-9a-f]{64}', value) or manifest[key]['sha256'].lower() != value:
            raise ValueError('DEV artifact hash mismatch')
    return dict(sha=sha, version=version, mode='DEV', stage='manifest', result='success', code=0,
                manifest=manifest_name, manifest_sha256=mh, integrity_sha256=rh)


def publish(root, sha, version, manifest_name):
    record = expected(root, sha, version, manifest_name)
    release = root / 'release'
    fd, name = tempfile.mkstemp(prefix='.dev-completion-', dir=release)
    temp = Path(name)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            json.dump(record, stream, sort_keys=True)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, release / 'last-success-DEV.json')
    finally:
        temp.unlink(missing_ok=True)
    return record


def verify(root, sha, version):
    record, _ = load(root / 'release/last-success-DEV.json')
    if record != expected(root, sha, version, record.get('manifest', '')):
        raise ValueError('DEV completion record mismatch')
    return record


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=('publish', 'verify'))
    parser.add_argument('root', type=Path)
    parser.add_argument('sha')
    parser.add_argument('version')
    parser.add_argument('manifest', nargs='?')
    args = parser.parse_args()
    try:
        if args.action == 'publish':
            publish(args.root, args.sha, args.version, args.manifest or '')
        else:
            verify(args.root, args.sha, args.version)
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        print('Mandatory DEV completion gate failed.')
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
