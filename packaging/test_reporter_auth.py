import unittest
from urllib.error import HTTPError
from reporter_auth import select_credential, reporting_enabled, credential_candidates, run_with_credentials, is_rate_limit
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace


def denied(code):
    return HTTPError('https://api.github.com/repos/example/private', code, 'denied', {}, None)


class ReporterAuthTests(unittest.TestCase):
    def test_existing_first_credential(self):
        calls = []
        self.assertEqual(select_credential(['first', 'second'], calls.append), 'first')
        self.assertEqual(calls, ['first'])

    def test_fallback_on_access_errors(self):
        for code in (401, 403, 404):
            with self.subTest(code=code):
                calls = []
                def probe(token):
                    calls.append(token)
                    if token == 'first':
                        raise denied(code)
                self.assertEqual(select_credential(['first', 'second'], probe), 'second')
                self.assertEqual(calls, ['first', 'second'])

    def test_duplicate_skipped(self):
        calls = []
        def probe(token):
            calls.append(token)
            if token == 'first':
                raise denied(404)
        self.assertEqual(select_credential(['first', None, 'first', 'second'], probe), 'second')
        self.assertEqual(calls, ['first', 'second'])

    def test_all_denied(self):
        def probe(token):
            raise denied(403)
        with self.assertRaises(HTTPError) as raised:
            select_credential(['first', 'second'], probe)
        self.assertEqual(raised.exception.code, 403)

    def test_no_credentials(self):
        self.assertIsNone(select_credential([], lambda _: self.fail('unexpected probe')))

    def test_service_failure_propagates(self):
        calls = []
        def probe(token):
            calls.append(token)
            raise denied(503)
        with self.assertRaises(HTTPError):
            select_credential(['first', 'second'], probe)
        self.assertEqual(calls, ['first'])

    def test_network_failure_propagates(self):
        def probe(token):
            raise OSError('offline')
        with self.assertRaises(OSError):
            select_credential(['first', 'second'], probe)

    def test_accessible_public_repo_does_not_trigger_fallback(self):
        calls = []
        def probe(token):
            calls.append(token)
            return {'private': False}
        self.assertEqual(select_credential(['first', 'second'], probe), 'first')
        self.assertEqual(calls, ['first'])


class AutomaticReportingTests(unittest.TestCase):
    def test_default_and_persistent_opt_out(self):
        with TemporaryDirectory() as root:
            directory = Path(root)
            self.assertTrue(reporting_enabled(directory))
            (directory / 'reporting.enabled').touch()
            (directory / 'reports-disabled').touch()
            self.assertFalse(reporting_enabled(directory))
            (directory / 'reports-disabled').unlink()
            self.assertTrue(reporting_enabled(directory))

    def test_automatic_reuse_without_prompt(self):
        calls = []
        def run(args, **kw):
            calls.append((args, kw))
            if args[0] == 'gh':
                return SimpleNamespace(returncode=1, stdout='')
            if 'path=' in kw['input']:
                return SimpleNamespace(returncode=1, stdout='')
            return SimpleNamespace(returncode=0, stdout='password=fixture_token_123456789\n')
        self.assertEqual(list(credential_candidates('owner/repo', run)),
                         ['fixture_token_123456789'])
        self.assertEqual(len(calls), 3)
        for args, kw in calls:
            self.assertEqual(kw['env']['GIT_TERMINAL_PROMPT'], '0')
            self.assertEqual(kw['env']['GCM_INTERACTIVE'], 'Never')
            self.assertTrue(kw['capture_output'])
            self.assertNotIn('login', args)

    def test_missing_tools_are_not_fatal(self):
        def run(*args, **kw):
            raise FileNotFoundError()
        self.assertEqual(list(credential_candidates('owner/repo', run)), [])

    def test_no_arbitrary_credential_text(self):
        def run(*args, **kw):
            return SimpleNamespace(returncode=0, stdout='secret path with spaces')
        self.assertEqual(list(credential_candidates('owner/repo', run)), [])


class ReporterOperationTests(unittest.TestCase):
    def test_write_denial_tries_next_credential(self):
        calls = []
        def operation(token):
            calls.append(token)
            if token == 'first':
                raise denied(403)
            return 'up_to_date'
        self.assertEqual(run_with_credentials(['first', 'first', 'second'], operation), 'up_to_date')
        self.assertEqual(calls, ['first', 'second'])

    def test_limit_is_not_auth_failure_or_token_rotation(self):
        for code, headers in ((429, {}), (403, {'X-RateLimit-Remaining': '0'}), (403, {'Retry-After': '60'})):
            calls = []
            def operation(token):
                calls.append(token)
                raise HTTPError('https://api.github.com/repos/example/private', code, 'limited', headers, None)
            self.assertEqual(run_with_credentials(['first', 'second'], operation), 'rate_limited')
            self.assertEqual(calls, ['first'])

    def test_non_access_failure_is_not_replayed(self):
        calls = []
        def operation(token):
            calls.append(token)
            raise denied(503)
        with self.assertRaises(HTTPError):
            run_with_credentials(['first', 'second'], operation)
        self.assertEqual(calls, ['first'])

    def test_private_gate_and_disabled_are_terminal(self):
        for status in ('private_required', 'issues_required', 'disabled'):
            calls = []
            def operation(token):
                calls.append(token)
                return status
            self.assertEqual(run_with_credentials(['first', 'second'], operation), status)
            self.assertEqual(calls, ['first'])

    def test_no_usable_credentials(self):
        self.assertEqual(run_with_credentials([], lambda _: self.fail('unexpected')), 'auth_required')
        def operation(token):
            raise denied(401)
        self.assertEqual(run_with_credentials(['first', 'second'], operation), 'auth_required')


class SourceCredentialTests(unittest.TestCase):
    def test_existing_source_repo_credential_is_last_fallback(self):
        calls = []
        def run(args, **kw):
            calls.append(kw['input'])
            if kw['input'] and 'path=owner/source.git' in kw['input']:
                return SimpleNamespace(returncode=0, stdout='password=fixture_source_token_123456789\n')
            return SimpleNamespace(returncode=1, stdout='')
        self.assertEqual(list(credential_candidates('owner/diagnostics', run, source_repo='owner/source')),
                         ['fixture_source_token_123456789'])
        self.assertEqual(len(calls), 4)
        self.assertIn('path=owner/source.git', calls[-1])
        self.assertTrue(all(value is None or 'host=github.com' in value for value in calls))
