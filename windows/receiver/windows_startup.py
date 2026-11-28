"""Opt-in Windows per-user startup; never register a service or hide the window."""
import subprocess
import sys

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE = "NikioCam"


def command_line(exe):
    return subprocess.list2cmdline([str(exe)])


def supported():
    return sys.platform == "win32" and bool(getattr(sys, "frozen", False))


def enabled(exe, registry=None):
    if registry is None:
        import winreg as registry
    try:
        with registry.OpenKey(registry.HKEY_CURRENT_USER, RUN_KEY) as key:
            value, kind = registry.QueryValueEx(key, VALUE)
        return kind == registry.REG_SZ and value == command_line(exe)
    except FileNotFoundError:
        return False


def set_enabled(exe, state, registry=None):
    if registry is None:
        import winreg as registry
    if state:
        with registry.CreateKeyEx(registry.HKEY_CURRENT_USER, RUN_KEY, 0, registry.KEY_SET_VALUE) as key:
            registry.SetValueEx(key, VALUE, 0, registry.REG_SZ, command_line(exe))
    else:
        try:
            with registry.OpenKey(registry.HKEY_CURRENT_USER, RUN_KEY, 0, registry.KEY_SET_VALUE) as key:
                registry.DeleteValue(key, VALUE)
        except FileNotFoundError:
            pass
