"""Final allowlist for reporter heartbeat and stable payload identity."""
import hashlib
import re
from camera_status import normalize_camera

MODES = ('dev', 'release', 'android', 'obs')
STATUSES = ('no_reports', 'pending', 'up_to_date', 'report_error')


def normalize_metadata(value):
    if not isinstance(value, dict):
        return {}
    fields = {}
    sha = value.get('checkout_sha')
    if isinstance(sha, str) and re.fullmatch('[0-9a-f]{40}', sha):
        fields['checkout_sha'] = sha
    version = value.get('checkout_version')
    if isinstance(version, str) and re.fullmatch(r'\d{1,3}\.\d{1,3}\.\d{1,3}-nikio', version):
        fields['checkout_version'] = version
    for mode in MODES:
        key = mode + '_snapshot_present'
        if type(value.get(key)) is bool:
            fields[key] = value[key]
    for mode in ('dev', 'release'):
        key = mode + '_queued'
        count = value.get(key)
        if type(count) is int and 0 <= count <= 129:
            fields[key] = count
    if type(value.get('release_auto_enabled')) is bool:
        fields['release_auto_enabled'] = value['release_auto_enabled']
    auto_sha, auto_status, auto_code = (value.get(k) for k in ('release_auto_sha', 'release_auto_status', 'release_auto_code'))
    if isinstance(auto_sha, str) and re.fullmatch('[0-9a-f]{40}', auto_sha) and auto_status in ('attempting', 'failed', 'deferred', 'candidate') and type(auto_code) is int and -2147483648 <= auto_code <= 2147483647:
        fields.update(release_auto_sha=auto_sha, release_auto_status=auto_status, release_auto_code=auto_code)
    status, step, code = (value.get(k) for k in ('sdk_setup_status', 'sdk_setup_step', 'sdk_setup_code'))
    if status in ('running', 'ready', 'failed', 'deferred') and step in ('discover', 'download', 'extract', 'packages', 'configure', 'complete') and type(code) is int and code in (0, 1, 75):
        fields.update(sdk_setup_status=status, sdk_setup_step=step, sdk_setup_code=code)
    if 'sdk_setup_status' in fields:
        reason = value.get('sdk_setup_reason')
        if reason in ('none', 'exception', 'checksum', 'manager-exit', 'package-missing'):
            fields['sdk_setup_reason'] = reason
        native = value.get('sdk_setup_native_code')
        if type(native) is int and -2147483648 <= native <= 2147483647:
            fields['sdk_setup_native_code'] = native
        package = value.get('sdk_setup_package')
        if isinstance(package, str) and re.fullmatch(r'platforms;android-\d{1,3}(?:\.\d{1,2})?|build-tools;36\.0\.0|platform-tools', package):
            fields['sdk_setup_package'] = package
        missing = value.get('sdk_setup_missing')
        if isinstance(missing, list) and len(missing) <= 3 and all(isinstance(item, str) and re.fullmatch(r'platforms;android-\d{1,3}(?:\.\d{1,2})?|build-tools;36\.0\.0|platform-tools', item) for item in missing):
            fields['sdk_setup_missing'] = missing
    fields.update(normalize_camera({k: value.get('camera_setup_' + k) for k in ('sha', 'status', 'step', 'code', 'build_error', 'probe_result', 'probe_exit')}))
    wait_sha, wait_reason = (value.get(k) for k in ('dev_wait_sha', 'dev_wait_reason'))
    if isinstance(wait_sha, str) and re.fullmatch('[0-9a-f]{40}', wait_sha) and wait_reason in ('receiver-running', 'obs-running', 'publication-deferred'):
        fields.update(dev_wait_sha=wait_sha, dev_wait_reason=wait_reason)
    return fields


def heartbeat_payload(hour, status, metadata):
    if not isinstance(hour, str) or not re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:00:00Z', hour):
        raise ValueError('hour')
    if status not in STATUSES:
        raise ValueError('status')
    fields = normalize_metadata(metadata)
    lines = ['Local reporting worker heartbeat (UTC hour): ' + hour,
             'Transport status: ' + status]
    lines.extend(f'{key}: {value}' for key, value in fields.items())
    lines.append('This is not a build, deployment or device-test result.')
    text = '\n'.join(lines)
    return {'body': text}, hashlib.sha256(text.encode('utf-8')).hexdigest()


def send_heartbeat(directory, call, enabled, check_destination, write_receipt, hour, status, metadata=None):
    if not enabled():
        return 'disabled'
    if status not in STATUSES:
        return status
    payload, marker = heartbeat_payload(hour, status, metadata)
    destination = check_destination(call('GET', '', None))
    if destination != 'ready':
        return destination
    receipt = directory / 'heartbeat-diagnostics.txt'
    if receipt.is_file():
        with receipt.open('r', encoding='utf-8') as stream:
            if stream.read(65) == marker:
                return 'sent'
    issues = call('GET', '/issues?state=all&per_page=100', None)
    if not isinstance(issues, list) or len(issues) >= 100:
        return 'issue_lookup_limit'
    matches = [i for i in issues if isinstance(i, dict) and i.get('title') == 'NikioCam | REPORTER' and 'pull_request' not in i]
    if len(matches) != 1:
        return 'reporter_issue_missing'
    number = matches[0].get('number')
    if type(number) is not int or number <= 0:
        return 'invalid_issue'
    if not enabled():
        return 'disabled'
    destination = check_destination(call('GET', '', None))
    if destination != 'ready':
        return destination
    if not enabled():
        return 'disabled'
    if matches[0].get('body') != payload['body']:
        call('PATCH', '/issues/' + str(number), payload)
    write_receipt(receipt, marker)
    return 'sent'
