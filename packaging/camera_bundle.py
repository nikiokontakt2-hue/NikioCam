"""Local DEV bundle: content identity, immutable publication, and byte verification."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import struct
import tempfile
import shutil

SOURCE = ('frame_protocol.h', 'capture_output.h', 'test_frame_protocol.cpp',
          'test_capture_output.cpp', 'NikioCamFilter.cpp', 'NikioCamFilter.def',
          'NikioCamVirtualCamera.vcxproj', 'fetch_baseclasses.py', 'camera_probe.h', 'camera_probe.cpp')
BINARIES = ('NikioCamVirtualCamera.dll', 'NikioCamCameraProbe.exe')
MAX_FILE = 32 * 1024 * 1024


def plain(path, directory=False):
    info = path.lstat()
    if getattr(info, 'st_file_attributes', 0) & 0x400 or not (
            stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode)):
        raise ValueError('Unsafe bundle path')
    return info


def read(path, limit=MAX_FILE):
    plain(path)
    with path.open('rb') as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError('Oversized bundle file')
    return data


def source_key(source):
    plain(source, True)
    h = hashlib.sha256(b'NikioCam-x64-DEV-bundle-v1\0')
    for name in SOURCE:
        data = read(source / name)
        h.update(name.encode('ascii') + b'\0' + hashlib.sha256(data).digest())
    return h.hexdigest()


def pe(data, dll):
    if len(data) < 128 or data[:2] != b'MZ':
        raise ValueError('Invalid PE')
    off, = struct.unpack_from('<I', data, 60)
    if off < 64 or off + 26 > len(data) or data[off:off+4] != b'PE\0\0':
        raise ValueError('Invalid PE header')
    machine, = struct.unpack_from('<H', data, off+4)
    flags, = struct.unpack_from('<H', data, off+22)
    magic, = struct.unpack_from('<H', data, off+24)
    if machine != 0x8664 or magic != 0x20b or not flags & 2 or bool(flags & 0x2000) != dll:
        raise ValueError('Wrong PE architecture/type')


def inventory(directory):
    plain(directory, True)
    items = {}
    for name in BINARIES:
        data = read(directory / name)
        pe(data, name.endswith('.dll'))
        items[name] = dict(size=len(data), sha256=hashlib.sha256(data).hexdigest())
    return items


def verify(directory, key):
    if not re.fullmatch('[a-f0-9]{64}', key):
        raise ValueError('Invalid source key')
    plain(directory, True)
    receipt = json.loads(read(directory / 'receipt.json', 4096))
    if receipt != dict(schema=1, key=key, files=inventory(directory)):
        raise ValueError('Bundle receipt mismatch')
    return receipt


def publish(cache, stage, key):
    if not re.fullmatch('[a-f0-9]{64}', key):
        raise ValueError('Invalid source key')
    cache.mkdir(exist_ok=True)
    plain(cache, True)
    dest = cache / key
    if dest.exists():
        verify(dest, key)
        return dest
    files = inventory(stage)
    tmp = Path(tempfile.mkdtemp(prefix='.candidate-', dir=cache))
    try:
        for name in BINARIES:
            with (tmp / name).open('xb') as stream:
                stream.write(read(stage / name))
        (tmp / 'receipt.json').write_text(json.dumps(dict(schema=1, key=key, files=files), sort_keys=True), encoding='utf-8')
        verify(tmp, key)
        # Single owner (checkout build lock). Never overwrite an existing cache.
        if dest.exists():
            verify(dest, key)
        else:
            os.rename(tmp, dest)
        return dest
    finally:
        if tmp.exists():
            shutil.rmtree(tmp)


def main():
    p = argparse.ArgumentParser()
    p.add_argument('action', choices=('key', 'verify', 'publish'))
    p.add_argument('path', type=Path)
    p.add_argument('key', nargs='?')
    p.add_argument('stage', type=Path, nargs='?')
    args = p.parse_args()
    try:
        if args.action == 'key':
            print(source_key(args.path))
        elif args.action == 'verify':
            verify(args.path, args.key)
        else:
            print(publish(args.path, args.stage, args.key))
    except (OSError, ValueError, TypeError, KeyError, struct.error):
        print('Camera bundle validation failed.')
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
