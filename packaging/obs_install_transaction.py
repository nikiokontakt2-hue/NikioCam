"""Preserving OBS installation transactions; callers hold the deployment lock."""
import os
import shutil
import tempfile
import uuid
from pathlib import Path


def exists(path):
    return os.path.lexists(path)


def migrate_legacy(root, inventory, idle, move=os.rename):
    """Explicit migration of exactly the known legacy directory, never merge trees."""
    legacy = root / 'plugins/wifi-cam-obs-audio'
    target = root / 'plugins/camdroid-audio'
    if not exists(legacy):
        return 'unchanged'
    if any(exists(p) for p in (target, root / 'nikio-plugin-previous',
                               root / 'nikio-plugin-stage', root / 'nikio-rollback.json',
                               root / 'nikio-rollback-swap')):
        raise ValueError('Conflicting OBS installation; preserve both copies')
    expected = inventory(legacy)
    if not idle():
        return 'deferred'
    move(legacy, target)
    if exists(legacy) or inventory(target) != expected:
        raise ValueError('Legacy migration outcome not verified')
    return 'migrated'


def replace(root, target, backup, stage, source, inventory, files, idle, move=os.rename):
    """Prepare verified bytes before mutation; keep all prior versions on failure."""
    expected = inventory(source)
    if exists(stage):
        raise ValueError('Interrupted installation; explicit recovery required')
    if exists(target) and inventory(target) == expected:
        return 'unchanged'
    if exists(backup):
        inventory(backup)
        if not exists(target):
            raise ValueError('Previous plugin available; recover first')
    if not idle():
        return 'deferred'
    with tempfile.TemporaryDirectory(prefix='nikio-plugin-preparing-', dir=root) as folder:
        candidate = Path(folder) / 'candidate'
        candidate.mkdir()
        for rel in files:
            dest = candidate / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source / rel, dest)
        if inventory(candidate) != expected:
            raise ValueError('Staged plugin changed')
        if not idle():
            return 'deferred'
        if exists(stage):
            raise ValueError('Unexpected installation stage')
        move(candidate, stage)
    # The complete stage is now recoverable even after process termination.
    # Never delete it, the old backup, or an unknown directory in an error path.
    try:
        if exists(backup):
            if not idle():
                raise RuntimeError('OBS active; recover interrupted installation')
            archive = root / ('nikio-plugin-archive-' + uuid.uuid4().hex)
            if exists(archive):
                raise ValueError('Archive destination already exists')
            move(backup, archive)
        if exists(target):
            if not idle():
                raise RuntimeError('OBS active; recover interrupted installation')
            move(target, backup)
        if not idle():
            raise RuntimeError('OBS active; recover interrupted installation')
        move(stage, target)
        if inventory(target) != expected:
            raise ValueError('Installed plugin changed')
    except Exception:
        # Restore the previous active copy only when the process check still permits it.
        if not exists(target) and exists(backup) and idle():
            inventory(backup)
            move(backup, target)
        raise
    return 'installed'
