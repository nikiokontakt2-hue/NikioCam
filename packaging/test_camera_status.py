import unittest
from camera_status import normalize_camera


class CameraStatusTests(unittest.TestCase):
    def test_allowed(self):
        for status, step, code in [('ready','complete',0),('built','publish',0),('failed','toolchain',1),('attempting','toolchain-install',-1),('failed','toolchain-install',1),('deferred','registration',75),('attempting','native',-1)]:
            record = dict(sha='a'*40, status=status, step=step, code=code, path='SECRET')
            result = normalize_camera(record)
            self.assertEqual(len(result), 4)
            self.assertNotIn('SECRET', str(result))

    def test_invalid(self):
        base = dict(sha='a'*40, status='ready', step='complete', code=0)
        for change in (dict(sha='path'), dict(status=[]), dict(step='private'), dict(code=False), dict(code=1), dict(step='enumeration')):
            self.assertEqual(normalize_camera(dict(base, **change)), {})
        self.assertEqual(normalize_camera(None), {})


if __name__ == '__main__':
    unittest.main()
