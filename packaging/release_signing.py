"""Verify a local production APK against an independently supplied signer pin."""
import argparse
import hashlib
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path


def fingerprint(value):
    if not isinstance(value, str) or not re.fullmatch(r'[0-9a-fA-F]{64}', value):
        raise ValueError('Expected SHA256 certificate fingerprint (64 hex digits)')
    return value.lower()


def verify_signer(output, expected):
    expected = fingerprint(expected)
    matches = re.findall(r'^Signer #\d+ certificate SHA-256 digest: ([0-9a-fA-F]{64})\s*$', output, re.M)
    if len(matches) != 1 or matches[0].lower() != expected:
        raise ValueError('APK signer does not match the production pin')
    return expected


def hash_file(path):
    with path.open('rb') as stream:
        h = hashlib.sha256()
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def stage_apk(source, dest, java, jar, expected, execute=subprocess.run):
    expected = fingerprint(expected)
    if not source.is_file() or source.is_symlink() or os.path.lexists(dest):
        raise ValueError('Missing source or existing destination')
    with tempfile.TemporaryDirectory(prefix='signed-apk-', dir=dest.parent) as tmp:
        candidate = Path(tmp) / 'candidate.apk'
        shutil.copyfile(source, candidate)
        before = hash_file(candidate)
        result = execute([str(java), '-jar', str(jar), 'verify', '--print-certs', str(candidate)],
                         capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=120)
        if result.returncode != 0:
            raise ValueError('APK signature verification failed')
        verify_signer(result.stdout, expected)
        if hash_file(candidate) != before or hash_file(source) != before:
            raise ValueError('APK changed during verification')
        # Exclusive destination; never overwrite a prior verified artifact.
        try:
            with dest.open('xb') as stream, candidate.open('rb') as src:
                shutil.copyfileobj(src, stream)
                stream.flush()
                os.fsync(stream.fileno())
        except FileExistsError:
            raise ValueError('Destination already exists') from None
        if hash_file(dest) != before:
            raise ValueError('Staged APK hash mismatch')
        return before


def main():
    p = argparse.ArgumentParser()
    p.add_argument('source', type=Path)
    p.add_argument('dest', type=Path)
    p.add_argument('java', type=Path)
    p.add_argument('jar', type=Path)
    a = p.parse_args()
    try:
        stage_apk(a.source, a.dest, a.java, a.jar, os.environ.get('NIKIO_RELEASE_CERT_SHA256'))
    except (OSError, ValueError, subprocess.SubprocessError):
        print('Production APK verification failed; do not distribute the output.')
        return 1
    print('Production APK signer and bytes verified; runtime acceptance still pending.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
