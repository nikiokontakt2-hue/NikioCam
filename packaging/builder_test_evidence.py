"""Bounded structured unittest evidence; never serialize exception messages or parameters."""
import argparse
import json
import os
import re
import sys
import unittest
from pathlib import Path

SUITES = ('reporter', 'receiver', 'android', 'deployment')
DEPLOYMENT_MODULES = (
    'test_builder_android', 'test_update_guard', 'test_obs_deploy',
    'test_obs_recovery', 'test_release_signing', 'test_installer_policy',
    'test_obs_process_policy', 'test_android_outcome', 'test_diagnostic_policy',
    'test_component_diagnostic', 'test_obs_install_transaction',
    'test_obs_install_integration', 'test_host_transaction', 'test_link_test_fixture',
    'test_camera_bundle', 'test_camera_status', 'test_dev_resume', 'test_camera_probe_runner',
)
COUNTS = ('run', 'failures', 'errors', 'skipped', 'expected_failures', 'unexpected_successes')
NAME_LIMIT = 24
PY_NAME = re.compile(r'test_[A-Za-z0-9_]{1,64}\.[A-Za-z_][A-Za-z0-9_]{0,63}\.test_[A-Za-z0-9_]{1,64}', re.ASCII)
JAVA_NAMES = frozenset(name + 'Test' for name in ('AdaptiveExposure', 'ThermalPolicy', 'CongestionPolicy', 'SelectionPolicy', 'PowerPolicy', 'FpsWindow', 'SensorSample', 'BitrateUiGate', 'UpdateReservation', 'EnergyContinuity', 'CongestionContinuity'))


def normalize_evidence(value):
    """Only known suites, bounded integers and source identifiers survive."""
    clean = {}
    if not isinstance(value, dict):
        return clean
    for suite in SUITES:
        record = value.get(suite)
        if not isinstance(record, dict):
            continue
        if not all(type(record.get(k)) is int and 0 <= record[k] <= 1000000 for k in COUNTS):
            continue
        if type(record.get('successful')) is not bool:
            continue
        if record['successful'] != (record['failures'] + record['errors'] + record['unexpected_successes'] == 0):
            continue
        names = record.get('failed_tests', [])
        if not isinstance(names, list):
            names = []
        safe = []
        for name in names[:NAME_LIMIT]:
            if isinstance(name, str) and (name in JAVA_NAMES if suite == 'android' else bool(PY_NAME.fullmatch(name))) and name not in safe:
                safe.append(name)
        clean[suite] = {k: record[k] for k in COUNTS}
        clean[suite].update(successful=record['successful'], failed_tests=safe)
    return clean


def source_name(test):
    # A subtest id contains arbitrary parameter repr. Use its parent method only.
    if isinstance(test, unittest.case._SubTest):
        test = test.test_case
    cls = type(test)
    name = '.'.join((cls.__module__, cls.__name__, getattr(test, '_testMethodName', '')))
    return name if PY_NAME.fullmatch(name) else None


def summarize(result):
    names = []
    for test, _ in result.failures + result.errors:
        name = source_name(test)
        if name and name not in names and len(names) < NAME_LIMIT:
            names.append(name)
    for test in result.unexpectedSuccesses:
        name = source_name(test)
        if name and name not in names and len(names) < NAME_LIMIT:
            names.append(name)
    return dict(run=result.testsRun, failures=len(result.failures), errors=len(result.errors),
                skipped=len(result.skipped), expected_failures=len(result.expectedFailures),
                unexpected_successes=len(result.unexpectedSuccesses), successful=result.wasSuccessful(),
                failed_tests=names)


def write_evidence(directory, suite, record):
    path = directory / (suite + '.json')
    tmp = path.with_suffix('.tmp')
    try:
        tmp.write_text(json.dumps(record), encoding='utf-8')
        os.replace(tmp, path)
    except OSError:
        print('Nie zapisano licznikow testow.', file=sys.stderr)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('suite', choices=('reporter', 'receiver', 'deployment'))
    parser.add_argument('directory', type=Path, nargs='?')
    args = parser.parse_args()
    sys.path.insert(0, str(Path.cwd()))
    start = Path(__file__).resolve().parent if args.suite in ('reporter', 'deployment') else Path.cwd() / 'tests'
    if args.suite == 'deployment':
        sys.path.insert(0, str(start))
        suite = unittest.TestSuite()
        for module in DEPLOYMENT_MODULES:
            tests = unittest.defaultTestLoader.loadTestsFromName(module)
            if not tests.countTestCases():
                raise RuntimeError('Empty required deployment module: ' + module)
            suite.addTests(tests)
    else:
        suite = unittest.defaultTestLoader.discover(str(start), pattern='test_*.py')
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if args.directory is not None:
        write_evidence(args.directory, args.suite, summarize(result))
    return 0 if result.wasSuccessful() else 1


if __name__ == '__main__':
    sys.exit(main())
