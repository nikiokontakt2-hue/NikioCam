"""Explicit OBS rollback, resumable directory swap, and shared install lock."""
import json
import os
import re
import stat
import uuid
from contextlib import contextmanager


class Busy(RuntimeError):
    pass


def exists(path):
    return os.path.lexists(path)


def plain_file(path):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 0x400:
        raise ValueError('Unsafe transaction file')


@contextmanager
def deployment_lock(root):
    path = root / 'nikio-plugin.lock'
    if exists(path):
        plain_file(path)
    with path.open('a+b') as stream:
        if os.name == 'nt':
            import msvcrt
            stream.seek(0)
            try:
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError as exc:
                raise Busy('Another OBS deployment is active') from exc
        else:
            import fcntl
            try:
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise Busy('Another OBS deployment is active') from exc
        yield


def rollback_paths(root):
    return root / 'nikio-rollback.json', root / 'nikio-rollback-swap'


def pending(root):
    return any(exists(p) for p in rollback_paths(root))


def write_plan(journal, before, previous):
    temp = journal.with_name(journal.name + '.' + uuid.uuid4().hex + '.tmp')
    with temp.open('x', encoding='utf-8') as stream:
        json.dump({'before': before, 'previous': previous}, stream)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temp, journal)


def read_plan(journal, files):
    plain_file(journal)
    if journal.stat().st_size > 8192:
        raise ValueError('Oversized rollback journal')
    data = json.loads(journal.read_text(encoding='utf-8'))
    if not isinstance(data, dict) or set(data) != {'before', 'previous'}:
        raise ValueError('Invalid rollback journal')
    for value in data.values():
        if (not isinstance(value, dict) or set(value) != set(files)
                or any(not isinstance(h, str) or not re.fullmatch(r'[0-9a-f]{64}', h) for h in value.values())):
            raise ValueError('Invalid rollback inventory')
    if data['before'] == data['previous']:
        raise ValueError('Ambiguous rollback journal')
    return data['before'], data['previous']


def resume(root, target, backup, inventory, files, idle, move):
    journal, swap = rollback_paths(root)
    before, previous = read_plan(journal, files)
    def state():
        return tuple(inventory(p) if exists(p) else None for p in (target, backup, swap))
    moves = [((before, previous, None), target, swap),
             ((None, previous, before), backup, target),
             ((previous, None, before), swap, backup)]
    for expected, src, dest in moves:
        if state() == expected:
            if not idle():
                return 'deferred'
            move(src, dest)
    if state() != (previous, before, None):
        raise ValueError('Rollback state differs from journal; files preserved')
    journal.unlink()
    return 'restored'


def recover(root, target, backup, stage, inventory, files, idle, move=os.rename):
    journal, swap = rollback_paths(root)
    if not idle():
        return 'deferred'
    if exists(journal):
        if exists(stage):
            raise ValueError('Conflicting install stage; manual recovery required')
        return resume(root, target, backup, inventory, files, idle, move)
    if exists(swap):
        raise ValueError('Rollback swap without journal; files preserved')
    if exists(stage):
        # Legacy interrupted deployment: preserve the entire verified candidate.
        inventory(stage)
        if exists(target):
            inventory(target)
        elif exists(backup):
            inventory(backup)
            if not idle():
                return 'deferred'
            move(backup, target)
        else:
            raise ValueError('No verified installed or previous plugin')
        if not idle():
            return 'deferred'
        move(stage, root / ('nikio-plugin-interrupted-' + uuid.uuid4().hex))
        return 'restored'
    previous = inventory(backup)
    if not exists(target):
        if not idle():
            return 'deferred'
        move(backup, target)
        return 'restored'
    before = inventory(target)
    if before == previous:
        return 'unchanged'
    write_plan(journal, before, previous)
    return resume(root, target, backup, inventory, files, idle, move)
