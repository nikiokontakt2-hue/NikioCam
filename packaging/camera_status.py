"""Allowlisted native camera setup telemetry; never exports paths or log text."""
import re

STEPS = ('dev', 'cache', 'toolchain', 'toolchain-install', 'protocol', 'output', 'baseclasses',
         'native', 'probe-build', 'probe-dll', 'publish', 'registration', 'enumeration', 'complete')
CODES = {'attempting': -1, 'failed': 1, 'deferred': 75, 'ready': 0, 'built': 0}


def normalize_camera(record):
    if not isinstance(record, dict):
        return {}
    sha, status, step, code = (record.get(k) for k in ('sha', 'status', 'step', 'code'))
    if not isinstance(sha, str) or not re.fullmatch('[a-f0-9]{40}', sha):
        return {}
    if not isinstance(status, str) or status not in CODES or type(code) is not int or code != CODES[status]:
        return {}
    if step not in STEPS or (status == 'ready' and step != 'complete') or (status == 'built' and step != 'publish'):
        return {}
    fields = dict(camera_setup_sha=sha, camera_setup_status=status, camera_setup_step=step, camera_setup_code=code)
    error = record.get('build_error')
    if status == 'failed' and step in ('protocol', 'output', 'native', 'probe-build') and isinstance(error, str) and re.fullmatch(r'(?:MSB|LNK|C)[0-9]{4}', error):
        fields['camera_setup_build_error'] = error
    if status == 'failed' and step in ('probe-dll', 'enumeration'):
        reason = record.get('probe_result')
        code = record.get('probe_exit')
        if reason in ('nonzero', 'missing-marker', 'timeout', 'launch-error'):
            fields['camera_setup_probe_result'] = reason
            if isinstance(code, str) and re.fullmatch('[0-9A-F]{8}', code):
                fields['camera_setup_probe_exit'] = code
    return fields
