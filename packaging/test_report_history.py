import unittest
from report_history import archive_failure


class Fake:
    def __init__(self):
        self.comments = []
        self.writes = []
        self.reads = []
        self.status = 'ready'
        self.enabled = True
        self.fail_after_write = False

    def call(self, method, suffix, payload):
        if method == 'GET':
            self.reads.append(suffix)
            if not suffix:
                return self.status
            page = int(suffix.rsplit('=', 1)[1])
            return self.comments[(page - 1) * 10:page * 10]
        self.writes.append((suffix, payload))
        self.comments.append(payload)
        if self.fail_after_write:
            raise OSError('simulated lost response')
        return {'id': len(self.comments)}

    def archive(self, body='safe failure', **kw):
        issue = dict(number=1, comments=len(self.comments), **kw)
        return archive_failure(issue, body, self.call, lambda: self.enabled, lambda v: v)


class HistoryTests(unittest.TestCase):
    def test_write_and_repeat(self):
        f = Fake()
        self.assertEqual(f.archive(), 'sent')
        self.assertEqual(f.archive(), 'sent')
        self.assertEqual(len(f.writes), 1)
        self.assertTrue(f.writes[0][1]['body'].endswith('safe failure'))

    def test_new_failure(self):
        f = Fake()
        f.archive('first failure')
        f.archive('second failure')
        self.assertEqual(len(f.comments), 2)

    def test_lost_response(self):
        f = Fake()
        f.fail_after_write = True
        with self.assertRaises(OSError):
            f.archive()
        f.fail_after_write = False
        self.assertEqual(f.archive(), 'sent')
        self.assertEqual(len(f.writes), 1)

    def test_recent_pages(self):
        f = Fake()
        f.comments = [{'body': 'old'}] * 100
        self.assertEqual(f.archive(), 'sent')
        f.reads.clear()
        self.assertEqual(f.archive(), 'sent')
        self.assertEqual(len(f.writes), 1)
        self.assertLessEqual(len(f.reads), 2)

    def test_private_gate(self):
        f = Fake()
        f.status = 'private_required'
        self.assertEqual(f.archive(), 'private_required')
        self.assertEqual(f.writes, [])

    def test_opt_out(self):
        f = Fake()
        f.enabled = False
        self.assertEqual(f.archive(), 'disabled')
        self.assertEqual(f.writes, [])

    def test_invalid_issue_and_body(self):
        f = Fake()
        for issue in ({'number': True}, {'number': 0}, {'number': 1, 'comments': -1}):
            self.assertEqual(archive_failure(issue, 'safe', f.call, lambda: True, lambda v: v), 'invalid_issue')
        self.assertEqual(f.archive('x' * 16385), 'report_error')
        self.assertEqual(f.writes, [])

    def test_malformed_comments(self):
        f = Fake()
        self.assertEqual(archive_failure({'number': 1}, 'safe', lambda *args: {}, lambda: True, lambda v: v), 'report_error')
