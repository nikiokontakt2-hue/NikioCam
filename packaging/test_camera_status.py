import unittest
from camera_status import normalize_camera


class CameraStatusTests(unittest.TestCase):
    def test_allowed(self):
        for status, step, code in [('ready','complete',0),('built','publish',0),('failed','toolchain',1),('attempting','toolchain-install',-1),('failed','toolchain-install',1),('deferred','registration',75),('attempting','native',-1)]:
            record = dict(sha='a'*40, status=status, step=step, code=code, path='SECRET')
            result = normalize_camera(record)
            self.assertEqual(len(result), 4)
            self.assertNotIn('SECRET', str(result))

    def test_compiler_error_allowlist(self):
        record = dict(sha='a'*40, status='failed', step='protocol', code=1)
        for error in ('MSB8020', 'MSB8036', 'C1083', 'LNK2019'):
            self.assertEqual(normalize_camera(dict(record, build_error=error))['camera_setup_build_error'], error)
        for error in ('C:/private/path', 'MSB8020 secret', 'MSB12345', [], None):
            self.assertNotIn('camera_setup_build_error', normalize_camera(dict(record, build_error=error)))
        self.assertNotIn('camera_setup_build_error', normalize_camera(dict(record, step='registration', build_error='MSB8020')))

    def test_probe_exit_allowlist(self):
        record = dict(sha='a'*40, status='failed', step='probe-dll', code=1,
                      probe_result='nonzero', probe_exit='C0000005')
        result = normalize_camera(record)
        self.assertEqual(result['camera_setup_probe_result'], 'nonzero')
        self.assertEqual(result['camera_setup_probe_exit'], 'C0000005')
        for code in ('private/path', 'C0000005 extra', None, []):
            self.assertNotIn('camera_setup_probe_exit', normalize_camera(dict(record, probe_exit=code)))
        self.assertNotIn('camera_setup_probe_result', normalize_camera(dict(record, probe_result='secret')))
        self.assertNotIn('camera_setup_probe_result', normalize_camera(dict(record, step='registration')))

    def test_invalid(self):
        base = dict(sha='a'*40, status='ready', step='complete', code=0)
        for change in (dict(sha='path'), dict(status=[]), dict(step='private'), dict(code=False), dict(code=1), dict(step='enumeration')):
            self.assertEqual(normalize_camera(dict(base, **change)), {})
        self.assertEqual(normalize_camera(None), {})


if __name__ == '__main__':
    unittest.main()
