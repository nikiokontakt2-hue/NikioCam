"""Test-only filesystem fixtures; never relax production reparse checks."""
import os
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


def real_link(test, path, target):
    """Report a real OS capability skip, not a passed link-creation test."""
    try:
        path.symlink_to(target)
    except OSError as exc:
        if os.name == 'nt' and getattr(exc, 'winerror', None) == 1314:
            test.skipTest('Windows symlink privilege unavailable; reparse rejection tested separately')
        raise


@contextmanager
def reparse_file(path):
    """Exercise production rejection of Windows reparse metadata without admin."""
    if not path.exists():
        path.write_bytes(b'fixture')
    original = Path.lstat
    def lstat(candidate, *args, **kwargs):
        info = original(candidate, *args, **kwargs)
        if candidate == path:
            return SimpleNamespace(st_mode=info.st_mode,
                                   st_file_attributes=getattr(info, 'st_file_attributes', 0) | 0x400,
                                   st_size=info.st_size, st_mtime_ns=info.st_mtime_ns)
        return info
    with patch.object(Path, 'lstat', lstat):
        yield
