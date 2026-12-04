import unittest
from urllib.error import HTTPError
from reporter_auth import select_credential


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
