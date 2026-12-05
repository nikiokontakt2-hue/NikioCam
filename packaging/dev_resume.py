"""Local same-SHA checkpoint. Never substitutes for mandatory DEV completion."""
import argparse
import json
from pathlib import Path
import re
from release_integrity import identity, digest, regular, read_json, write_json, sources
from host_transaction import fingerprint
from builder_test_evidence import normalize_evidence

BASE_SUITES = ('android', 'deployment')
HOST_SUITES = ('reporter', 'receiver')
POINTER = 'dev-resume.json'


def evidence(root, directory, suites):
    release = root / 'release'
    regular(release, True)
    if directory.parent != release or not re.fullmatch(r'build-tests-\d{8}-\d{6}-\d{3}', directory.name):
        raise ValueError('Invalid checkpoint directory')
    regular(directory, True)
    result = {}
    for name in suites:
        path = directory / (name + '.json')
        value = normalize_evidence({name: read_json(path)}).get(name)
        if not value or not value['successful'] or value['run'] <= value['skipped']:
            raise ValueError('Incomplete test evidence')
        result[name] = digest(path)
    return result


def base_record(root, sha, version, directory):
    _, apk = sources(root, version)
    return dict(identity(sha, version), directory=directory.name, apk=digest(apk),
                tests=evidence(root, directory, BASE_SUITES))


def record(root, sha, version, directory):
    value = base_record(root, sha, version, directory)
    write_json(root / 'release' / POINTER, value)


def find(root, sha, version):
    value = read_json(root / 'release' / POINTER)
    name = value['directory']
    if not isinstance(name, str) or not re.fullmatch(r'build-tests-\d{8}-\d{6}-\d{3}', name):
        raise ValueError('Invalid checkpoint name')
    directory = root / 'release' / name
    if value != base_record(root, sha, version, directory):
        raise ValueError('Checkpoint differs from tested inputs')
    return directory


def candidate_paths(root, version):
    host, _ = sources(root, version)
    return host, root / 'windows/receiver/build/nikio-stage/NikioCam'


def host_record(root, sha, version, directory):
    if find(root, sha, version) != directory:
        raise ValueError('Checkpoint is not current')
    _, stage = candidate_paths(root, version)
    value = dict(identity(sha, version), fingerprint=fingerprint(stage),
                 tests=evidence(root, directory, HOST_SUITES))
    write_json(directory / 'host-candidate.json', value)


def host_check(root, sha, version, directory):
    if find(root, sha, version) != directory:
        raise ValueError('Checkpoint is not current')
    value = read_json(directory / 'host-candidate.json')
    expected = dict(identity(sha, version), tests=evidence(root, directory, HOST_SUITES))
    if not isinstance(value, dict) or set(value) != set(expected) | {'fingerprint'} or any(value[k] != v for k, v in expected.items()):
        raise ValueError('Host checkpoint differs')
    if not isinstance(value['fingerprint'], str) or not re.fullmatch('[a-f0-9]{64}', value['fingerprint']):
        raise ValueError('Invalid fingerprint')
    installed, stage = candidate_paths(root, version)
    for label, path in (('installed', installed), ('stage', stage)):
        if path.exists() and fingerprint(path) == value['fingerprint']:
            return label
    return 'none'


def main():
    p = argparse.ArgumentParser()
    p.add_argument('action', choices=('record', 'find', 'host-record', 'host-check'))
    p.add_argument('root', type=Path)
    p.add_argument('sha')
    p.add_argument('version')
    p.add_argument('directory', nargs='?', type=Path)
    a = p.parse_args()
    try:
        if a.action == 'record':
            record(a.root, a.sha, a.version, a.directory)
        elif a.action == 'find':
            print(find(a.root, a.sha, a.version).name)
        elif a.action == 'host-record':
            host_record(a.root, a.sha, a.version, a.directory)
        else:
            print(host_check(a.root, a.sha, a.version, a.directory))
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        # Missing or changed evidence requires a full rebuild, never PASS.
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
