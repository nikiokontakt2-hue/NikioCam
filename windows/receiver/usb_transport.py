"""Explicit, bounded USB setup using the installed Android platform tools."""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

USB_URL = "rtsp://127.0.0.1:18554/"
LOCAL = "tcp:18554"
REMOTE = "tcp:8554"


def find_adb() -> str:
    found = shutil.which("adb")
    if found:
        return found
    for root in (os.environ.get("ANDROID_HOME"), os.environ.get("ANDROID_SDK_ROOT")):
        if root:
            p = Path(root) / "platform-tools" / "adb.exe"
            if p.is_file():
                return str(p)
    local = os.environ.get("LOCALAPPDATA")
    if local:
        p = Path(local) / "Android" / "Sdk" / "platform-tools" / "adb.exe"
        if p.is_file():
            return str(p)
    raise RuntimeError("Brak ADB. Zainstaluj Android SDK Platform-Tools.")


def _run(adb: str, *args: str) -> str:
    result = subprocess.run([adb, *args], capture_output=True, text=True,
                            encoding="utf-8", errors="replace", timeout=5,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if result.returncode:
        raise RuntimeError((result.stderr or result.stdout).strip() or "Błąd ADB")
    return result.stdout.strip()


def prepare_usb(run=None) -> str:
    if run is None:
        adb = find_adb()
        run = lambda *args: _run(adb, *args)
    serial = run("-d", "get-serialno").strip()
    if not serial or serial == "unknown":
        raise RuntimeError("Podłącz jeden telefon USB i zezwól na debugowanie.")
    rows = [line.split() for line in run("forward", "--list").splitlines()]
    for row in rows:
        if len(row) != 3 or row[1] != LOCAL:
            continue
        if row == [serial, LOCAL, REMOTE]:
            return serial
        raise RuntimeError("Port USB 18554 jest już używany przez inne przekierowanie.")
    run("-s", serial, "forward", "--no-rebind", LOCAL, REMOTE)
    return serial
