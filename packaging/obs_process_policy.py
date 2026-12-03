"""Fail-closed parsing of Windows tasklist CSV before plugin deployment."""
import csv
import io
import re

BUSY = frozenset(('obs64.exe', 'obs32.exe', 'obs.exe', 'nikiocam.exe', 'camdroid.exe'))


def tasklist_idle(output):
    if not isinstance(output, str) or not output.strip():
        return False
    try:
        rows = csv.reader(io.StringIO(output), strict=True)
        seen = set()
        for row in rows:
            if (len(row) != 5 or not row[0].strip()
                    or not re.fullmatch(r'[0-9]{1,10}', row[1].strip())
                    or not all(field.strip() for field in row[2:])):
                return False
            pid = int(row[1])
            if pid in seen or row[0].strip().casefold() in BUSY:
                return False
            seen.add(pid)
        return bool(seen)
    except (csv.Error, ValueError):
        return False
