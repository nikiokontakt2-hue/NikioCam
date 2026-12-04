import json
import unittest
from component_diagnostic import component_report


def state(**kw):
    return dict(dict(sha='a'*40, version='0.7.00-nikio', utc='2026-12-03T12:00:00Z',
                     operation='automatic', status='success', code=0, elapsed_ms=123), **kw)


class ComponentTests(unittest.TestCase):
    def test_success(self):
        for mode in ('ANDROID', 'OBS'):
            r = component_report(state(), mode)
            self.assertEqual((r['mode'], r['stage'], r['result'], r['code']), (mode, 'deployment', 'success', 0))
            self.assertEqual(r['diagnostic']['component_status'], 'success')

    def test_attempt_defer_failure(self):
        for status, code, result in (('attempting', -1, 'incomplete'), ('deferred', 75, 'incomplete'), ('failed', 1, 'failed')):
            r = component_report(state(status=status, code=code), 'OBS')
            self.assertEqual((r['result'], r['code'], r['diagnostic']['component_status']), (result, code, status))

    def test_recovery(self):
        r = component_report(state(operation='recovery', status='recovered'), 'ANDROID')
        self.assertEqual(r['diagnostic']['step'], 'recovery')
        self.assertEqual(r['diagnostic']['component_status'], 'recovered')

    def test_signed_obs(self):
        r = component_report(state(operation='signed-release'), 'OBS')
        self.assertEqual(r['diagnostic']['step'], 'signed-release')
        with self.assertRaises(ValueError):
            component_report(state(operation='signed-release'), 'ANDROID')

    def test_no_private_fields(self):
        r = component_report(state(serial='PRIVATE', token='SECRET', log='PASSWORD'), 'OBS')
        self.assertNotIn('PRIVATE', json.dumps(r))
        self.assertNotIn('SECRET', json.dumps(r))
        self.assertNotIn('PASSWORD', json.dumps(r))

    def test_legacy_not_invented(self):
        self.assertIsNone(component_report({'sha': 'a'*40, 'status': 'success', 'code': 0}, 'OBS'))

    def test_invalid_outcomes(self):
        for kw in (dict(status='other'), dict(code=True), dict(status='deferred'),
                   dict(status='failed'), dict(status='attempting'), dict(status='recovered'),
                   dict(operation='recovery'), dict(operation='unknown')):
            with self.subTest(kw=kw), self.assertRaises(ValueError):
                component_report(state(**kw), 'OBS')

    def test_invalid_inputs(self):
        for data, mode in ((None, 'OBS'), (state(), 'DEV')):
            with self.assertRaises(ValueError):
                component_report(data, mode)


if __name__ == '__main__':
    unittest.main()
