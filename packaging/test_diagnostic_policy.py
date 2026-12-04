import unittest
from diagnostic_policy import normalize_diagnostic, STEPS, MAX_ELAPSED_MS


class DiagnosticPolicyTests(unittest.TestCase):
    def test_all_known_steps(self):
        for stage, steps in STEPS.items():
            for step in steps:
                self.assertEqual(normalize_diagnostic({'step': step, 'elapsed_ms': 123}, stage),
                                 {'step': step, 'elapsed_ms': 123})

    def test_unknown_fields(self):
        self.assertEqual(normalize_diagnostic({'step': 'git-fetch', 'elapsed_ms': 1,
                                               'token': 'secret', 'log': 'private'}, 'preflight'),
                         {'step': 'git-fetch', 'elapsed_ms': 1})

    def test_mismatched_stage(self):
        self.assertEqual(normalize_diagnostic({'step': 'git-fetch'}, 'installer'), {})

    def test_invalid_steps(self):
        for step in ('C:/Users/private', 'password', [], None, 'git-fetch\nsecret'):
            self.assertEqual(normalize_diagnostic({'step': step}, 'preflight'), {})

    def test_invalid_duration(self):
        for value in (True, -1, 1.1, '100', MAX_ELAPSED_MS + 1):
            self.assertEqual(normalize_diagnostic({'elapsed_ms': value}, 'preflight'), {})

    def test_boundaries(self):
        for value in (0, MAX_ELAPSED_MS):
            self.assertEqual(normalize_diagnostic({'elapsed_ms': value}, 'preflight'), {'elapsed_ms': value})

    def test_legacy_or_invalid(self):
        for value in (None, {}, [], 'secret'):
            self.assertEqual(normalize_diagnostic(value, 'preflight'), {})

    def test_preflight_target_sha(self):
        value = {'target_sha': 'a' * 40, 'step': 'git-fetch'}
        self.assertEqual(normalize_diagnostic(value, 'preflight'), value)
        self.assertEqual(normalize_diagnostic(value, 'android'), {})
        self.assertEqual(normalize_diagnostic({'target_sha': 'private/path'}, 'preflight'), {})

    def test_component_status(self):
        value = {'step': 'recovery', 'component_status': 'recovered'}
        self.assertEqual(normalize_diagnostic(value, 'deployment'), value)
        self.assertEqual(normalize_diagnostic(value, 'preflight'), {})
        self.assertEqual(normalize_diagnostic({'component_status': 'secret'}, 'deployment'), {})

    def test_release_origin_allowlist(self):
        for stage in ('preflight', 'installer', 'distribution'):
            for origin in ('auto', 'manual', 'audit'):
                self.assertEqual(normalize_diagnostic({'release_origin': origin}, stage), {'release_origin': origin})
        for invalid in ('secret/path', [], {}, None, True):
            self.assertEqual(normalize_diagnostic({'release_origin': invalid}, 'distribution'), {})
        self.assertEqual(normalize_diagnostic({'release_origin': 'auto'}, 'android'), {})


    def test_native_gradle_status(self):
        value = {'step': 'gradle-debug', 'gradle_reason': 'dependency', 'gradle_exit': 1}
        self.assertEqual(normalize_diagnostic(value, 'android'), value)
        self.assertEqual(normalize_diagnostic(value, 'windows'), {})

    def test_gradle_raw_diagnostics_not_forwarded(self):
        for reason in ('C:/Users/private', 'token=secret', None, [], {}, True):
            value = {'step': 'gradle-debug', 'gradle_reason': reason, 'gradle_exit': True,
                     'stdout': 'SECRET', 'stderr': 'SECRET'}
            self.assertEqual(normalize_diagnostic(value, 'android'), {'step': 'gradle-debug'})

    def test_gradle_exit_bounds_and_scope(self):
        for native in (0, True, 1.5, '1', 2147483648, -2147483649):
            self.assertEqual(normalize_diagnostic({'step': 'gradle-clean', 'gradle_exit': native}, 'android'),
                             {'step': 'gradle-clean'})
        self.assertEqual(normalize_diagnostic({'step': 'sdk', 'gradle_reason': 'network', 'gradle_exit': 1}, 'android'),
                         {'step': 'sdk'})
        self.assertEqual(normalize_diagnostic({'step': 'gradle-clean', 'gradle_exit': -1}, 'android'),
                         {'step': 'gradle-clean', 'gradle_exit': -1})

    def test_sdk_discovery_categories(self):
        for step in ('sdk-config-invalid', 'sdk-configured-missing', 'sdk-auto-missing'):
            value = {'step': step, 'sdk_path': 'C:/Users/private', 'gradle_exit': 1}
            self.assertEqual(normalize_diagnostic(value, 'android'), {'step': step})
            self.assertEqual(normalize_diagnostic(value, 'windows'), {})
