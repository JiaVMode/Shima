"""Small, local Windows bridge for the installed KnitPaint application."""
from __future__ import annotations

import ctypes as C
from ctypes import wintypes as W
import os
import hashlib
from functools import lru_cache
from pathlib import Path
import time

if os.name != "nt":
    raise RuntimeError("KnitPaint bridge requires Windows")

U = C.WinDLL("user32", use_last_error=True)
K = C.WinDLL("kernel32", use_last_error=True)
try:
    U.SetProcessDpiAwarenessContext(C.c_void_p(-4))
except AttributeError:
    U.SetProcessDPIAware()
HANDLE = W.HANDLE
CALLBACK = C.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)


def bind(dll, name, args, result):
    fn = getattr(dll, name)
    fn.argtypes, fn.restype = args, result
    return fn


enum_windows = bind(U, "EnumWindows", [CALLBACK, W.LPARAM], W.BOOL)
enum_children = bind(U, "EnumChildWindows", [W.HWND, CALLBACK, W.LPARAM], W.BOOL)
get_text = bind(U, "GetWindowTextW", [W.HWND, W.LPWSTR, C.c_int], C.c_int)
get_class = bind(U, "GetClassNameW", [W.HWND, W.LPWSTR, C.c_int], C.c_int)
get_pid = bind(U, "GetWindowThreadProcessId", [W.HWND, C.POINTER(W.DWORD)], W.DWORD)
is_visible = bind(U, "IsWindowVisible", [W.HWND], W.BOOL)
is_enabled = bind(U, "IsWindowEnabled", [W.HWND], W.BOOL)
is_window = bind(U, "IsWindow", [W.HWND], W.BOOL)
get_rect = bind(U, "GetWindowRect", [W.HWND, C.POINTER(W.RECT)], W.BOOL)
get_id = bind(U, "GetDlgCtrlID", [W.HWND], C.c_int)
get_parent = bind(U, "GetParent", [W.HWND], W.HWND)
get_menu = bind(U, "GetMenu", [W.HWND], HANDLE)
menu_count = bind(U, "GetMenuItemCount", [HANDLE], C.c_int)
menu_sub = bind(U, "GetSubMenu", [HANDLE, C.c_int], HANDLE)
menu_id = bind(U, "GetMenuItemID", [HANDLE, C.c_int], W.UINT)
menu_text = bind(U, "GetMenuStringW", [HANDLE, W.UINT, W.LPWSTR, C.c_int, W.UINT], C.c_int)
menu_state = bind(U, "GetMenuState", [HANDLE, W.UINT, W.UINT], W.UINT)
post_message = bind(U, "PostMessageW", [W.HWND, W.UINT, W.WPARAM, W.LPARAM], W.BOOL)
send_timeout = bind(U, "SendMessageTimeoutW", [W.HWND, W.UINT, W.WPARAM, W.LPARAM, W.UINT, W.UINT, C.POINTER(C.c_size_t)], W.LPARAM)
foreground = bind(U, "GetForegroundWindow", [], W.HWND)
show_window = bind(U, "ShowWindow", [W.HWND, C.c_int], W.BOOL)
set_foreground = bind(U, "SetForegroundWindow", [W.HWND], W.BOOL)
is_iconic = bind(U, "IsIconic", [W.HWND], W.BOOL)
close_handle = bind(K, "CloseHandle", [HANDLE], W.BOOL)
get_client_rect = bind(U, "GetClientRect", [W.HWND, C.POINTER(W.RECT)], W.BOOL)
get_dpi = bind(U, "GetDpiForWindow", [W.HWND], W.UINT)


def ui_dpi(hwnd):
    """Effective screen scaling, including Windows scaling of DPI-unaware VCL windows."""
    monitor_from_window = bind(U, "MonitorFromWindow", [W.HWND, W.DWORD], HANDLE)
    shcore = C.WinDLL("shcore", use_last_error=True)
    monitor_dpi = bind(shcore, "GetDpiForMonitor", [HANDLE, C.c_int, C.POINTER(W.UINT), C.POINTER(W.UINT)], C.c_long)
    dx, dy = W.UINT(), W.UINT()
    if get_dpi(hwnd) <= 96 and monitor_dpi(monitor_from_window(hwnd, 2), 0, C.byref(dx), C.byref(dy)) == 0:
        return dx.value
    return get_dpi(hwnd)


def send(hwnd, message, wparam=0, lparam=0, timeout_ms=2000):
    result = C.c_size_t()
    C.set_last_error(0)
    if not send_timeout(hwnd, message, wparam, lparam, 2, timeout_ms, C.byref(result)):
        error = C.get_last_error()
        if error:
            raise C.WinError(error)
        raise RuntimeError(f"Window {hwnd} did not answer message {message:#x}")
    return result.value


def read_control_text(hwnd, max_chars=262144):
    """Read the live control value, rather than another process's cached caption."""
    length = send(hwnd, 0xE)
    if length > max_chars:
        raise RuntimeError(f"Control text exceeds {max_chars} characters")
    buffer = C.create_unicode_buffer(length + 1)
    send(hwnd, 0xD, len(buffer), C.cast(buffer, C.c_void_p).value)
    return buffer.value


class PROCESSENTRY32W(C.Structure):
    _fields_ = [("dwSize", W.DWORD), ("cntUsage", W.DWORD), ("th32ProcessID", W.DWORD),
                ("th32DefaultHeapID", C.c_size_t), ("th32ModuleID", W.DWORD),
                ("cntThreads", W.DWORD), ("th32ParentProcessID", W.DWORD),
                ("pcPriClassBase", W.LONG), ("dwFlags", W.DWORD), ("szExeFile", W.WCHAR * 260)]


snapshot = bind(K, "CreateToolhelp32Snapshot", [W.DWORD, W.DWORD], HANDLE)
process_first = bind(K, "Process32FirstW", [HANDLE, C.POINTER(PROCESSENTRY32W)], W.BOOL)
process_next = bind(K, "Process32NextW", [HANDLE, C.POINTER(PROCESSENTRY32W)], W.BOOL)


def processes():
    handle = snapshot(2, 0)
    if handle == C.c_void_p(-1).value:
        raise C.WinError(C.get_last_error())
    entries = {}
    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = C.sizeof(entry)
        valid = process_first(handle, C.byref(entry))
        while valid:
            entries[entry.th32ProcessID] = entry.szExeFile
            valid = process_next(handle, C.byref(entry))
    finally:
        close_handle(handle)
    return entries


def string(fn, hwnd):
    buf = C.create_unicode_buffer(4096)
    fn(hwnd, buf, len(buf))
    return buf.value


def window(hwnd):
    pid = W.DWORD()
    get_pid(hwnd, C.byref(pid))
    rect = W.RECT()
    get_rect(hwnd, C.byref(rect))
    return {"hwnd": int(hwnd), "pid": pid.value, "class": string(get_class, hwnd),
            "text": string(get_text, hwnd), "visible": bool(is_visible(hwnd)),
            "enabled": bool(is_enabled(hwnd)), "control_id": get_id(hwnd),
            "parent": int(get_parent(hwnd) or 0),
            "rect": [rect.left, rect.top, rect.right, rect.bottom]}


def collect(parent=None):
    result = []
    @CALLBACK
    def visit(hwnd, _):
        result.append(window(hwnd))
        return True
    if parent is None:
        enum_windows(visit, 0)
    else:
        enum_children(parent, visit, 0)
    return result


def app_windows():
    pids = processes()
    return [dict(w, process=pids[w["pid"]]) for w in collect()
            if pids.get(w["pid"], "").lower() == "knitpaint.exe"]


def status():
    pids = processes()
    windows = app_windows()
    return {"running": any(n.lower() == "knitpaint.exe" for n in pids.values()),
            "desktop_accessible": bool(foreground() or collect()),
            "pids": [p for p, n in pids.items() if n.lower() == "knitpaint.exe"],
            "foreground_hwnd": int(foreground() or 0), "windows": [w for w in windows if w["visible"]]}


def main_window():
    candidates = [w for w in app_windows() if w["visible"] and w["class"] == "TShimaMainForm"]
    if len(candidates) != 1:
        raise RuntimeError(f"Expected one KnitPaint main window, found {len(candidates)}; inspect status first")
    return candidates[0]


@lru_cache(maxsize=1)
def verify_version():
    executable = Path(r"C:\Program Files (x86)\SHIMA SEIKI\KnitPaint\KnitPaint.exe")
    with executable.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    expected = "94b263bd0edd002da5cc40aa167044144d73e600e8ddbec7a8919ddd5adb4013"
    if digest != expected:
        raise RuntimeError("KnitPaint executable differs from the verified R-18.A build; menu commands need revalidation")
    return {"executable": str(executable), "sha256": digest, "version": "R-18.A"}


def controls():
    return {"windows": [{**w, "children": collect(w["hwnd"])} for w in app_windows() if w["visible"]]}


def read_menu(handle, path=(), depth=0, positions=()):
    if depth > 12:
        raise RuntimeError("Menu depth exceeds limit")
    rows = []
    for index in range(menu_count(handle)):
        buf = C.create_unicode_buffer(2048)
        menu_text(handle, index, buf, len(buf), 0x400)
        sub = menu_sub(handle, index)
        state = menu_state(handle, index, 0x400)
        route = (*path, buf.value)
        item = {"path": list(route), "positions": [*positions, index], "text": buf.value, "id": menu_id(handle, index),
                "enabled": not bool(state & 3), "checked": bool(state & 8), "submenu": bool(sub)}
        rows.append(item)
        if sub:
            rows.extend(read_menu(sub, route, depth + 1, (*positions, index)))
    return rows


def menus():
    w = main_window()
    handle = get_menu(w["hwnd"])
    return {"window": w, "items": read_menu(handle) if handle else []}


def open_dialog(legacy=False):
    """Open the native project browser; does not select or save a project."""
    verify_version()
    w = main_window()
    blockers = [x for x in app_windows() if x["visible"] and x["class"] not in ("TShimaMainForm", "TApplication", "TToolbar97", "TFloatingWindowParent", "TStructureLayerForm")]
    if blockers:
        raise RuntimeError(f"Another KnitPaint window is open: {[x['class'] for x in blockers]}; inspect controls first")
    if not w["enabled"]:
        raise RuntimeError("KnitPaint is blocked by a dialog; inspect controls first")
    items = menus()["items"]
    command_id = 6 if legacy else 5
    positions = [1, 3] if legacy else [1, 2]
    matches = [x for x in items if x["positions"] == positions and x["id"] == command_id and x["enabled"]]
    if len(matches) != 1 or "R-18.A" not in w["text"]:
        raise RuntimeError("Installed menu does not match the observed R-18.A open command")
    post_message(w["hwnd"], 0x1F, 0, 0)  # WM_CANCELMODE
    if not post_message(w["hwnd"], 0x111, command_id, 0):
        raise C.WinError(C.get_last_error())
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        dialogs = [x for x in app_windows() if x["visible"] and x["class"] in ("TPidMain", "#32770")]
        if dialogs:
            return {"command_id": command_id, "dialogs": [{**d, "children": collect(d["hwnd"])} for d in dialogs]}
        time.sleep(0.15)
    raise RuntimeError("Open command was sent but no dialog appeared within 8 seconds")


def close_browser():
    browsers = [w for w in app_windows() if w["visible"] and w["class"] == "TPidMain"]
    if len(browsers) != 1:
        raise RuntimeError("Expected one native project browser")
    hwnd = browsers[0]["hwnd"]
    if not post_message(hwnd, 0x10, 0, 0):
        raise C.WinError(C.get_last_error())
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        if not is_window(hwnd) or not is_visible(hwnd):
            return {"closed": True}
        time.sleep(0.1)
    raise RuntimeError("Browser did not close")


def set_text(hwnd, value):
    buf = C.create_unicode_buffer(value)
    response = C.c_size_t()
    if not send_timeout(hwnd, 0xC, 0, C.cast(buf, C.c_void_p).value, 2, 2000, C.byref(response)):
        raise C.WinError(C.get_last_error())
    if not response.value:
        raise RuntimeError("Control rejected text")


def confirm_import():
    dialogs = [w for w in app_windows() if w["visible"] and w["class"] == "TPointLoadForm"]
    if len(dialogs) != 1:
        raise RuntimeError("Expected the pattern insertion-options dialog")
    children = collect(dialogs[0]["hwnd"])
    new_choices = [c for c in children if c["visible"] and c["class"] == "TGroupButton" and c["text"] == "新建"]
    if len(new_choices) != 1:
        raise RuntimeError("Expected one New page option")
    if not post_message(new_choices[0]["hwnd"], 0xF5, 0, 0):
        raise C.WinError(C.get_last_error())
    buttons = [c for c in children if c["visible"] and c["enabled"] and c["class"] == "TButton" and c["text"] == "执行"]
    if len(buttons) != 1:
        raise RuntimeError("Expected one Execute button in the insertion-options dialog")
    if not post_message(buttons[0]["hwnd"], 0xF5, 0, 0):
        raise C.WinError(C.get_last_error())
    return {"submitted": True}


def open_pattern(path):
    """Load a standalone .DAT pattern via the observed legacy-file menu."""
    verify_version()
    path = Path(path).resolve(strict=True)
    if not path.is_file() or path.suffix.lower() != ".dat":
        raise ValueError("open-pattern currently supports existing .DAT pattern files only")
    matches = [w for w in app_windows() if w["visible"] and w["class"] == "#32770" and w["text"] == "打开"]
    if not matches:
        open_dialog(legacy=True)
        matches = [w for w in app_windows() if w["visible"] and w["class"] == "#32770" and w["text"] == "打开"]
    if len(matches) != 1:
        raise RuntimeError("Expected one native Open file dialog")
    dialog = matches[0]
    children = collect(dialog["hwnd"])
    edits = [w for w in children if w["visible"] and w["class"] == "Edit"]
    buttons = [w for w in children if w["class"] == "Button" and w["control_id"] == 1]
    if len(edits) != 1 or len(buttons) != 1:
        raise RuntimeError("Native Open file dialog layout differs from the observed layout")
    initial_documents = {c["hwnd"] for c in collect(main_window()["hwnd"]) if c["class"] == "TViewForm"}
    set_text(edits[0]["hwnd"], str(path))
    if not post_message(dialog["hwnd"], 0x111, 1, buttons[0]["hwnd"]):
        raise C.WinError(C.get_last_error())
    deadline = time.monotonic() + 25
    import_confirmed = False
    while time.monotonic() < deadline:
        warnings = [x for x in app_windows() if x["visible"] and x["class"] == "TMessageForm"]
        if warnings:
            raise RuntimeError(f"Native import returned a dialog: {warnings[0]['text']}; inspect/capture it before responding")
        if not import_confirmed and any(x["visible"] and x["class"] == "TPointLoadForm" for x in app_windows()):
            confirm_import()
            import_confirmed = True
            time.sleep(0.2)
        w = main_window()
        documents = [c for c in collect(w["hwnd"]) if c["class"] == "TViewForm"]
        expected = str(path).casefold()
        if any(expected in d["text"].casefold() and d["hwnd"] not in initial_documents for d in documents):
            return {"loaded": True, "path": str(path), "source_sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "documents": documents, "window": w}
        time.sleep(0.2)
    raise RuntimeError("Open was submitted, but the expected pattern title was not observed; inspect controls")


def focus():
    w = main_window()
    if is_iconic(w["hwnd"]):
        show_window(w["hwnd"], 9)
    set_foreground(w["hwnd"])
    return {"focused": foreground() == w["hwnd"], "window": w}


def capture_preview(output):
    """Capture the visible KnitPaint windows, including dialogs, to a new PNG."""
    from PIL import ImageGrab
    path = Path(output).resolve()
    if path.suffix.lower() != ".png":
        raise ValueError("Screenshot output must end in .png")
    if path.exists():
        raise FileExistsError(f"Refusing to overwrite screenshot: {path}")
    candidates = [w for w in app_windows() if w["visible"] and w["class"] != "TApplication"
                  and w["rect"][2] > w["rect"][0] and w["rect"][3] > w["rect"][1]]
    if not candidates:
        raise RuntimeError("No visible KnitPaint window is accessible")
    target = candidates[0]
    set_foreground(target["hwnd"])
    time.sleep(0.1)
    current_pid = W.DWORD()
    get_pid(foreground(), C.byref(current_pid))
    if current_pid.value not in {w["pid"] for w in candidates}:
        raise RuntimeError("Cannot focus KnitPaint; screenshot would be unreliable")
    time.sleep(0.2)
    w = main_window()
    screen_left, screen_top = U.GetSystemMetrics(76), U.GetSystemMetrics(77)
    screen_right = screen_left + U.GetSystemMetrics(78)
    screen_bottom = screen_top + U.GetSystemMetrics(79)
    candidates = [c for c in candidates if c["rect"][0] < screen_right and c["rect"][2] > screen_left
                  and c["rect"][1] < screen_bottom and c["rect"][3] > screen_top]
    left = min(c["rect"][0] for c in candidates)
    top = min(c["rect"][1] for c in candidates)
    right = max(c["rect"][2] for c in candidates)
    bottom = max(c["rect"][3] for c in candidates)
    bounds = (max(left, screen_left), max(top, screen_top), min(right, screen_right), min(bottom, screen_bottom))
    if bounds[0] >= bounds[2] or bounds[1] >= bounds[3]:
        raise RuntimeError("KnitPaint window is outside the visible desktop")
    pic = ImageGrab.grab(bbox=bounds, all_screens=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        pic.save(stream, format="PNG")
    return {"path": str(path), "width": pic.width, "height": pic.height, "window": w, "captured_windows": candidates,
            "note": "Visible desktop capture; overlapping windows can appear in the image"}


if __name__ == "__main__":
    from shima_cli import main
    main()
