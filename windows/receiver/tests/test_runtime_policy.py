import sys
from pathlib import Path
import tempfile
import unittest
import json
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from runtime_policy import RetryBackoff, save_json_atomic, diagnostic_json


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

    def test_diagnostics_nonfinite_values(self):
        original = {"phone":{"fps":float("nan")},"samples":[0,float("inf"),-float("inf"),None,False],"profile":(1920,1080,60)}
        clean = diagnostic_json(original)
        self.assertEqual(clean["phone"],{"fps":None})
        self.assertEqual(clean["samples"],[0,None,None,None,False])
        self.assertEqual(clean["profile"],[1920,1080,60])
        self.assertEqual(clean["nonfinite_values_replaced"],3)
        self.assertNotEqual(original["phone"]["fps"],original["phone"]["fps"])
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "report.json"
            save_json_atomic(path,clean)
            self.assertEqual(json.loads(path.read_text()),clean)

    def test_diagnostics_valid_values(self):
        data = {"fps":60.0,"temperature":0,"unknown":None,"text":"NikioCam"}
        self.assertEqual(diagnostic_json(data),{**data,"nonfinite_values_replaced":0})
