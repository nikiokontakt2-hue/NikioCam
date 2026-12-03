"""Bounded metadata for reporter heartbeat; never export paths or command output."""
import re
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
    return fields
