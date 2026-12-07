"""One Windows mutex shared by CLI and MCP controllers in the same session."""
from __future__ import annotations

from contextlib import contextmanager
import ctypes
from ctypes import wintypes
import math
import os

MUTEX_NAME = r"Local\ShimaKnitPaintMCP.GuiController.v1"


@contextmanager
def gui_lock(operation: str = "GUI operation", timeout_seconds: float = 2.0):
    """Acquire a process-independent GUI lock or report busy; do not wait indefinitely."""
    if os.name != "nt":
        raise RuntimeError("KnitPaint desktop control requires Windows")
    if not isinstance(timeout_seconds, (int, float)) or not math.isfinite(timeout_seconds) or not 0 <= timeout_seconds <= 60:
        raise ValueError("Mutex timeout must be a finite number between 0 and 60 seconds")
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    create = kernel.CreateMutexW
    create.argtypes, create.restype = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR], wintypes.HANDLE
    wait = kernel.WaitForSingleObject
    wait.argtypes, wait.restype = [wintypes.HANDLE, wintypes.DWORD], wintypes.DWORD
    release = kernel.ReleaseMutex
    release.argtypes, release.restype = [wintypes.HANDLE], wintypes.BOOL
    close = kernel.CloseHandle
    close.argtypes, close.restype = [wintypes.HANDLE], wintypes.BOOL
    handle = create(None, False, MUTEX_NAME)
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    owned = False
    try:
        outcome = wait(handle, int(timeout_seconds * 1000))
        if outcome == 0x102:
            raise RuntimeError(f"Another controller is operating KnitPaint; {operation!r} did not acquire the GUI mutex")
        if outcome == 0xFFFFFFFF:
            raise ctypes.WinError(ctypes.get_last_error())
        if outcome not in (0, 0x80):
            raise RuntimeError(f"Unexpected Windows mutex wait result: {outcome}")
        owned = True
        if outcome == 0x80:
            raise RuntimeError("The previous KnitPaint controller exited during an operation; inspect status and controls before retrying")
        yield
    finally:
        if owned:
            release(handle)
        close(handle)
