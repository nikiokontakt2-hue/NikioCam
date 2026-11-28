"""Protect the fixed OBS shared-memory name from a second new receiver."""
from __future__ import annotations
import sys


class InstanceGuard:
    def __init__(self):
        self.handle = None
        self.kernel = None

    def acquire(self) -> bool:
        if self.handle is not None:
            return True
        if sys.platform != "win32":
            return True
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
        kernel.CreateMutexW.restype = wintypes.HANDLE
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel.CloseHandle.restype = wintypes.BOOL
        ctypes.set_last_error(0)
        handle = kernel.CreateMutexW(None, False, r"Local\NikioCamReceiver-CamDroidVideoV1")
        error = ctypes.get_last_error()
        if not handle:
            raise OSError(error, "Nie mozna utworzyc blokady odbiornika")
        if error == 183:
            kernel.CloseHandle(handle)
            return False
        self.kernel, self.handle = kernel, handle
        return True

    def close(self) -> None:
        if self.handle is not None:
            self.kernel.CloseHandle(self.handle)
            self.handle = None
