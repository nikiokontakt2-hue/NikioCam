"""Cancel local waiting for a read-only ADB request; never cancel a write."""
import subprocess
import time


class PassiveCancelled(Exception):
    pass


def passive_read(args, cancel, timeout=5.0):
    if cancel.is_set():
        raise PassiveCancelled()
    with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          text=True, encoding="utf-8", errors="replace",
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) as proc:
        deadline = time.monotonic() + timeout
        try:
            while True:
                if cancel.is_set():
                    raise PassiveCancelled()
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise subprocess.TimeoutExpired(args, timeout)
                try:
                    stdout, stderr = proc.communicate(timeout=min(.1, remaining))
                    return subprocess.CompletedProcess(args, proc.returncode, stdout, stderr)
                except subprocess.TimeoutExpired:
                    continue
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.communicate()
