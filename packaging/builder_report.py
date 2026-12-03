"""Private-repository-only builder status reports; never send raw logs."""
import hashlib
from itertools import islice
import json
import os
import re
import subprocess
from pathlib import Path
from datetime import datetime, timezone
from urllib import request, error
from builder_test_evidence import normalize_evidence, COUNTS
from diagnostic_policy import normalize_diagnostic
from reporter_context import context as reporter_context
from report_history import archive_failure
from component_diagnostic import component_report, MODES as COMPONENT_MODES

REPO = 'nikiokontakt2-hue/NikioCam-Diagnostics'
BASE = 'https://api.github.com/repos/' + REPO
MODES = ('DEV', 'RELEASE') + COMPONENT_MODES
STAGES = ('preflight', 'android', 'setup', 'deployment-tests', 'windows', 'manifest', 'installer', 'distribution', 'deployment')
RESULTS = ('success', 'failed', 'incomplete')
QUEUE_LIMIT = 128
BATCH_LIMIT = 4


def safe_report(data, mode):
    if mode not in MODES or data.get('mode') != mode:
        raise ValueError('mode')
    sha, version, utc = (data.get(k) for k in ('sha', 'version', 'utc'))
    stage, result, code = (data.get(k) for k in ('stage', 'result', 'code'))
    if not isinstance(sha, str) or not re.fullmatch('[0-9a-f]{40}', sha):
        raise ValueError('sha')
    if not isinstance(version, str) or not re.fullmatch(r'\d{1,3}\.\d{1,3}\.\d{1,3}(-nikio)?', version):
        raise ValueError('version')
    if not isinstance(utc, str) or not re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ', utc):
        raise ValueError('utc')
    if stage not in STAGES or result not in RESULTS or type(code) is not int or not -2147483648 <= code <= 2147483647:
        raise ValueError('status')
    if (mode in COMPONENT_MODES) != (stage == 'deployment'):
        raise ValueError('component stage')
    terminal = {'DEV': 'manifest', 'RELEASE': 'distribution', 'ANDROID': 'deployment', 'OBS': 'deployment'}
    if result == 'success' and (code != 0 or stage != terminal[mode]):
        raise ValueError('success')
    report = dict(mode=mode, sha=sha, version=version, utc=utc, stage=stage, result=result, code=code)
    dev_sha = data.get('last_dev_sha')
    if mode == 'RELEASE' and isinstance(dev_sha, str) and re.fullmatch('[0-9a-f]{40}', dev_sha):
        report['last_dev_sha'] = dev_sha
    diagnostic = normalize_diagnostic(data.get('diagnostic'), stage)
    if diagnostic:
        report['diagnostic'] = diagnostic
    evidence = normalize_evidence(data.get('tests'))
    if evidence:
        report['tests'] = evidence
    return report


def read_json(path):
    with path.open('rb') as stream:
        raw = stream.read(16385)
    if len(raw) > 16384:
        raise ValueError('size')
    return json.loads(raw.decode('utf-8-sig'))


def body(report):
    text = 'NikioCam | ' + report['mode'] + '\n' + '\n'.join(
        f'{k}: {report[k]}' for k in ('sha', 'version', 'utc', 'stage', 'result', 'code', 'last_dev_sha') if k in report)
    for key, value in normalize_diagnostic(report.get('diagnostic'), report['stage']).items():
        text += '\n' + key + ': ' + str(value)
    for suite, record in normalize_evidence(report.get('tests')).items():
        text += '\n' + suite + ': ' + ', '.join(f'{k}={record[k]}' for k in COUNTS)
        text += ', successful=' + str(record['successful'])
        if record['failed_tests']:
            text += '\nFailed identifiers (bounded): ' + ', '.join(record['failed_tests'])
    return text + '\n\nAutomated status only. No physical device test claimed.\n'


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def api(token, method, suffix, data=None):
    req = request.Request(BASE + suffix, method=method, headers={
        'Authorization': 'Bearer ' + token, 'Accept': 'application/vnd.github+json',
        'User-Agent': 'NikioCam-local-builder', 'Content-Type': 'application/json',
        'X-GitHub-Api-Version': '2022-11-28'},
        data=None if data is None else json.dumps(data).encode('utf-8'))
    with request.build_opener(NoRedirect()).open(req, timeout=5) as resp:
        raw = resp.read(262145)
    if len(raw) > 262144:
        raise ValueError('response size')
    return json.loads(raw)


def credential():
    env = dict(os.environ, GIT_TERMINAL_PROMPT='0', GCM_INTERACTIVE='Never', GH_PROMPT_DISABLED='1')
    flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
    for args, stdin in ((['gh', 'auth', 'token', '--hostname', 'github.com'], None),
                        (['git', 'credential', 'fill'], 'protocol=https\nhost=github.com\npath=' + REPO + '.git\n\n')):
        try:
            p = subprocess.run(args, input=stdin, capture_output=True, text=True, env=env,
                               timeout=5, creationflags=flags)
            if p.returncode != 0:
                continue
            value = p.stdout.strip() if stdin is None else next((line[9:] for line in p.stdout.splitlines() if line.startswith('password=')), '')
            if re.fullmatch(r'[A-Za-z0-9_\-]{16,512}', value):
                return value
        except (OSError, subprocess.SubprocessError):
            pass
    return None


def destination_status(repo):
    if not isinstance(repo, dict) or repo.get('private') is not True or repo.get('full_name') != REPO:
        return 'private_required'
    if repo.get('has_issues') is not True:
        return 'issues_required'
    return 'ready'


def deliver(report, call, enabled):
    report = safe_report(report, report.get('mode'))
    if not enabled():
        return 'disabled'
    repo = call('GET', '', None)
    status = destination_status(repo)
    if status != 'ready':
        return status
    title = 'NikioCam | ' + report['mode']
    # Only update an exactly named status issue. Include closed issues.
    issues = call('GET', '/issues?state=all&per_page=100', None)
    if not isinstance(issues, list) or len(issues) >= 100:
        return 'issue_lookup_limit'
    matches = [i for i in issues if i.get('title') == title and 'pull_request' not in i]
    if len(matches) > 1:
        return 'duplicate_issue'
    payload = {'title': title, 'body': body(report)}
    state = 'closed' if report['result'] == 'success' else 'open'
    if not enabled():
        return 'disabled'
    # Recheck visibility immediately before mutation; no raw data is transmitted.
    repo = call('GET', '', None)
    status = destination_status(repo)
    if status != 'ready':
        return status
    if matches:
        issue = matches[0]
        if report['result'] == 'failed':
            archived = archive_failure(issue, payload['body'], call, enabled, destination_status)
            if archived != 'sent':
                return archived
            if not enabled():
                return 'disabled'
            status = destination_status(call('GET', '', None))
            if status != 'ready':
                return status
        if issue.get('body') == payload['body'] and issue.get('state') == state:
            return 'sent'
        number = issue.get('number')
        if type(number) is not int or number <= 0:
            return 'invalid_issue'
        call('PATCH', '/issues/' + str(number), dict(payload, state=state))
    else:
        issue = call('POST', '/issues', payload)
        if report['result'] == 'failed':
            archived = archive_failure(issue, payload['body'], call, enabled, destination_status)
            if archived != 'sent':
                return archived
        if state == 'closed':
            number = issue.get('number')
            if type(number) is not int or number <= 0:
                return 'invalid_issue'
            if not enabled():
                return 'disabled'
            repo = call('GET', '', None)
            status = destination_status(repo)
            if status != 'ready':
                return status
            call('PATCH', '/issues/' + str(number), {'state': state})
    return 'sent'


def atomic_text(path, value):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(value, encoding='utf-8')
    os.replace(tmp, path)


def pending(directory, mode):
    """Read latest before scanning queue; producer publishes latest before enqueue."""
    if mode in COMPONENT_MODES:
        path = directory / ('deploy-' + mode.lower() + '.json')
        if not path.is_file():
            return []
        snapshot = component_report(read_json(path), mode)
        return [(None, snapshot)] if snapshot is not None else []
    latest = directory / ('report-' + mode + '.json')
    latest_error = False
    try:
        latest_report = read_json(latest) if latest.is_file() else None
    except (OSError, ValueError):
        latest_report, latest_error = None, True
    spool = directory / ('report-queue-' + mode)
    paths = sorted(islice(spool.glob('*.json'), QUEUE_LIMIT + 1)) if spool.is_dir() else []
    if len(paths) > QUEUE_LIMIT:
        raise ValueError('queue limit')
    if paths:
        return [(p, None) for p in paths[:BATCH_LIMIT]]
    if latest_error:
        raise ValueError('latest report')
    # Legacy file and fallback for newest report when the bounded queue was full.
    return [(None, latest_report)] if latest_report is not None else []


def flush(directory, get_token=credential, make_call=api):
    enabled = lambda: (directory / 'reporting.enabled').is_file()
    if not enabled():
        return 'disabled'
    token = None
    statuses = []
    had_entries = False
    for mode in MODES:
        try:
            entries = pending(directory, mode)
        except (OSError, ValueError):
            statuses.append('report_error')
            continue
        had_entries = had_entries or bool(entries)
        for path, latest_report in entries:
            queued = path is not None
            if not enabled():
                return 'disabled'
            try:
                report = safe_report(read_json(path) if queued else latest_report, mode)
            except (OSError, ValueError, TypeError, AttributeError):
                statuses.append('report_error')
                break
            # Repeated automatic deferrals are observations of the same blockage,
            # not a reason to rewrite an Issue every 30 seconds.
            signature = report
            if mode in COMPONENT_MODES and report.get('diagnostic', {}).get('component_status') == 'deferred':
                signature = dict(report, utc='2026-01-01T00:00:00Z')
                signature['diagnostic'] = {k: v for k, v in report['diagnostic'].items() if k != 'elapsed_ms'}
            digest = hashlib.sha256(body(signature).encode()).hexdigest()
            receipt = directory / ('sent-diagnostics-' + mode + '.txt')
            if receipt.is_file() and receipt.read_text(encoding='utf-8') == digest:
                if queued:
                    path.unlink(missing_ok=True)
                continue
            if token is None:
                token = get_token()
            if not token:
                return 'auth_required'
            result = deliver(report, lambda method, suffix, data: make_call(token, method, suffix, data), enabled)
            if result in ('disabled', 'private_required', 'issues_required'):
                return result
            if result != 'sent':
                statuses.append(result)
                break
            atomic_text(receipt, digest)
            if queued:
                path.unlink(missing_ok=True)
        if entries and entries[-1][0] is not None:
            statuses.append('pending')
    return next((s for s in statuses if s != 'pending'), 'pending' if statuses else ('up_to_date' if had_entries else 'no_reports'))


def checkout_head(root):
    try:
        proc = subprocess.run(['git', '-C', str(root), 'rev-parse', 'HEAD'],
                              capture_output=True, text=True, timeout=3,
                              creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        return proc.stdout.strip() if proc.returncode == 0 else None
    except (OSError, subprocess.SubprocessError, UnicodeError):
        return None


def heartbeat(directory, call, enabled, status, metadata=None):
    """Report transport activity separately from build success; at most hourly."""
    if not enabled():
        return 'disabled'
    if status not in ('no_reports', 'pending', 'up_to_date', 'report_error'):
        return status
    destination = destination_status(call('GET', '', None))
    if destination != 'ready':
        return destination
    hour = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:00:00Z')
    fields = metadata or {}
    marker = hour + ' ' + status + ' ' + fields.get('checkout_sha', '') + ' ' + fields.get('checkout_version', '')
    receipt = directory / 'heartbeat-diagnostics.txt'
    if receipt.is_file() and receipt.read_text(encoding='utf-8') == marker:
        return 'sent'
    issues = call('GET', '/issues?state=all&per_page=100', None)
    if not isinstance(issues, list) or len(issues) >= 100:
        return 'issue_lookup_limit'
    matches = [i for i in issues if i.get('title') == 'NikioCam | REPORTER' and 'pull_request' not in i]
    if len(matches) != 1:
        return 'reporter_issue_missing'
    number = matches[0].get('number')
    if type(number) is not int or number <= 0:
        return 'invalid_issue'
    if not enabled():
        return 'disabled'
    destination = destination_status(call('GET', '', None))
    if destination != 'ready':
        return destination
    payload = {'body': 'Local reporting worker heartbeat (UTC hour): ' + hour +
               '\nTransport status: ' + status +
               '\n' + '\n'.join(f'{key}: {value}' for key, value in fields.items()) +
               '\nThis is not a build, deployment or device-test result.'}
    if matches[0].get('body') != payload['body']:
        call('PATCH', '/issues/' + str(number), payload)
    atomic_text(receipt, marker)
    return 'sent'


def main():
    # Windows-only detached worker; exclusive lock survives process failure.
    import msvcrt
    directory = Path(__file__).resolve().parents[1] / 'release'
    directory.mkdir(exist_ok=True)
    with (directory / 'report-worker.lock').open('a+b') as lock:
        if lock.tell() == 0:
            lock.write(b'0'); lock.flush()
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            return
        try:
            try:
                status = flush(directory)
                if status in ('no_reports', 'pending', 'up_to_date', 'report_error'):
                    token = credential()
                    if token:
                        signal = heartbeat(directory, lambda method, suffix, data: api(token, method, suffix, data), lambda: (directory / 'reporting.enabled').is_file(), status,
                                           reporter_context(directory.parent, checkout_head))
                        if signal != 'sent':
                            status = signal
                    else:
                        status = 'auth_required'
            except error.HTTPError as exc:
                status = ('auth_required' if exc.code in (401, 403) else
                          'destination_unavailable' if exc.code == 404 else 'network_error')
            except (OSError, ValueError, TypeError, KeyError, AttributeError):
                status = 'report_error'
            atomic_text(directory / 'report-status.txt', status)
        finally:
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)


if __name__ == '__main__':
    main()
