import sys
from pathlib import Path
import tempfile
import unittest
import json
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from runtime_policy import RetryBackoff, save_json_atomic


class RuntimePolicyTests(unittest.TestCase):
    def test_retry_bounds(self):
        policy = RetryBackoff()
        self.assertEqual([policy.next_delay(0) for _ in range(7)], [0.5, 1, 2, 4, 8, 8, 8])

    def test_retry_reset(self):
        policy = RetryBackoff()
        for _ in range(5):
            policy.next_delay(0)
        self.assertEqual(policy.next_delay(15), 0.5)

    def test_atomic_replacement(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "settings.json"
            save_json_atomic(path, {"value": 1})
            save_json_atomic(path, {"value": 2})
            self.assertEqual(json.loads(path.read_text()), {"value": 2})
            self.assertEqual(len(list(Path(folder).iterdir())), 1)

    def test_invalid_data_preserves_original(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "settings.json"
            save_json_atomic(path, {"value": 1})
            with self.assertRaises(ValueError):
                save_json_atomic(path, {"value": float("nan")})
            self.assertEqual(json.loads(path.read_text()), {"value": 1})
            self.assertEqual(len(list(Path(folder).iterdir())), 1)
