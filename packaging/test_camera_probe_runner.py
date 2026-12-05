import sys
import tempfile
import unittest
from pathlib import Path
from camera_probe_runner import PASS, run_probe


class ProbeRunnerTests(unittest.TestCase):
    def run_code(self, code, timeout=5):
        return run_probe([sys.executable, '-c', code], timeout=timeout)

    def test_fast_success(self):
        for _ in range(5):
            self.assertEqual(self.run_code(f'print({PASS.decode()!r})'),
                             {'result': 'ok', 'exit_hex': '00000000'})

    def test_pass_then_failure(self):
        result = self.run_code(f'print({PASS.decode()!r}, flush=True); sys_exit=__import__("sys").exit; sys_exit(7)')
        self.assertEqual(result, {'result': 'nonzero', 'exit_hex': '00000007'})

    def test_zero_without_pass(self):
        self.assertEqual(self.run_code('print("not a probe")'),
                         {'result': 'missing-marker', 'exit_hex': '00000000'})

    def test_duplicate_pass_rejected(self):
        self.assertEqual(self.run_code(f'print({PASS.decode()!r}); print({PASS.decode()!r})')['result'], 'missing-marker')

    def test_pass_then_timeout(self):
        self.assertEqual(self.run_code(f'print({PASS.decode()!r}, flush=True); __import__("time").sleep(10)', .3),
                         {'result': 'timeout', 'exit_hex': ''})

    def test_missing_executable(self):
        with tempfile.TemporaryDirectory() as root:
            self.assertEqual(run_probe([str(Path(root) / 'missing')]),
                             {'result': 'launch-error', 'exit_hex': ''})


if __name__ == '__main__':
    unittest.main()
