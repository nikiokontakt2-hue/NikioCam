import json
import tempfile
import unittest
from pathlib import Path
from builder_report import REPO, BASE, destination_status, safe_report, body, deliver, flush, heartbeat


def sample(mode='DEV', **kw):
    return dict(dict(mode=mode, sha='a'*40, version='0.6.83', utc='2026-11-30T12:00:00Z',
                     stage='manifest', result='success', code=0), **kw)


class FakeAPI:
    def __init__(self, private=True, name=REPO, issues=None, has_issues=True):
        self.private, self.name, self.has_issues = private, name, has_issues
        self.issues = [] if issues is None else issues
        self.writes = []
        self.history = []
    def __call__(self, method, suffix, data):
        if method == 'GET':
            if '/comments?' in suffix:
                return self.history[-10:]
            return self.issues if suffix else dict(private=self.private, full_name=self.name, has_issues=self.has_issues)
        self.writes.append((method, suffix, data))
        if method == 'POST' and suffix.endswith('/comments'):
            self.history.append(data)
        return {'number': 1}


class Tests(unittest.TestCase):
    def test_allowlist(self):
        data = sample(token='secret', log='C:/Users/private', error='password')
        text = body(safe_report(data, 'DEV'))
        for value in ('secret', 'private', 'password'):
            self.assertNotIn(value, text)
    def test_invalid(self):
        for kw in (dict(sha='secret'), dict(version='path'), dict(utc='secret'),
                   dict(stage='token'), dict(code=True), dict(result='success', stage='windows')):
            with self.assertRaises(ValueError): safe_report(sample(**kw), 'DEV')
    def test_deployment_test_failure_report(self):
        report = safe_report(sample(stage='deployment-tests', result='failed', code=1), 'DEV')
        self.assertIn('stage: deployment-tests', body(report))
        self.assertEqual(report['code'], 1)
        with self.assertRaises(ValueError):
            safe_report(sample(stage='deployment-tests'), 'DEV')

    def test_diagnostic_roundtrip(self):
        report = safe_report(sample(diagnostic={'step': 'integrity-record', 'elapsed_ms': 120,
                                               'secret': 'private-token'}), 'DEV')
        self.assertEqual(report['diagnostic'], {'step': 'integrity-record', 'elapsed_ms': 120})
        self.assertIn('step: integrity-record', body(report))
        self.assertIn('elapsed_ms: 120', body(report))
        self.assertNotIn('private-token', body(report))
        self.assertNotIn('diagnostic', safe_report(sample(diagnostic={'step': 'secret'}), 'DEV'))

    def test_public_and_wrong_repo(self):
        for api in (FakeAPI(False), FakeAPI(name='other/repo')):
            self.assertEqual(deliver(sample(), api, lambda: True), 'private_required')
            self.assertEqual(api.writes, [])
    def test_destination_identity_and_issues(self):
        self.assertEqual(REPO, 'nikiokontakt2-hue/NikioCam-Diagnostics')
        self.assertEqual(BASE, 'https://api.github.com/repos/' + REPO)
        api = FakeAPI(has_issues=False)
        self.assertEqual(deliver(sample(), api, lambda: True), 'issues_required')
        self.assertEqual(api.writes, [])
        self.assertEqual(destination_status(None), 'private_required')
        self.assertEqual(destination_status(dict(private=True, full_name=REPO)), 'issues_required')
        self.assertEqual(deliver(sample(), FakeAPI(name='nikiokontakt2-hue/NikioCam'), lambda: True), 'private_required')

    def test_issues_disabled_after_lookup(self):
        api = FakeAPI()
        def call(method, suffix, data):
            result = api(method, suffix, data)
            if suffix.startswith('/issues?'):
                api.has_issues = False
            return result
        self.assertEqual(deliver(sample(), call, lambda: True), 'issues_required')
        self.assertEqual(api.writes, [])

    def test_component_stage_contract(self):
        data = sample('OBS', stage='deployment', diagnostic={'step': 'recovery', 'component_status': 'recovered'})
        report = safe_report(data, 'OBS')
        self.assertIn('component_status: recovered', body(report))
        self.assertIn('step: recovery', body(report))
        with self.assertRaises(ValueError):
            safe_report(sample('OBS'), 'OBS')
        with self.assertRaises(ValueError):
            safe_report(sample(stage='deployment', result='failed', code=1), 'DEV')

    def test_heartbeat_no_build_claim_and_dedup(self):
        with tempfile.TemporaryDirectory() as root:
            directory = Path(root)
            api = FakeAPI(issues=[dict(title='NikioCam | REPORTER', number=5)])
            self.assertEqual(heartbeat(directory, api, lambda: True, 'no_reports'), 'sent')
            self.assertEqual(len(api.writes), 1)
            self.assertIn('Transport status: no_reports', api.writes[0][2]['body'])
            self.assertNotIn('success', api.writes[0][2]['body'])
            self.assertEqual(heartbeat(directory, api, lambda: True, 'no_reports'), 'sent')
            self.assertEqual(len(api.writes), 1)

    def test_heartbeat_checkout_context(self):
        with tempfile.TemporaryDirectory() as root:
            directory = Path(root)
            api = FakeAPI(issues=[dict(title='NikioCam | REPORTER', number=5)])
            fields = {'checkout_sha': 'a' * 40, 'checkout_version': '0.7.02-nikio', 'dev_queued': 2}
            self.assertEqual(heartbeat(directory, api, lambda: True, 'pending', fields), 'sent')
            self.assertIn('checkout_sha: ' + 'a' * 40, api.writes[0][2]['body'])
            self.assertIn('dev_queued: 2', api.writes[0][2]['body'])
            fields['checkout_sha'] = 'b' * 40
            self.assertEqual(heartbeat(directory, api, lambda: True, 'pending', fields), 'sent')
            self.assertEqual(len(api.writes), 2)

    def test_heartbeat_private_gate_and_opt_out(self):
        with tempfile.TemporaryDirectory() as root:
            for api, enabled, expected in ((FakeAPI(False), True, 'private_required'),
                                           (FakeAPI(), False, 'disabled'),
                                           (FakeAPI(has_issues=False), True, 'issues_required'),
                                           (FakeAPI(), True, 'reporter_issue_missing')):
                self.assertEqual(heartbeat(Path(root), api, lambda: enabled, 'no_reports'), expected)
                self.assertEqual(api.writes, [])

    def test_opt_out(self):
        api = FakeAPI()
        self.assertEqual(deliver(sample(), api, lambda: False), 'disabled')
        self.assertEqual(api.writes, [])
    def test_existing_closed(self):
        api = FakeAPI(issues=[dict(title='NikioCam | DEV', number=9, state='closed', body='old')])
        self.assertEqual(deliver(sample(result='failed', code=1), api, lambda: True), 'sent')
        self.assertEqual(api.writes[0][1], '/issues/9/comments')
        self.assertIn('result: failed', api.writes[0][2]['body'])
        self.assertEqual(api.writes[1][1], '/issues/9')
        self.assertEqual(api.writes[1][2]['state'], 'open')
    def test_failed_history_before_receipt_and_dedup(self):
        report = sample(result='failed', code=1)
        api = FakeAPI(issues=[dict(title='NikioCam | DEV', number=1, state='open', body=body(report))])
        self.assertEqual(deliver(report, api, lambda: True), 'sent')
        self.assertEqual(deliver(report, api, lambda: True), 'sent')
        self.assertEqual(len(api.history), 1)

    def test_release_incomplete(self):
        data = sample('RELEASE', stage='installer', result='incomplete')
        api = FakeAPI(issues=[dict(title='NikioCam | DEV', number=1)])
        self.assertEqual(deliver(safe_report(data, 'RELEASE'), api, lambda: True), 'sent')
        self.assertEqual(len(api.writes), 1)
        self.assertEqual(api.writes[0][2]['title'], 'NikioCam | RELEASE')
    def test_duplicate(self):
        api = FakeAPI(issues=[dict(title='NikioCam | DEV', number=i) for i in (1, 2)])
        self.assertEqual(deliver(sample(), api, lambda: True), 'duplicate_issue')
        self.assertEqual(api.writes, [])
    def test_no_duplicate_update(self):
        api = FakeAPI(issues=[dict(title='NikioCam | DEV', number=1, state='closed', body=body(sample()))])
        self.assertEqual(deliver(sample(), api, lambda: True), 'sent')
        self.assertEqual(api.writes, [])
    def test_visibility_changes(self):
        api = FakeAPI()
        def call(method, suffix, data):
            result = api(method, suffix, data)
            if not suffix: api.private = False
            return result
        self.assertEqual(deliver(sample(), call, lambda: True), 'private_required')
        self.assertEqual(api.writes, [])
    def test_offline_retry_and_receipt(self):
        with tempfile.TemporaryDirectory() as root:
            p = Path(root)
            (p/'reporting.enabled').touch()
            (p/'report-DEV.json').write_text(json.dumps(sample()))
            self.assertEqual(flush(p, lambda: None), 'auth_required')
            def fail(*args): raise OSError('private detail')
            with self.assertRaises(OSError): flush(p, lambda:'token', fail)
            self.assertFalse((p/'sent-diagnostics-DEV.txt').exists())
            api = FakeAPI()
            self.assertEqual(flush(p, lambda:'token', lambda t,*args: api(*args)), 'up_to_date')
            count = len(api.writes)
            self.assertEqual(flush(p, lambda:'token', lambda t,*args: api(*args)), 'up_to_date')
            self.assertEqual(len(api.writes), count)


if __name__ == '__main__': unittest.main()
