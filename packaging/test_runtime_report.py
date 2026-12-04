import json
import tempfile
import unittest
from pathlib import Path
from runtime_report import send_runtime


class RuntimeReportTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / 'snapshot.json'
        self.path.write_text(json.dumps(dict(version='0.7.09', utc='2026-12-04T08:00:00Z',
                                              elapsed_s=60, url='SECRET')))
        self.writes = []
        self.allowed = True
        self.destination = 'ready'
        self.issue = {'title': 'NikioCam | RUNTIME', 'number': 6}
        self.fail = False

    def call(self, method, suffix, data):
        if method == 'GET':
            return [self.issue] if suffix else self.destination
        self.writes.append(data)
        if self.fail:
            raise OSError('offline')
        self.issue.update(data)
        return self.issue

    def send(self):
        return send_runtime(self.path, self.root, self.call, lambda: self.allowed,
                            lambda v: v, lambda p, v: p.write_text(v))

    def test_delivery_dedup(self):
        self.assertEqual(self.send(), 'sent')
        self.assertEqual(self.send(), 'sent')
        self.assertEqual(len(self.writes), 1)
        self.assertNotIn('SECRET', self.writes[0]['body'])
        self.assertIn('not OBS rendering', self.writes[0]['body'])

    def test_opt_out(self):
        self.allowed = False
        self.assertEqual(self.send(), 'disabled')
        self.assertEqual(self.writes, [])

    def test_private_gate(self):
        self.destination = 'private_required'
        self.assertEqual(self.send(), 'private_required')
        self.assertEqual(self.writes, [])

    def test_retry(self):
        self.fail = True
        with self.assertRaises(OSError): self.send()
        self.assertFalse((self.root / 'sent-runtime.txt').exists())
        self.fail = False
        self.assertEqual(self.send(), 'sent')

    def test_missing(self):
        self.path.unlink()
        self.assertEqual(self.send(), 'no_reports')
        self.assertEqual(self.writes, [])

    def test_oversized(self):
        self.path.write_text('x'*16385)
        with self.assertRaises(ValueError): self.send()
        self.assertEqual(self.writes, [])
