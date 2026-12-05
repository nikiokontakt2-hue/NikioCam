"""Recoverable local receiver publication and rollback. Never touch user settings."""
import argparse
import hashlib
import json
import os
import re
import stat
import subprocess
import uuid
from pathlib import Path
from obs_process_policy import tasklist_status, RECEIVER_BUSY

NAMES = ('NikioCam', 'NikioCam.previous', 'NikioCam.pending')
JOURNAL = 'NikioCam.transaction.json'


def exists(path):
    return os.path.lexists(path)


def regular(path, directory=False):
    info = path.lstat()
    if getattr(info, 'st_file_attributes', 0) & 0x400 or not (stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode)):
        raise ValueError('Unsafe runtime path')
    return info


def fingerprint(root):
    regular(root, True)
    files = {}
    seen = set()
    for folder, dirs, names in os.walk(root, onerror=lambda e: (_ for _ in ()).throw(e)):
        for name in dirs + names:
            path = Path(folder) / name
            rel = path.relative_to(root).as_posix()
            if rel.casefold() in seen or len(seen) >= 20000 or len(rel) > 500:
                raise ValueError('Invalid runtime inventory')
            seen.add(rel.casefold())
            before = regular(path, name in dirs)
            if name in dirs:
                files[rel] = None
                continue
            h = hashlib.sha256()
            size = 0
            with path.open('rb') as stream:
                for block in iter(lambda: stream.read(1024 * 1024), b''):
                    h.update(block)
                    size += len(block)
            after = regular(path)
            if size != before.st_size or size != after.st_size or before.st_mtime_ns != after.st_mtime_ns:
                raise ValueError('Runtime changed during verification')
            files[rel] = [size, h.hexdigest()]
    if not files.get('NikioCam.exe'):
        raise ValueError('Receiver executable missing')
    return hashlib.sha256(json.dumps(files, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def state(root, archive):
    return tuple(fingerprint(root / name) if exists(root / name) else None for name in (*NAMES, archive))


def save_plan(root, plan):
    path = root / JOURNAL
    if exists(path):
        raise ValueError('Pending transaction')
    temp = root / (JOURNAL + '.' + uuid.uuid4().hex + '.tmp')
    with temp.open('x', encoding='utf-8') as stream:
        json.dump(plan, stream)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temp, path)


def read_plan(root):
    path = root / JOURNAL
    regular(path)
    with path.open('rb') as stream:
        raw = stream.read(4097)
    if len(raw) > 4096:
        raise ValueError('Oversized transaction')
    plan = json.loads(raw)
    if not isinstance(plan, dict) or set(plan) != {'action', 'current', 'previous', 'candidate', 'archive'}:
        raise ValueError('Invalid transaction')
    if plan['action'] not in ('publish', 'rollback') or not isinstance(plan['archive'], str) or not re.fullmatch(r'NikioCam.archive-[0-9a-f]{32}', plan['archive']):
        raise ValueError('Invalid transaction action')
    for key in ('current', 'previous', 'candidate'):
        value = plan[key]
        if value is not None and (not isinstance(value, str) or not re.fullmatch('[0-9a-f]{64}', value)):
            raise ValueError('Invalid transaction fingerprint')
    if plan['action'] == 'rollback' and (not plan['current'] or not plan['previous'] or plan['candidate'] is not None):
        raise ValueError('Invalid rollback')
    if plan['action'] == 'publish' and (not plan['candidate'] or (plan['previous'] and not plan['current'])):
        raise ValueError('Invalid publication')
    return plan


def resume(root, idle, move=os.rename):
    plan = read_plan(root)
    cur, old, new, archive = (plan[k] for k in ('current', 'previous', 'candidate', 'archive'))
    if plan['action'] == 'publish':
        initial = (cur, old, new, None)
        transitions = []
        if old is not None:
            transitions.append((initial, NAMES[1], archive))
        if cur is not None:
            transitions.append(((cur, None, new, old), NAMES[0], NAMES[1]))
        transitions.append(((None, cur, new, old), NAMES[2], NAMES[0]))
        final = (new, cur, None, old)
    else:
        transitions = [((cur, old, None, None), NAMES[0], NAMES[2]),
                       ((None, old, cur, None), NAMES[1], NAMES[0]),
                       ((old, None, cur, None), NAMES[2], NAMES[1])]
        final = (old, cur, None, None)
    actual = state(root, archive)
    for expected, src, dest in transitions:
        if actual == expected:
            if not idle():
                return 'deferred'
            if exists(root / dest):
                raise ValueError('Unexpected destination')
            move(root / src, root / dest)
            actual = state(root, archive)
    if actual != final:
        raise ValueError('Runtime differs from transaction; copies preserved')
    (root / JOURNAL).unlink()
    return 'restored' if plan['action'] == 'rollback' else 'published'


def recover(root, idle, move=os.rename):
    regular(root, True)
    if exists(root / JOURNAL):
        return resume(root, idle, move)
    current, previous, pending = (root / n for n in NAMES)
    if exists(pending):
        fingerprint(pending)
        if not idle():
            return 'deferred'
        archive = root / ('NikioCam.archive-' + uuid.uuid4().hex)
        if exists(archive):
            raise ValueError('Archive exists')
        move(pending, archive)
    if not exists(current) and exists(previous):
        fingerprint(previous)
        if not idle():
            return 'deferred'
        move(previous, current)
        return 'restored'
    return 'unchanged'


def publish(root, candidate, idle, move=os.rename):
    if recover(root, idle, move) == 'deferred':
        return 'deferred'
    new = fingerprint(candidate)
    current, previous, pending = (root / n for n in NAMES)
    cur = fingerprint(current) if exists(current) else None
    old = fingerprint(previous) if exists(previous) else None
    if not idle():
        return 'deferred'
    if exists(pending):
        raise ValueError('Pending runtime')
    move(candidate, pending)
    if fingerprint(pending) != new:
        raise ValueError('Candidate changed')
    save_plan(root, dict(action='publish', current=cur, previous=old, candidate=new,
                         archive='NikioCam.archive-' + uuid.uuid4().hex))
    return resume(root, idle, move)


def rollback(root, idle, move=os.rename):
    regular(root, True)
    if exists(root / JOURNAL) or exists(root / NAMES[2]):
        raise ValueError('Recover interrupted transaction before rollback')
    cur, old = (fingerprint(root / n) for n in NAMES[:2])
    if not idle():
        return 'deferred'
    if cur == old:
        return 'unchanged'
    save_plan(root, dict(action='rollback', current=cur, previous=old, candidate=None,
                         archive='NikioCam.archive-' + uuid.uuid4().hex))
    return resume(root, idle, move)


def idle():
    result = subprocess.run(['tasklist.exe', '/FO', 'CSV', '/NH'], capture_output=True,
                            text=True, timeout=15, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    status = tasklist_status(result.stdout, RECEIVER_BUSY) if result.returncode == 0 else 'unknown'
    if status == 'unknown':
        raise ValueError('Windows process inventory unavailable')
    return status == 'idle'


def main():
    p = argparse.ArgumentParser()
    p.add_argument('action', choices=('publish', 'recover', 'rollback', 'idle'))
    p.add_argument('root', type=Path)
    p.add_argument('candidate', type=Path, nargs='?')
    args = p.parse_args()
    try:
        if args.action == 'idle':
            return 0 if idle() else 75
        if args.action == 'publish':
            if args.candidate is None:
                raise ValueError('Candidate required')
            result = publish(args.root, args.candidate, idle)
        else:
            result = (recover if args.action == 'recover' else rollback)(args.root, idle)
        print('Receiver transaction: ' + result)
        return 75 if result == 'deferred' else 0
    except (OSError, ValueError, TypeError, subprocess.SubprocessError, UnicodeError):
        print('Receiver transaction failed; existing copies preserved.')
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
