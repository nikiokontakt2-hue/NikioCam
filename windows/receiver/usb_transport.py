"""Explicit, bounded USB setup using the installed Android platform tools."""
from __future__ import annotations

import os
import shutil
import subprocess
import re
import base64
import json
from pathlib import Path
from messages_pl import usb_error
from usb_priority import passive_read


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


def _run(adb: str, *args: str, cancel=None) -> str:
    try:
        # Only USB_READ can be interrupted. Other ADB operations stay serialized.
        if cancel is not None and PHONE_PACKAGE + ".USB_READ" in args:
            result = passive_read([adb, *args], cancel)
        else:
            result = subprocess.run([adb, *args], capture_output=True, text=True,
                                encoding="utf-8", errors="replace", timeout=15 if any(a.endswith(".USB_CONFIG") for a in args) else 5,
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
REMOTE_ACTIONS = {"start": PHONE_PACKAGE + ".USB_START", "stop": PHONE_PACKAGE + ".USB_STOP", "status": PHONE_PACKAGE + ".USB_STATUS", "black_on": PHONE_PACKAGE + ".USB_BLACK_ON", "black_off": PHONE_PACKAGE + ".USB_BLACK_OFF", "black_auto": PHONE_PACKAGE + ".USB_BLACK_AUTO"}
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
    27: "Czarny ekran AMOLED włączony.",
    28: "Ekran telefonu przywrócony.",
    29: "Brak zgody mikrofonu lub wybrane wejście niedostępne.",
}


def phone_command(command, run=None, *, expected_serial=None):
    if command != "open" and command not in REMOTE_ACTIONS:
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

CONFIG_RESULTS = {
    20: "Zapisano ustawienia telefonu.",
    21: "Zapisano ustawienia; kamera uruchamia się ponownie.",
    22: "Kamera pracuje. Wybierz Zapisz + restart.",
    23: "Nieprawidłowe ustawienia lub błąd telefonu.",
    24: "Ustawienia zmieniły się na telefonie. Odczytaj ponownie.",
    25: "Aparat nie obsługuje wybranej rozdzielczości lub FPS.",
    26: "Zapisano ustawienia, ale kamera nie wystartowała.",
    30: "Bitrate zapisany; enkoder odrzucił zmianę na żywo.",
    31: "Bitrate zapisany bez restartu; obowiązują limity ochronne.",
}


def camera_request(command, run=None, *, expected_serial=None, patch=None, expected=None, restart=False, automatic=False):
    if command not in ("read", "apply"):
        raise ValueError("Nieznane polecenie konfiguracji")
    if run is None:
        adb = find_adb()
        run = lambda *args: _run(adb, *args)
    target = ("-d",) if expected_serial is None else ("-s", expected_serial)
    action = PHONE_PACKAGE + (".USB_READ" if command == "read" else ".USB_CONFIG")
    args = [*target, "shell", "am", "broadcast", "--receiver-foreground", "-a", action, "-p", PHONE_PACKAGE]
    if command == "apply":
        payload = {"patch": patch, "expected": expected, "restart": bool(restart)}
        if automatic:
            payload["automatic"] = True
        data = json.dumps(payload, ensure_ascii=True, separators=(",", ":")).encode()
        if len(data) > 4096:
            raise ValueError("Za duża konfiguracja")
        args += ["--es", "config", base64.urlsafe_b64encode(data).decode().rstrip("=")]
    result = run(*args)
    match = re.search(r"\bresult=(-?\d+)", result)
    code = int(match.group(1)) if match else 0
    if command == "read" and code == 19:
        data = re.search(r"NIKIO:([A-Za-z0-9_-]+)", result)
        if not data or len(data.group(1)) > 65536:
            raise ValueError("Nieprawidłowa odpowiedź telefonu")
        encoded = data.group(1)
        decoded = json.loads(base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4)))
        if not isinstance(decoded, dict) or not isinstance(decoded.get("config"), dict):
            raise ValueError("Nieprawidłowy raport telefonu")
        return code, "Odczytano ustawienia i diagnostykę.", decoded
    return code, CONFIG_RESULTS.get(code, REMOTE_RESULTS.get(code, "Brak odpowiedzi. Zaktualizuj APK i sprawdź zgodę ADB.")), None
