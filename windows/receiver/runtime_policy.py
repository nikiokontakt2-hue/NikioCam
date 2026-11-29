"""Small independently testable receiver policies."""
from __future__ import annotations
import json
import os
import tempfile
from pathlib import Path
import math


class RetryBackoff:
    def __init__(self):
        self.failures = 0

    def next_delay(self, healthy_seconds: float) -> float:
        if healthy_seconds >= 15:
            self.failures = 0
        self.failures = min(self.failures + 1, 5)
        return min(8.0, 0.5 * 2 ** (self.failures - 1))


def save_json_atomic(path: Path, data: dict) -> None:
    temp = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                         prefix=path.name + ".", suffix=".tmp", delete=False) as out:
            temp = Path(out.name)
            json.dump(data, out, ensure_ascii=False, indent=2, allow_nan=False)
        os.replace(temp, path)
    finally:
        if temp is not None and temp.exists():
            temp.unlink()


def diagnostic_json(data):
    """Replace non-finite telemetry with null, leaving live state untouched.

    Settings remain strict. Only explicit diagnostic exports use this helper.
    """
    replaced = 0

    def visit(value):
        nonlocal replaced
        if isinstance(value, float) and not math.isfinite(value):
            replaced += 1
            return None
        if isinstance(value, dict):
            return {key: visit(item) for key, item in value.items()}
        if isinstance(value, (list, tuple)):
            return [visit(item) for item in value]
        return value

    result = visit(data)
    result["nonfinite_values_replaced"] = replaced
    return result
