"""Fail-closed parsing of Windows tasklist CSV before plugin deployment."""
import csv
import io
import re

RECEIVER_BUSY = frozenset(('nikiocam.exe', 'camdroid.exe'))
BUSY = RECEIVER_BUSY | frozenset(('obs64.exe', 'obs32.exe', 'obs.exe'))


def tasklist_status(output, blockers=BUSY):
    """Distinguish a real busy process from an unavailable/malformed inventory."""
    if not isinstance(output, str) or not output.strip():
        return 'unknown'
    try:
        rows = csv.reader(io.StringIO(output), strict=True)
        seen = set()
        busy = False
        for row in rows:
            if (len(row) != 5 or not row[0].strip()
                    or not re.fullmatch(r'[0-9]{1,10}', row[1].strip())
                    or not all(field.strip() for field in row[2:])):
                return 'unknown'
            pid = int(row[1])
            if pid in seen:
                return 'unknown'
            seen.add(pid)
            busy |= row[0].strip().casefold() in blockers
        return ('busy' if busy else 'idle') if seen else 'unknown'
    except (csv.Error, ValueError):
        return 'unknown'


def tasklist_idle(output):
    return tasklist_status(output) == 'idle'
