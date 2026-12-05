"""Bounded metadata for reporter heartbeat; never export paths or command output."""
import re
import json
from itertools import islice

MODES = ('DEV', 'RELEASE', 'ANDROID', 'OBS')
QUEUE_LIMIT = 128


def context(root, get_head):
    fields = {}
    try:
        sha = get_head(root)
        if isinstance(sha, str) and re.fullmatch('[0-9a-f]{40}', sha):
            fields['checkout_sha'] = sha
    except (OSError, ValueError):
        pass
    try:
        with (root / 'app' / 'build.gradle').open('rb') as stream:
            raw = stream.read(65537)
        if len(raw) <= 65536:
            versions = re.findall(rb"\bversionName\s+'(\d{1,3}\.\d{1,3}\.\d{1,3}-nikio)'", raw)
            if len(versions) == 1:
                fields['checkout_version'] = versions[0].decode('ascii')
    except OSError:
        pass
    directory = root / 'release'
    for mode in MODES:
        name = 'deploy-' + mode.lower() + '.json' if mode in ('ANDROID', 'OBS') else 'report-' + mode + '.json'
        fields[mode.lower() + '_snapshot_present'] = (directory / name).is_file()
        if mode in ('DEV', 'RELEASE'):
            spool = directory / ('report-queue-' + mode)
            try:
                count = sum(1 for _ in islice(spool.glob('*.json'), QUEUE_LIMIT + 1))
                fields[mode.lower() + '_queued'] = count
            except OSError:
                pass
    fields['release_auto_enabled'] = (directory / 'release-auto.enabled').is_file()
    try:
        with (directory / 'release-auto.json').open('rb') as stream:
            raw = stream.read(4097)
        if len(raw) <= 4096:
            record = json.loads(raw.decode('utf-8-sig'))
            sha, status, code = (record.get(k) for k in ('sha', 'status', 'code'))
            if isinstance(sha, str) and re.fullmatch('[0-9a-f]{40}', sha) and status in ('attempting', 'failed', 'deferred', 'candidate') and type(code) is int and -2147483648 <= code <= 2147483647:
                fields.update(release_auto_sha=sha, release_auto_status=status, release_auto_code=code)
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    try:
        with (directory / 'sdk-setup.json').open('rb') as stream:
            raw = stream.read(4097)
        if len(raw) <= 4096:
            record = json.loads(raw.decode('utf-8-sig'))
            status, step, code = (record.get(k) for k in ('status', 'step', 'code'))
            if status in ('running', 'ready', 'failed', 'deferred') and step in ('discover', 'download', 'extract', 'packages', 'configure', 'complete') and type(code) is int and code in (0, 1, 75):
                fields.update(sdk_setup_status=status, sdk_setup_step=step, sdk_setup_code=code)
                from heartbeat_policy import normalize_metadata
                extra = {'sdk_setup_' + k: record.get(k) for k in ('reason', 'native_code', 'package', 'missing')}
                fields.update(normalize_metadata(dict(extra, sdk_setup_status=status, sdk_setup_step=step, sdk_setup_code=code)))
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    try:
        from camera_status import normalize_camera
        with (directory / 'camera-setup.json').open('rb') as stream:
            raw = stream.read(4097)
        if len(raw) <= 4096:
            fields.update(normalize_camera(json.loads(raw.decode('utf-8-sig'))))
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    try:
        from heartbeat_policy import normalize_metadata
        with (directory / 'builder-state.json').open('rb') as stream:
            raw = stream.read(4097)
        if len(raw) <= 4096:
            record = json.loads(raw.decode('utf-8-sig'))
            if record.get('status') == 'deferred' and record.get('exit_code') == 75:
                fields.update(normalize_metadata(dict(dev_wait_sha=record.get('sha'), dev_wait_reason=record.get('reason'))))
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    return fields
