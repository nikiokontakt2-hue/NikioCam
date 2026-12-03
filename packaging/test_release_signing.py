import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
from release_signing import stage_apk, verify_signer

PIN = 'a' * 64
OUT = 'Signer #1 certificate SHA-256 digest: ' + PIN


class SigningTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.source = self.root / 'release.apk'
        self.dest = self.root / 'verified.apk'
        self.source.write_bytes(b'fake apk')

    def stage(self, run, pin=PIN):
        return stage_apk(self.source, self.dest, 'java', 'apksigner.jar', pin, run)

    def test_pinned_signer(self):
        self.assertEqual(verify_signer(OUT, PIN.upper()), PIN)

    def test_missing_wrong_multiple_signers(self):
        for out in ('', OUT.replace(PIN, 'b' * 64), OUT + '\n' + OUT):
            with self.assertRaises(ValueError):
                verify_signer(out, PIN)

    def test_invalid_pin(self):
        for pin in ('', None, 'a' * 63):
            run = Mock()
            with self.assertRaises(ValueError):
                self.stage(run, pin)
            run.assert_not_called()

    def test_verified_copy(self):
        run = Mock(return_value=Mock(returncode=0, stdout=OUT))
        self.stage(run)
        self.assertEqual(self.source.read_bytes(), self.dest.read_bytes())
        self.assertEqual(run.call_args.args[0][:5], ['java', '-jar', 'apksigner.jar', 'verify', '--print-certs'])

    def test_failed_verifier(self):
        run = Mock(return_value=Mock(returncode=1, stdout=OUT))
        with self.assertRaises(ValueError):
            self.stage(run)
        self.assertFalse(self.dest.exists())

    def test_source_mutation(self):
        def run(*args, **kwargs):
            self.source.write_bytes(b'changed')
            return Mock(returncode=0, stdout=OUT)
        with self.assertRaises(ValueError):
            self.stage(run)
        self.assertFalse(self.dest.exists())

    def test_no_overwrite(self):
        self.dest.write_bytes(b'previous')
        run = Mock()
        with self.assertRaises(ValueError):
            self.stage(run)
        run.assert_not_called()
        self.assertEqual(self.dest.read_bytes(), b'previous')
