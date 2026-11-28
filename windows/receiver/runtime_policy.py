"""Small independently testable receiver policies."""
from __future__ import annotations
import json
import os
import tempfile
from pathlib import Path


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
