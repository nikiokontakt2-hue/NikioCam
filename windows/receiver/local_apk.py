"""Install only a matching local builder APK; never uninstall or auto-start."""
import hashlib
import json
import re
import subprocess
from pathlib import Path

from usb_transport import PHONE_PACKAGE, camera_request, UsbSetupError


def find_package(root, version):
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ValueError("Invalid version")
    release = Path(root) / "release"
    name = f"NikioCam-Android-v{version}-nikio-debug.apk"
    apk = release / name
    if not apk.is_file() or apk.is_symlink():
        raise ValueError("APK not found")
    digest = hashlib.sha256()
    with apk.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    actual = digest.hexdigest()
    for manifest in sorted(release.glob("build-*.json"), reverse=True)[:50]:
        try:
            if manifest.is_symlink() or manifest.stat().st_size > 65536:
                continue
            data = json.loads(manifest.read_text(encoding="utf-8-sig"))
            entry = data.get("apk", {})
            if (data.get("version") == version + "-nikio" and entry.get("file") == name
                    and str(entry.get("sha256", "")).lower() == actual):
                return apk, actual
        except (OSError, ValueError, AttributeError, TypeError):
            continue
    raise ValueError("Matching build manifest not found")


def package_root(start):
    for parent in (Path(start), *Path(start).parents):
        if (parent / "release").is_dir() and (parent / "app" / "build.gradle").is_file():
            return parent
    raise ValueError("Local build directory not found")


def install_update(adb, run, apk, serial, *, execute=subprocess.run):
    if not serial or serial == "unknown":
        raise UsbSetupError("USB device unavailable")
    if run("-d", "get-serialno").strip() != serial:
        raise UsbSetupError("USB device changed")
    paths = run("-s", serial, "shell", "pm", "path", PHONE_PACKAGE)
    if not any(line.startswith("package:") for line in paths.splitlines()):
        raise UsbSetupError("NikioCam is not installed")
    code, _, snapshot = camera_request("read", run, expected_serial=serial)
    d = snapshot.get("diagnostics", {}) if isinstance(snapshot, dict) else {}
    if code != 19 or not isinstance(d, dict) or d.get("streaming") is not False:
        raise UsbSetupError("Stop camera and allow ADB control first")
    result = execute([adb, "-s", serial, "install", "-r", str(apk)],
                     capture_output=True, text=True, encoding="utf-8", errors="replace",
                     timeout=120, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if result.returncode != 0 or not any(line.strip() == "Success" for line in result.stdout.splitlines()):
        raise UsbSetupError("APK update failed (signature, version or device)")
    return True
