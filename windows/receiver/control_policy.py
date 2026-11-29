"""Session-bound rollback for confirmed AUTO changes and bounded screen commands."""
from camera_controls import FIELDS

PASSIVE = frozenset(("monitor", "report", "combined", "read"))
SCREEN = frozenset(("black_on", "black_off"))


class AutoRollback:
    def __init__(self):
        self.clear()

    def clear(self):
        self.serial = None
        self.entries = {}

    def record(self, serial, before, actual, applied):
        if not serial:
            return
        if self.serial != serial:
            self.clear()
            self.serial = serial
        for key, wanted in applied.items():
            if key not in FIELDS or key not in before or actual.get(key) != wanted or before[key] == wanted:
                continue
            previous = self.entries.get(key)
            baseline = previous[0] if previous and previous[1] == before[key] else before[key]
            if baseline == wanted:
                self.entries.pop(key, None)
            else:
                self.entries[key] = (baseline, wanted)

    def observe(self, serial, actual):
        if serial != self.serial:
            self.clear()
            return
        for key, (_, expected) in list(self.entries.items()):
            if key in actual and actual[key] != expected:
                self.entries.pop(key)

    def patch(self, serial, actual):
        if not serial or serial != self.serial:
            return {}
        return {key: old for key, (old, expected) in self.entries.items()
                if key in actual and actual[key] == expected}


def queue_screen(command, inflight, serial):
    if command in SCREEN and inflight in PASSIVE and serial:
        return command, serial
    return None
