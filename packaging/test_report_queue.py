import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from builder_report import body, deliver, flush, pending, safe_report, QUEUE_LIMIT, BATCH_LIMIT
from test_builder_report import sample, FakeAPI


class QueueTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root/'reporting.enabled').touch()
        self.api = FakeAPI()

    def put(self, index, mode='DEV', **kw):
        data = sample(mode, sha=f'{index:040x}', **kw)
        spool = self.root / ('report-queue-' + mode)
        spool.mkdir(exist_ok=True)
        (self.root / ('report-' + mode + '.json')).write_text(json.dumps(data))
        path = spool / f'{index:020d}.json'
        path.write_text(json.dumps(data))
        return path

    def flush(self):
        return flush(self.root, lambda: 'token', lambda token,*args: self.api(*args))

    def test_batch_and_order(self):
        for i in range(1, 7): self.put(i)
        self.assertEqual(self.flush(), 'pending')
        self.assertEqual(len(list((self.root/'report-queue-DEV').glob('*.json'))), 2)
        self.assertEqual(self.flush(), 'pending')
        self.assertEqual(self.flush(), 'up_to_date')
        writes = [x[2]['body'] for x in self.api.writes if 'body' in x[2]]
        self.assertEqual(writes, [body(sample(sha=f'{i:040x}')) for i in range(1,7)])

    def test_network_failure_keeps_queue(self):
        path = self.put(1)
        def fail(*args): raise OSError('offline')
        with self.assertRaises(OSError): flush(self.root, lambda:'token', fail)
        self.assertTrue(path.exists())
        self.assertEqual(self.flush(), 'pending')
        self.assertFalse(path.exists())

    def test_receipt_before_delete_crash(self):
        path = self.put(1)
        payload = path.read_bytes()
        self.flush()
        path.write_bytes(payload)
        count = len(self.api.writes)
        self.flush()
        self.assertEqual(len(self.api.writes), count)
        self.assertFalse(path.exists())

    def test_overflow_latest_fallback(self):
        self.put(1)
        latest = sample(sha='b'*40)
        (self.root/'report-DEV.json').write_text(json.dumps(latest))
        self.assertEqual(self.flush(), 'pending')
        self.assertEqual(self.flush(), 'up_to_date')
        self.assertEqual([x[2]['body'] for x in self.api.writes if 'body' in x[2]][-1], body(latest))

    def test_mode_isolation(self):
        self.put(1).write_text('invalid')
        other = self.put(2, 'RELEASE', stage='installer', result='incomplete')
        self.assertEqual(self.flush(), 'report_error')
        self.assertFalse(other.exists())
        self.assertEqual(self.api.writes[0][2]['title'], 'NikioCam | RELEASE')

    def test_limit(self):
        for i in range(QUEUE_LIMIT+1): self.put(i)
        self.assertEqual(self.flush(), 'report_error')
        self.assertEqual(self.api.writes, [])

    def test_dev_sha(self):
        data = sample('RELEASE', stage='installer', result='incomplete', last_dev_sha='b'*40)
        self.assertIn('last_dev_sha: '+'b'*40, body(safe_report(data, 'RELEASE')))
        data['last_dev_sha'] = 'private path'
        self.assertNotIn('last_dev_sha', safe_report(data, 'RELEASE'))
        self.assertNotIn('last_dev_sha', safe_report(sample(last_dev_sha='b'*40), 'DEV'))

    def test_old_destination_receipt_not_reused(self):
        path = self.put(1)
        old = self.root / 'sent-DEV.txt'
        old.write_text(hashlib.sha256(body(sample(sha=f'{1:040x}')).encode()).hexdigest())
        self.assertEqual(self.flush(), 'pending')
        self.assertFalse(path.exists())
        self.assertTrue((self.root / 'sent-diagnostics-DEV.txt').exists())
        self.assertTrue(self.api.writes)

    def test_disabled_issues_preserve_queue(self):
        path = self.put(1)
        self.api.has_issues = False
        self.assertEqual(self.flush(), 'issues_required')
        self.assertTrue(path.exists())
        self.assertEqual(self.api.writes, [])

    def test_public_gate_preserves_queue(self):
        path = self.put(1)
        self.api.private = False
        self.assertEqual(self.flush(), 'private_required')
        self.assertTrue(path.exists())
        self.assertEqual(self.api.writes, [])

    def test_recheck_after_creation(self):
        api = FakeAPI()
        def call(method, suffix, data):
            value = api(method, suffix, data)
            if method == 'POST': api.private = False
            return value
        self.assertEqual(deliver(sample(), call, lambda: True), 'private_required')
        self.assertEqual([x[0] for x in api.writes], ['POST'])

    def test_no_data_not_success(self):
        self.assertEqual(self.flush(), 'no_reports')
        self.assertEqual(self.api.writes, [])

    def test_component_snapshot_and_dedup(self):
        from test_component_diagnostic import state
        path = self.root / 'deploy-obs.json'
        path.write_text(json.dumps(state(status='deferred', code=75)))
        self.assertEqual(self.flush(), 'up_to_date')
        self.assertIn('component_status: deferred', self.api.writes[0][2]['body'])
        count = len(self.api.writes)
        path.write_text(json.dumps(state(status='deferred', code=75, utc='2026-12-03T12:01:00Z', elapsed_ms=456)))
        self.assertEqual(self.flush(), 'up_to_date')
        self.assertEqual(len(self.api.writes), count)
        path.write_text(json.dumps(state(operation='recovery', status='recovered')))
        self.assertEqual(self.flush(), 'up_to_date')
        self.assertIn('component_status: recovered', self.api.writes[count][2]['body'])

    def test_latest_snapshot_before_queue(self):
        self.put(1)
        self.assertEqual(len(pending(self.root,'DEV')), 1)
        self.flush()
        item = pending(self.root,'DEV')[0]
        self.assertIsNone(item[0])
        self.assertEqual(item[1]['sha'], f'{1:040x}')


    def test_explicit_opt_out_keeps_queued_reports(self):
        path = self.put(1)
        (self.root/'reports-disabled').touch()
        self.assertEqual(self.flush(), 'disabled')
        self.assertTrue(path.exists())
        self.assertEqual(self.api.writes, [])
        (self.root/'reports-disabled').unlink()
        (self.root/'reporting.enabled').unlink()
        self.assertEqual(self.flush(), 'pending')
        self.assertFalse(path.exists())
