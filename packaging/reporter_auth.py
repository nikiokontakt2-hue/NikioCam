"""Choose an existing credential by checking the fixed diagnostic destination."""
from urllib.error import HTTPError
import os
import re
import subprocess


def is_rate_limit(exc):
    headers = exc.headers or {}
    return exc.code == 429 or (exc.code == 403 and
        (headers.get('X-RateLimit-Remaining') == '0' or bool(headers.get('Retry-After'))))


def select_credential(candidates, probe):
    """Try the next existing credential only for access denial, never log secrets.

    Privacy and Issues checks remain mandatory in the caller before any mutation.
    An accessible but unsuitable repository must not cause another attempt.
    """
    denied = None
    seen = set()
    for token in candidates:
        if not token or token in seen:
            continue
        seen.add(token)
        try:
            probe(token)
        except HTTPError as exc:
            if is_rate_limit(exc) or exc.code not in (401, 403, 404):
                raise
            denied = exc
            continue
        return token
    if denied is not None:
        raise denied
    return None


def reporting_enabled(directory):
    """Default on by owner request; explicit local opt-out always wins."""
    try:
        (directory / 'reports-disabled').lstat()
    except FileNotFoundError:
        return True
    except OSError:
        return False
    return False


def credential_candidates(repo, run=subprocess.run, *, source_repo=None):
    """Use existing gh/GCM authentication, never prompt or print credentials."""
    env = dict(os.environ, GIT_TERMINAL_PROMPT='0', GCM_INTERACTIVE='Never',
               GH_PROMPT_DISABLED='1')
    git = ['git', '-c', 'credential.interactive=never', 'credential', 'fill']
    requests = (
        (['gh', 'auth', 'token', '--hostname', 'github.com'], None),
        (git, 'protocol=https\nhost=github.com\npath=' + repo + '.git\n\n'),
        (git, 'protocol=https\nhost=github.com\n\n'),
    )
    if source_repo:
        requests += ((git, 'protocol=https\nhost=github.com\npath=' + source_repo + '.git\n\n'),)
    for args, stdin in requests:
        try:
            proc = run(args, input=stdin, capture_output=True, text=True, env=env,
                       timeout=8, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            if proc.returncode != 0:
                continue
            value = (proc.stdout.strip() if stdin is None else
                     next((line[9:] for line in proc.stdout.splitlines()
                           if line.startswith('password=')), '').strip())
            if re.fullmatch(r'[A-Za-z0-9_.-]{16,512}', value):
                yield value
        except (OSError, subprocess.SubprocessError, UnicodeError):
            continue


def run_with_credentials(candidates, operation):
    """Retry a rejected operation using existing credentials, not on limits/network failures.

    The operation must recheck destination and permissions and resume its own durable queue.
    Do not log or persist the credentials.
    """
    seen = set()
    for token in candidates:
        if not token or token in seen:
            continue
        seen.add(token)
        try:
            return operation(token)
        except HTTPError as exc:
            if is_rate_limit(exc):
                return 'rate_limited'
            if exc.code not in (401, 403, 404):
                raise
            # Rejected request; retry from the durable queue with the next credential.
    return 'auth_required'
