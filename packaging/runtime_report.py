"""Send the bounded runtime snapshot through the existing opt-in worker."""
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'windows' / 'receiver'))
from runtime_evidence import NAME, normalize, read_bounded


def send_runtime(path, directory, call, enabled, check_destination, write_receipt):
    if not enabled():
        return 'disabled'
    if not path.is_file():
        return 'no_reports'
    data = normalize(read_bounded(path))
    body = ('Observed receiver session (not hardware acceptance).\n'
            'obs_video_fps = bridge publication, not OBS rendering.\n'
            'relative_delay_ms is not end-to-end latency.\n'
            'CPU percentage is relative to one logical core.\n'
            'Working set is resident RAM; private commit is not resident RAM.\n'
            'Counter maxima are observations, not proof of total losses or OBS rendering.\n\n'
            '```json\n' + json.dumps(data, sort_keys=True, indent=2) + '\n```')
    marker = hashlib.sha256(body.encode()).hexdigest()
    receipt = directory / 'sent-runtime.txt'
    if receipt.is_file() and receipt.read_text(encoding='utf-8') == marker:
        return 'sent'
    status = check_destination(call('GET', '', None))
    if status != 'ready':
        return status
    issues = call('GET', '/issues?state=all&per_page=100', None)
    if not isinstance(issues, list) or len(issues) >= 100:
        return 'issue_lookup_limit'
    matches = [i for i in issues if isinstance(i, dict) and i.get('title') == 'NikioCam | RUNTIME' and 'pull_request' not in i]
    if len(matches) > 1:
        return 'duplicate_issue'
    if not enabled():
        return 'disabled'
    status = check_destination(call('GET', '', None))
    if status != 'ready':
        return status
    if not enabled():
        return 'disabled'
    if matches:
        issue = matches[0]
        number = issue.get('number')
        if type(number) is not int or number <= 0:
            return 'invalid_issue'
        if issue.get('body') != body:
            call('PATCH', '/issues/' + str(number), {'body': body})
    else:
        call('POST', '/issues', {'title': 'NikioCam | RUNTIME', 'body': body})
    write_receipt(receipt, marker)
    return 'sent'
