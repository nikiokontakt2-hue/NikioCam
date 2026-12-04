import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from builder_test_evidence import normalize_evidence, summarize, write_evidence, NAME_LIMIT, DEPLOYMENT_MODULES, main
from builder_report import safe_report, body
from test_builder_report import sample


def record(**kw):
    return dict(dict(run=3, failures=1, errors=0, skipped=0, expected_failures=0,
                     unexpected_successes=0, successful=False, failed_tests=[]), **kw)


class EvidenceTests(unittest.TestCase):
    def test_subtest_parameters_never_exported(self):
        class Cases(unittest.TestCase):
            def test_case(self):
                with self.subTest(token='PRIVATE-PARAMETER'):
                    self.fail('PRIVATE-ERROR')
        result = unittest.TextTestRunner(stream=io.StringIO()).run(unittest.defaultTestLoader.loadTestsFromTestCase(Cases))
        evidence = summarize(result)
        self.assertEqual(evidence['run'], 1)
        self.assertEqual(evidence['failures'], 1)
        self.assertEqual(evidence['failed_tests'], ['test_builder_test_evidence.Cases.test_case'])
        self.assertNotIn('PRIVATE', json.dumps(evidence))

    def test_setup_error_not_fake_pass(self):
        class Cases(unittest.TestCase):
            @classmethod
            def setUpClass(cls):
                raise RuntimeError('private')
            def test_case(self): pass
        result = unittest.TextTestRunner(stream=io.StringIO()).run(unittest.defaultTestLoader.loadTestsFromTestCase(Cases))
        evidence = summarize(result)
        self.assertEqual(evidence['run'], 0)
        self.assertEqual(evidence['errors'], 1)
        self.assertFalse(evidence['successful'])
        self.assertEqual(evidence['failed_tests'], [])

    def test_skip_expected_unexpected(self):
        class Cases(unittest.TestCase):
            @unittest.skip('secret')
            def test_skip(self): pass
            @unittest.expectedFailure
            def test_expected(self): self.fail('secret')
            @unittest.expectedFailure
            def test_unexpected(self): pass
        result = unittest.TextTestRunner(stream=io.StringIO()).run(unittest.defaultTestLoader.loadTestsFromTestCase(Cases))
        e = summarize(result)
        self.assertEqual((e['run'], e['skipped'], e['expected_failures'], e['unexpected_successes']), (3,1,1,1))
        self.assertFalse(e['successful'])
        self.assertEqual(e['failed_tests'], ['test_builder_test_evidence.Cases.test_unexpected'])

    def test_allowlist(self):
        e = normalize_evidence({'receiver': record(failed_tests=['test_a.C.test_b', 'secret path', 'test_a.C.test_b', 'test_a.C.test_b[x]'], log='secret'), 'unknown': record()})
        self.assertEqual(e['receiver']['failed_tests'], ['test_a.C.test_b'])
        self.assertNotIn('log', e['receiver'])
        self.assertNotIn('unknown', e)

    def test_invalid_counts(self):
        for kw in ({'run': True}, {'errors': -1}, {'run': 1000001}, {'successful': True}):
            self.assertEqual(normalize_evidence({'receiver': record(**kw)}), {})

    def test_java_allowlist(self):
        e = normalize_evidence({'android': record(failed_tests=['ThermalPolicyTest', 'UpdateReservationTest', 'PrivateTest'])})
        self.assertEqual(e['android']['failed_tests'], ['ThermalPolicyTest', 'UpdateReservationTest'])

    def test_name_limit(self):
        e = normalize_evidence({'receiver': record(failed_tests=[f'test_a.C.test_{i}' for i in range(100)])})
        self.assertEqual(len(e['receiver']['failed_tests']), NAME_LIMIT)

    def test_report_roundtrip(self):
        e = safe_report(sample(tests={'receiver': record(failed_tests=['test_a.C.test_b'], secret='password')}), 'DEV')
        text = body(e)
        self.assertIn('receiver: run=3, failures=1', text)
        self.assertIn('test_a.C.test_b', text)
        self.assertNotIn('password', text)
        self.assertNotIn('android:', text)

    def test_atomic_file_and_io_failure(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            write_evidence(p, 'receiver', record())
            self.assertEqual(json.loads((p/'receiver.json').read_text()), record())
            with patch('builder_test_evidence.os.replace', side_effect=OSError('secret')):
                write_evidence(p, 'receiver', record(run=5))
            self.assertEqual(json.loads((p/'receiver.json').read_text()), record())

    def test_deployment_runner_required_modules(self):
        import sys
        from unittest.mock import Mock
        self.assertIn('test_obs_deploy', DEPLOYMENT_MODULES)
        self.assertIn('test_host_transaction', DEPLOYMENT_MODULES)
        self.assertIn('test_link_test_fixture', DEPLOYMENT_MODULES)
        case = unittest.FunctionTestCase(lambda: None)
        with tempfile.TemporaryDirectory() as folder:
            original_path = sys.path[:]
            try:
                with patch('sys.argv', ['builder_test_evidence.py', 'deployment', folder]), \
                     patch('builder_test_evidence.unittest.defaultTestLoader.loadTestsFromName',
                           side_effect=lambda _: unittest.TestSuite([case])) as load:
                    self.assertEqual(main(), 0)
                    self.assertEqual([call.args[0] for call in load.call_args_list], list(DEPLOYMENT_MODULES))
                result = json.loads((Path(folder) / 'deployment.json').read_text())
                self.assertEqual(result['run'], len(DEPLOYMENT_MODULES))
                self.assertTrue(result['successful'])
                with patch('sys.argv', ['builder_test_evidence.py', 'deployment', folder]), \
                     patch('builder_test_evidence.unittest.defaultTestLoader.loadTestsFromName',
                           return_value=unittest.TestSuite()):
                    with self.assertRaisesRegex(RuntimeError, 'Empty required deployment module'):
                        main()
            finally:
                sys.path[:] = original_path

    def test_deployment_identifiers_and_counts(self):
        value = record(failed_tests=['test_obs_deploy.ObsDeployTests.test_link'])
        report = safe_report(sample(stage='deployment-tests', result='failed', code=1,
                                    tests={'deployment': value}), 'DEV')
        self.assertEqual(report['tests']['deployment']['failed_tests'], value['failed_tests'])
        self.assertIn('deployment: run=3, failures=1', body(report))
        self.assertIn('test_obs_deploy.ObsDeployTests.test_link', body(report))

    def test_legacy_no_evidence(self):
        self.assertNotIn('tests', safe_report(sample(), 'DEV'))
