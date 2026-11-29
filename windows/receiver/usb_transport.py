"""Explicit, bounded USB setup using the installed Android platform tools."""
from __future__ import annotations

import os
import shutil
import subprocess
import re
from pathlib import Path
from messages_pl import usb_error


class UsbSetupError(RuntimeError):
    pass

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
    raise UsbSetupError("Brak ADB. Zainstaluj Android SDK Platform-Tools.")


def _run(adb: str, *args: str) -> str:
    try:
        result = subprocess.run([adb, *args], capture_output=True, text=True,
                                encoding="utf-8", errors="replace", timeout=5,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except subprocess.TimeoutExpired:
        raise UsbSetupError("ADB nie odpowiada. Podłącz telefon ponownie.") from None
    except OSError:
        raise UsbSetupError("Nie można uruchomić ADB.") from None
    if result.returncode:
        raise UsbSetupError(usb_error(result.stderr or result.stdout))
    return result.stdout.strip()


def prepare_usb(run=None, *, expected_serial=None) -> str:
    if run is None:
        adb = find_adb()
        run = lambda *args: _run(adb, *args)
    serial = run("-d", "get-serialno").strip()
    if not serial or serial == "unknown":
        raise UsbSetupError("Podłącz jeden telefon USB i zezwól na debugowanie.")
    if expected_serial is not None and serial != expected_serial:
        raise UsbSetupError("Podłącz poprzedni telefon lub rozłącz i rozpocznij nową sesję USB.")
    rows = [line.split() for line in run("forward", "--list").splitlines()]
    for row in rows:
        if len(row) != 3 or row[1] != LOCAL:
            continue
        if row == [serial, LOCAL, REMOTE]:
            return serial
        raise UsbSetupError("Port USB 18554 jest już używany przez inne przekierowanie.")
    run("-s", serial, "forward", "--no-rebind", LOCAL, REMOTE)
    return serial


PHONE_PACKAGE = "com.wificamobs.app"
PHONE_ACTIVITY = PHONE_PACKAGE + "/.MainActivity"
REMOTE_ACTIONS = {"start": PHONE_PACKAGE + ".USB_START", "stop": PHONE_PACKAGE + ".USB_STOP", "status": PHONE_PACKAGE + ".USB_STATUS"}
REMOTE_RESULTS = {
    10: "Telefon przyjął START. Oczekuj na obraz.",
    11: "Telefon przyjął STOP.",
    12: "Włącz sterowanie ADB w aplikacji telefonu.",
    13: "Odblokuj telefon i pozostaw NikioCam na ekranie.",
    14: "Aparat niegotowy lub zbyt gorący. Sprawdź telefon.",
    15: "Włącz powiadomienia NikioCam na telefonie.",
    16: "Telefon koduje obraz (świeży pomiar FPS).",
    17: "Telefon uruchamia kamerę lub brak aktualnego FPS.",
    18: "Kamera telefonu zatrzymana.",
}


def phone_command(command, run=None, *, expected_serial=None):
    if command not in ("open", "start", "stop", "status"):
        raise ValueError("Nieznane polecenie telefonu")
    if run is None:
        adb = find_adb()
        run = lambda *args: _run(adb, *args)
    target = ("-d",) if expected_serial is None else ("-s", expected_serial)
    if command == "open":
        result = run(*target, "shell", "am", "start", "-W", "-f", "0x20000000", "-n", PHONE_ACTIVITY)
        if "Error:" in result or "Exception" in result:
            return "Nie można otworzyć NikioCam na telefonie."
        return "Polecenie otwarcia wysłane. Telefon musi być odblokowany."
    result = run(*target, "shell", "am", "broadcast", "--receiver-foreground", "-a", REMOTE_ACTIONS[command], "-p", PHONE_PACKAGE)
    match = re.search(r"\bresult=(-?\d+)", result)
    return REMOTE_RESULTS.get(int(match.group(1)) if match else 0,
                              "Brak odpowiedzi NikioCam. Otwórz aplikację i sprawdź zgodę.")
