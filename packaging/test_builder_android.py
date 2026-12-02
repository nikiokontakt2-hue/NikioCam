import unittest
from builder_android import signer, installed_version, base_path


class AndroidTests(unittest.TestCase):
    def test_signer(self):
        self.assertEqual(signer('Signer #1 certificate SHA-256 digest: ' + 'A'*64), 'a'*64)

    def test_bad_signer(self):
        for value in ('', 'Signer #1 certificate SHA-256 digest: abc', '\n'.join('Signer #%d certificate SHA-256 digest: '%i + 'a'*64 for i in (1, 2))):
            with self.assertRaises(ValueError):
                signer(value)

    def test_version(self):
        self.assertEqual(installed_version('  versionCode=686 minSdk=23'), 686)

    def test_bad_version(self):
        for value in ('', 'versionCode=1\nversionCode=2'):
            with self.assertRaises(ValueError):
                installed_version(value)

    def test_base(self):
        self.assertEqual(base_path('package:/data/app/~~abc==/com.wificamobs.app-xyz/base.apk'), '/data/app/~~abc==/com.wificamobs.app-xyz/base.apk')

    def test_bad_base(self):
        for value in ('', 'package:/base.apk;bad', 'package:/data/base.apk\npackage:/data/split.apk'):
            with self.assertRaises(ValueError):
                base_path(value)
