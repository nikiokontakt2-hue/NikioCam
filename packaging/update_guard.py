"""Local USB pairing and fail-closed update reservation protocol."""
import json
import os
import re
import uuid
from pathlib import Path

PACKAGE = 'com.wificamobs.app'
MIN_GUARD_VERSION = 688


def valid_serial(serial):
    return isinstance(serial, str) and bool(re.fullmatch(r'[A-Za-z0-9_-]{1,128}', serial)) and serial != 'unknown'


def load_pair(path):
    if not path.exists():
        return None
    if path.is_symlink() or path.stat().st_size > 4096:
        raise ValueError('Invalid pairing file')
    value = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(value, dict) or not valid_serial(value.get('serial')) or not re.fullmatch(r'[0-9a-f]{32}', str(value.get('token', ''))):
        raise ValueError('Invalid pairing')
    return value


def pair(path, serial, *, explicit=False):
    if not valid_serial(serial):
        raise ValueError('Invalid USB serial')
    value = load_pair(path)
    if value is not None:
        if value['serial'] != serial:
            raise ValueError('Different USB phone; pairing preserved')
        return value
    if not explicit:
        raise ValueError('Manual pairing required')
    value = dict(serial=serial, token=uuid.uuid4().hex)
    tmp = path.with_suffix('.tmp')
    with tmp.open('x', encoding='utf-8') as stream:
        json.dump(value, stream)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(tmp, path)
    return value


def reservation(run, value, action):
    if action not in ('RESERVE', 'RELEASE'):
        raise ValueError('Invalid reservation action')
    serial, token = value['serial'], value['token']
    if run('-d', 'get-serialno').strip() != serial:
        raise ValueError('USB phone changed')
    output = run('-s', serial, 'shell', 'am', 'broadcast', '--receiver-foreground',
                 '-a', PACKAGE + '.USB_UPDATE_' + action, '-p', PACKAGE, '--es', 'token', token)
    expected = 40 if action == 'RESERVE' else 41
    match = re.search(r'\bresult=(-?\d+)\b', output)
    return bool(match and int(match.group(1)) == expected and
                re.search(r'\bNIKIO_UPDATE:' + re.escape(token) + r'\b', output))
