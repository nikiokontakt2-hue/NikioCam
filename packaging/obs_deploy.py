"""Transactional replacement of the two known OBS plugin files."""
import argparse
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path
import obs_recovery

FILES = ('bin/64bit/camdroid-audio.dll', 'data/locale/en-US.ini')


def regular(path, directory=False):
    info = path.lstat()
    if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 0x400:
        raise ValueError('Link or reparse point refused')
    if not (stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode)):
        raise ValueError('Unexpected file type')


def exists(path):
    return os.path.lexists(path)


def inventory(path):
    import hashlib
    regular(path, True)
    result = {}
    for folder, dirs, names in os.walk(path, onerror=lambda e: (_ for _ in ()).throw(e)):
        for name in dirs:
            regular(Path(folder) / name, True)
        for name in names:
            p = Path(folder) / name
            regular(p)
            rel = p.relative_to(path).as_posix()
            if rel not in FILES:
                raise ValueError('Unknown plugin file; manual migration required')
            digest = hashlib.sha256()
            with p.open('rb') as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b''):
                    digest.update(chunk)
            result[rel] = digest.hexdigest()
    if set(result) != set(FILES):
        raise ValueError('Incomplete plugin directory')
    return result


def paths(root):
    regular(root, True)
    plugins = root / 'plugins'
    regular(plugins, True)
    if exists(plugins / 'wifi-cam-obs-audio'):
        raise ValueError('Legacy plugin present; manual migration required')
    return plugins / 'camdroid-audio', root / 'nikio-plugin-previous', root / 'nikio-plugin-stage'


def replace_plugin(root, source, idle, move=os.rename):
    target, backup, stage = paths(root)
    if obs_recovery.pending(root):
        raise ValueError('Pending rollback; explicit recovery required')
    expected = inventory(source)
    if exists(stage):
        raise ValueError('Interrupted transaction; manual recovery required')
    if exists(target) and inventory(target) == expected:
        return 'unchanged'
    if exists(backup):
        inventory(backup)
        if not exists(target):
            raise ValueError('Previous plugin available; recover first')
    if not idle():
        return 'deferred'
    stage.mkdir()
    try:
        for rel in FILES:
            dest = stage / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source / rel, dest)
        if inventory(stage) != expected:
            raise ValueError('Staged plugin changed')
        if not idle():
            return 'deferred'
        if exists(backup):
            shutil.rmtree(backup)
        if exists(target):
            move(target, backup)
        try:
            if not idle():
                raise RuntimeError('OBS started during update')
            move(stage, target)
            if inventory(target) != expected:
                raise ValueError('Installed plugin changed')
        except Exception:
            if not exists(target) and exists(backup):
                move(backup, target)
            # Never delete a possibly loaded or unknown directory.
            raise
        return 'installed'
    finally:
        if exists(stage):
            shutil.rmtree(stage)


def recover(root, idle, move=os.rename):
    target, backup, stage = paths(root)
    return obs_recovery.recover(root, target, backup, stage, inventory, FILES, idle, move)


def obs_idle():
    result = subprocess.run(['tasklist.exe', '/FO', 'CSV', '/NH'], capture_output=True,
                            text=True, timeout=15, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    return result.returncode == 0 and bool(result.stdout.strip()) and not any(
        line.lower().startswith(('"obs64.exe",', '"obs32.exe",', '"obs.exe",'))
        for line in result.stdout.splitlines())


def main():
    p = argparse.ArgumentParser()
    p.add_argument('root', type=Path)
    p.add_argument('source', type=Path)
    p.add_argument('--recover', action='store_true')
    a = p.parse_args()
    try:
        paths(a.root)
        with obs_recovery.deployment_lock(a.root):
            result = recover(a.root, obs_idle) if a.recover else replace_plugin(a.root, a.source, obs_idle)
        print('OBS plugin: ' + result)
        return 75 if result == 'deferred' else 0
    except obs_recovery.Busy:
        print('OBS deployment deferred: another deployment is active')
        return 75
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as e:
        print('OBS deployment failed: ' + str(e))
        return 1


if __name__ == '__main__':
    sys.exit(main())
