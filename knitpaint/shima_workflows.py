"""Observed KnitPaint R-18.A workflows built on native, freshly discovered controls.

These functions never acknowledge an unknown warning automatically. A caller can
inspect a returned needs_input state and use respond_dialog after reviewing it.
"""
from __future__ import annotations

import ctypes as C
import hashlib
import json
import math
from pathlib import Path
import re
import subprocess
import time

import shima_bridge as b
from shima_api import VERSION

PALETTES = {"TApplication", "TShimaMainForm", "TStructureLayerForm", "TToolbar97", "TFloatingWindowParent"}
PROGRESS_WINDOWS = {"TDevLoadForm", "TReadDataForm", "TPercentMenuForm"}
CLOSABLE = {"TPidMain", "TfKnitInput", "TfKnitSim", "TAreaKnitForm", "TAutoProcMenuForm", "TAutoSetSwgXForm", "TSaveAsForm", "TMachineSim", "TKnitControlSwgXForm"}


def _one(items, description="control"):
    if len(items) != 1:
        raise RuntimeError(f"Expected one {description}, found {len(items)}; inspect get_controls")
    return items[0]


def _windows(cls=None):
    return [w for w in b.app_windows() if w["visible"] and (cls is None or w["class"] == cls)]


def _window(cls):
    return _one(_windows(cls), cls)


def _restore(w):
    if not b.window(w["hwnd"])["enabled"]:
        raise RuntimeError("Target window is disabled by another dialog or a running native operation; inspect get_status before retrying")
    if b.is_iconic(w["hwnd"]):
        b.show_window(w["hwnd"], 9)
    b.set_foreground(w["hwnd"])
    time.sleep(0.2)
    return b.window(w["hwnd"])


def _children(window, cls=None, text=None):
    return [c for c in b.collect(window["hwnd"]) if c["visible"]
            and (cls is None or c["class"] == cls) and (text is None or c["text"].replace("&", "") == text.replace("&", ""))]


def _wait(predicate, timeout=10, description="expected UI state"):
    if not isinstance(timeout, (int, float)) or not math.isfinite(timeout) or not 0 < timeout <= 60:
        raise ValueError("UI wait timeout must be finite, greater than zero and at most 60 seconds")
    deadline = time.monotonic() + timeout
    while True:
        value = predicate()
        if value:
            return value
        if time.monotonic() >= deadline:
            raise RuntimeError(f"Timed out waiting for {description}")
        time.sleep(0.15)


def _post(hwnd, message, wp=0, lp=0):
    if not b.post_message(hwnd, message, wp, lp):
        raise C.WinError(C.get_last_error())


def _click(c):
    if not c["enabled"]:
        raise RuntimeError(f"Control is disabled: {c['text']!r}")
    if c["class"] in {"TButton", "Button", "TCheckBox", "TRadioButton", "TGroupButton"}:
        _post(c["hwnd"], 0xF5)
    else:
        rect = b.W.RECT()
        if not b.get_client_rect(c["hwnd"], C.byref(rect)):
            raise C.WinError(C.get_last_error())
        _click_at(c["hwnd"], rect.right // 2, rect.bottom // 2)


def _click_at(hwnd, x, y, double=False):
    rect = b.W.RECT()
    b.get_client_rect(hwnd, C.byref(rect))
    if not (0 <= x < rect.right and 0 <= y < rect.bottom):
        raise ValueError("Point lies outside the target client area")
    point = int(x) | (int(y) << 16)
    sequence = [(0x201, 1), (0x202, 0)]
    if double:
        sequence += [(0x203, 1), (0x202, 0)]
    for message, wp in sequence:
        _post(hwnd, message, wp, point)


def _click_client_point(w, x, y):
    """Route a profiled graphical-button point to its containing native child."""
    to_screen = b.bind(b.U, "ClientToScreen", [b.W.HWND, C.POINTER(b.W.POINT)], b.W.BOOL)
    to_client = b.bind(b.U, "ScreenToClient", [b.W.HWND, C.POINTER(b.W.POINT)], b.W.BOOL)
    point = b.W.POINT(int(x), int(y))
    to_screen(w["hwnd"], C.byref(point))
    children = [c for c in _children(w) if c["enabled"] and c["rect"][0] <= point.x < c["rect"][2]
                and c["rect"][1] <= point.y < c["rect"][3]]
    def depth(c):
        hwnd, result = c["hwnd"], 0
        while hwnd and hwnd != w["hwnd"] and result < 30:
            hwnd, result = b.get_parent(hwnd), result + 1
        return result
    target = max(children, key=depth) if children else w
    to_client(target["hwnd"], C.byref(point))
    _click_at(target["hwnd"], point.x, point.y)


def _button(window, text):
    c = _one(_children(window, text=text), text)
    _click(c)
    return c


def _checked(c, enabled):
    current = b.send(c["hwnd"], 0xF0)
    if current not in (0, 1):
        raise RuntimeError("Checkbox has an indeterminate state")
    if bool(current) != bool(enabled):
        _click(c)
        _wait(lambda: b.send(c["hwnd"], 0xF0) == int(bool(enabled)), description=f"checkbox {c['text']}")


def _menu(positions, expected_id):
    b.verify_version()
    w = b.main_window()
    _one([x for x in b.menus()["items"] if x["positions"] == positions and x["id"] == expected_id
          and x["enabled"] and not x["submenu"]], "enabled profiled menu item")
    _post(w["hwnd"], 0x1F)
    _post(w["hwnd"], 0x111, expected_id)


def _ready():
    blockers = [w for w in _windows() if w["class"] not in PALETTES]
    if blockers:
        raise RuntimeError(f"Another KnitPaint dialog is open: {[(w['class'], w['text']) for w in blockers]}")


def _dialog_state():
    dialogs = [w for w in _windows() if w["class"] not in PALETTES]
    result = []
    for w in dialogs:
        row = dict(w)
        row["buttons"] = [{"hwnd": c["hwnd"], "text": c["text"], "enabled": c["enabled"]}
                          for c in _children(w) if c["class"] in {"TButton", "Button", "TColorBtn"}]
        row["text_controls"] = []
        for c in _children(w):
            if c["class"] in {"TMemo", "TEdit", "Edit", "Static", "TStaticText"}:
                try:
                    row["text_controls"].append({"hwnd": c["hwnd"], "class": c["class"], "text": b.read_control_text(c["hwnd"])})
                except (OSError, RuntimeError):
                    pass
        result.append(row)
    state = "idle" if not result else "running" if all(w["class"] in PROGRESS_WINDOWS for w in result) else "needs_input"
    return {"state": state, "dialogs": result,
            "note": "Non-windowed labels may require a screenshot; no warning has been accepted automatically"}


def capabilities():
    return {"version": VERSION, "profile": b.verify_version(), "desktop_required": True,
            "features": {"pattern_import": "verified", "project_open": "native_MCP_verified", "project_save_as": "native_MCP_verified",
                         "offline_pattern_edit": "native_import_and_roundtrip_verified", "knit_check": "native_verified", "compile": "native_output_verified",
                         "simulation": "conditional_existing_viewer_steps_verified_fresh_start_unreliable", "arbitrary_drawing_tools": "not_implemented"},
            "file_editing": {"operations": ["get_pattern_code", "render_pattern_preview", "draw_pattern_line", "mirror_pattern", "copy_pattern_region", "compare_patterns"],
                             "desktop_required": False, "writes_new_files_only": True,
                             "preview_palette": "Diagnostic code colors, not the native KnitPaint palette or yarn colors",
                             "scope": "Standalone DAT file edits; no automatic replacement of group layers or on-screen pen automation"},
            "viewer_actions": ["return_to_beginning", "previous_course", "previous_frame", "toggle_play", "next_frame", "next_course"],
            "scope": "One local R-18.A installation; unknown dialogs are returned for inspection"}


def launch():
    if b.status()["running"]:
        return b.status()
    launcher = Path(r"C:\Program Files (x86)\SHIMA SEIKI\MainTitle\fscommand\CallKnitPaint.exe")
    subprocess.Popen([str(launcher)], cwd=str(launcher.parent), creationflags=subprocess.CREATE_NO_WINDOW)
    _wait(lambda: _windows("TShimaMainForm"), timeout=45, description="KnitPaint startup")
    return b.status()


def list_documents():
    w = b.main_window()
    return {"active_title": w["text"], "documents": _children(w, "TViewForm")}


def activate_document(query):
    w = b.main_window()
    docs = _children(w, "TViewForm")
    exact = [c for c in docs if c["text"] == query]
    doc = _one(exact or [c for c in docs if query.casefold() in c["text"].casefold()], "matching document")
    mdi = _one(_children(w, "MDIClient"), "MDI client")
    _post(mdi["hwnd"], 0x222, doc["hwnd"], 0)
    _wait(lambda: doc["text"] in b.main_window()["text"], description="active document")
    return {"active": True, "document": doc}


def open_project(path, all_pages=True):
    path = Path(path).resolve(strict=True)
    if not path.is_dir() or not (path / "folderdt.grp").is_file():
        raise ValueError("Expected a native group directory containing folderdt.grp")
    _ready()
    before = {d["hwnd"] for d in list_documents()["documents"]}
    _menu([1, 2], 5)
    w = _wait(lambda: _windows("TPidMain"), description="native project browser")[0]
    edits = _children(w, "TEdit")
    address = _one(edits, "browser address")
    b.set_text(address["hwnd"], str(path.parent))
    _post(address["hwnd"], 0x100, 13)
    _post(address["hwnd"], 0x101, 13)
    check = _one(_children(w, "TCheckBox", "全部载入(群组)"), "all group pages checkbox")
    _checked(check, all_pages)
    # Filter by group name so a thumbnail is never chosen merely by screen position.
    search = _one(_children(w, "TCheckBox", "搜索群组名称"), "group name search")
    search_edits = sorted(_children(w, "Edit"), key=lambda c: c["rect"][1])
    if len(search_edits) != 2:
        raise RuntimeError("Project browser search fields differ from the observed profile")
    b.set_text(search_edits[-1]["hwnd"], path.name)
    _checked(search, True)
    _post(search_edits[-1]["hwnd"], 0x100, 13)
    _post(search_edits[-1]["hwnd"], 0x101, 13)
    time.sleep(0.7)
    cells = _wait(lambda: _children(w, "TPicDirDisp"), description="filtered group thumbnail")
    cell = _one(cells, "filtered group thumbnail")
    rect = b.W.RECT()
    b.get_client_rect(cell["hwnd"], C.byref(rect))
    _click_at(cell["hwnd"], rect.right // 2, rect.bottom // 4, double=True)
    expected = str(path).casefold()
    def loaded():
        docs = [d for d in list_documents()["documents"] if expected in d["text"].casefold() and d["hwnd"] not in before]
        return docs if docs and not _windows("TPidMain") and not _windows("TReadDataForm") else None
    docs = _wait(loaded, 45, "group pages to load")
    # Loading can publish pages in stages; wait for the document count to settle.
    last_count, stable_since = len(docs), time.monotonic()
    while time.monotonic() - stable_since < 1:
        time.sleep(0.2)
        docs = loaded() or docs
        if len(docs) != last_count:
            last_count, stable_since = len(docs), time.monotonic()
    return {"loaded": True, "project_path": str(path), "all_pages": all_pages, "documents": docs,
            "note": "Layered group files can share a single document window"}


def save_project_as(destination):
    destination = Path(destination).resolve()
    if destination.exists():
        raise FileExistsError(f"Destination already exists: {destination}")
    if not destination.parent.is_dir() or not re.fullmatch(r"[A-Za-z0-9_-]{1,24}", destination.name):
        raise ValueError("Use an existing parent directory and a 1-24 character ASCII group name")
    _ready()
    _menu([1, 8], 15)
    w = _wait(lambda: _windows("TSaveAsForm"), description="Save group as dialog")[0]
    edits = sorted(_children(w, "Edit"), key=lambda c: c["rect"][1])
    if len(edits) != 2:
        raise RuntimeError("Save group dialog differs from profile")
    b.set_text(edits[0]["hwnd"], destination.name)
    b.set_text(edits[1]["hwnd"], str(destination.parent))
    _button(w, "储存")
    _wait(lambda: (destination / "folderdt.grp").is_file(), 45, "new group files")
    _wait(lambda: not _windows("TSaveAsForm") and str(destination).casefold() in b.main_window()["text"].casefold(),
          45, "saved group to become active")
    time.sleep(1)
    from shima_files import inspect_project
    return {"saved": True, "project": inspect_project(str(destination))}


def save_project():
    _ready()
    title = b.main_window()["text"]
    match = re.search(r" - \[(.*) \([^)]*\)\]$", title)
    if not match or not Path(match.group(1)).is_dir():
        raise RuntimeError("Active page is not a native group; use save_project_as")
    root = Path(match.group(1))
    before = {str(p): p.stat().st_mtime_ns for p in root.rglob("*") if p.is_file()}
    _menu([1, 7], 14)
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        state = _dialog_state()
        if state["state"] == "needs_input":
            return state
        changed = [str(p) for p in root.rglob("*") if p.is_file() and p.stat().st_mtime_ns != before.get(str(p))]
        if changed:
            return {"saved": True, "project_path": str(root), "changed_files": changed}
        time.sleep(0.2)
    return {"saved": False, "state": "unconfirmed", "note": "No changed file timestamp was observed; this is not treated as success"}


def _canvas_click(x, y):
    if not (0 < x < 1 and 0 < y < 1):
        raise ValueError("Canvas x/y must be fractions strictly between 0 and 1")
    w = b.main_window()
    doc = _one([d for d in list_documents()["documents"] if d["text"] in w["text"]], "active document")
    canvas = _one(_children(doc, "TScrollBoxEx"), "active canvas")
    rect = b.W.RECT()
    b.get_client_rect(canvas["hwnd"], C.byref(rect))
    _click_at(canvas["hwnd"], int(rect.right * x), int(rect.bottom * y))


def _auto_settings(already_expanded):
    main = b.main_window()
    toolbar = _one(_children(main, "TToolbar97", "编织选项"), "knitting options toolbar")
    scale = b.ui_dpi(main["hwnd"]) / 96
    _click_client_point(toolbar, int(42 * scale), int(25 * scale))
    w = _wait(lambda: _windows("TAutoSetSwgXForm"), description="automatic control settings")[0]
    check = _one(_children(w, "TCheckBox", "自动控制花样展开"), "auto expansion setting")
    old = bool(b.send(check["hwnd"], 0xF0))
    _checked(check, not already_expanded)
    _button(w, "设定")
    _wait(lambda: not _windows("TAutoSetSwgXForm"), description="automatic settings to close")
    return {"automatic_pattern_expansion_before": old, "automatic_pattern_expansion_after": not already_expanded}


def prepare_compile(document_query="(S Paint)", already_expanded=False, canvas_x=0.5, canvas_y=0.25):
    _ready()
    active = activate_document(document_query)
    settings = _auto_settings(already_expanded)
    _menu([4, 0], 103)
    _canvas_click(canvas_x, canvas_y)
    w = _wait(lambda: _windows("TAreaKnitForm"), description="compile range selector")[0]
    # This selector deliberately permits interaction with the pattern behind it.
    # A second canvas selection asks KnitPaint to detect the actual structure.
    _canvas_click(canvas_x, canvas_y)
    time.sleep(0.2)
    if _windows("TAutoProcMenuForm"):
        return {"state": "parameters_ready", "active_document": active["document"], "settings": settings,
                "selected_range": None, "window": _window("TAutoProcMenuForm"),
                "note": "Native automatic point selection advanced directly to compiler parameters; no output has been generated"}
    values = [{"hwnd": c["hwnd"], "text": b.read_control_text(c["hwnd"])} for c in _children(w, "TEditUpDown")]
    sizes = sorted(_children(w, "TEditUpDown"), key=lambda c: (-c["rect"][1], c["rect"][0]))[:2]
    sizes.sort(key=lambda c: c["rect"][0])
    selected = {"width": int(b.read_control_text(sizes[0]["hwnd"])), "height": int(b.read_control_text(sizes[1]["hwnd"]))} if len(sizes) == 2 else None
    return {"state": "range_selection", "active_document": active["document"], "settings": settings,
            "range_values": values, "selected_range": selected, "window": w,
            "note": "Review selected range; compile_project confirms this range. Canvas fractions refer to the current viewport."}


def compile_project(output_path, document_query="(S Paint)", already_expanded=False, canvas_x=0.5, canvas_y=0.25, timeout_seconds=40):
    if not math.isfinite(timeout_seconds) or not 0 < timeout_seconds <= 50:
        raise ValueError("timeout_seconds must be > 0 and <= 50; poll operation_status for longer operations")
    output = Path(output_path).resolve()
    if output.suffix.lower() != ".000" or not output.parent.is_dir():
        raise ValueError("Use an existing output directory and a .000 filename")
    if output.exists():
        raise FileExistsError(f"Refusing to overwrite existing compiled program: {output}")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,24}\.000", output.name, re.IGNORECASE):
        raise ValueError("Use a 1-24 character ASCII program basename")
    if _windows("TAutoProcMenuForm"):
        prepared = {"state": "existing_parameters"}
    elif _windows("TAreaKnitForm"):
        prepared = {"state": "existing_range_selection"}
    else:
        prepared = prepare_compile(document_query, already_expanded, canvas_x, canvas_y)
    if _windows("TAreaKnitForm"):
        _button(_window("TAreaKnitForm"), "确定")
    def params_or_prompt():
        return _windows("TAutoProcMenuForm") or _windows("TMessageForm")
    found = _wait(params_or_prompt, 20, "compiler parameters")
    if found[0]["class"] != "TAutoProcMenuForm":
        return {**_dialog_state(), "output_path": str(output), "prepared": prepared}
    w = found[0]
    edits = _children(w, "TEdit")
    folder = _one([c for c in edits if Path(b.read_control_text(c["hwnd"])).is_dir()], "compiler output directory")
    name = _one([c for c in edits if c["hwnd"] != folder["hwnd"]], "compiler output name")
    b.set_text(folder["hwnd"], str(output.parent) + "\\")
    b.set_text(name["hwnd"], output.name)
    _button(w, "处理实行")
    state = _wait_compile(output, timeout_seconds)
    state["prepared"] = prepared
    return state


def _wait_compile(output, timeout_seconds):
    if not 0 < timeout_seconds <= 50:
        raise ValueError("timeout_seconds must be > 0 and <= 50; poll status for longer operations")
    deadline = time.monotonic() + timeout_seconds
    last_size, stable = None, time.monotonic()
    while time.monotonic() < deadline:
        messages = _windows("TMessageForm")
        if messages:
            return {**_dialog_state(), "operation": "compile", "output_path": str(output)}
        if output.is_file() and output.stat().st_size > 0:
            size = output.stat().st_size
            if size != last_size:
                last_size, stable = size, time.monotonic()
            if time.monotonic() - stable > 0.7:
                return {"state": "output_written", "compiled": True, "output_path": str(output), "bytes": size,
                        "sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
                        "note": "Program file was written; run the native knit check before treating it as validated"}
        time.sleep(0.2)
    return {"state": "running", "operation": "compile", "output_path": str(output)}


def operation_status(output_path=""):
    if output_path:
        return _wait_compile(Path(output_path).resolve(), 1)
    return _dialog_state()


def _open_check_window():
    if _windows("TfKnitSim"):
        return _restore(_window("TfKnitSim"))
    if not _windows("TfKnitInput"):
        _ready()
        _menu([4, 2], 105)
    w = _wait(lambda: _windows("TfKnitInput"), description="knitting adjustment window")[0]
    w = _restore(w)
    # This VCL speed button has no native HWND. Coordinates are client-relative,
    # anchored to the lower edge and scaled using the window's actual DPI.
    rect = b.W.RECT()
    b.get_client_rect(w["hwnd"], C.byref(rect))
    scale = b.ui_dpi(w["hwnd"]) / 96
    _click_client_point(w, int(192 * scale), rect.bottom - int(25 * scale))
    return _wait(lambda: _windows("TfKnitSim"), description="knit check window")[0]


def get_check_result():
    w = _window("TfKnitSim")
    memos = _children(w, "TMemo")
    raw = "\n".join(b.read_control_text(c["hwnd"]) for c in memos)
    edits = sorted(_children(w, "TEdit"), key=lambda c: c["rect"][1])
    filename = b.read_control_text(edits[0]["hwnd"]) if edits else ""
    model = b.read_control_text(edits[1]["hwnd"]) if len(edits) > 1 else ""
    passed = "没有发现错误" in raw
    total = re.search(r"总共行数[：:]\s*(\d+)", raw)
    timing = re.search(r"编织时间[：:]\s*(\d+)分(\d+)秒", raw)
    return {"state": "completed" if raw.strip() else "pending", "passed": passed if raw.strip() else None,
            "program_path": filename, "machine": model, "raw_text": raw,
            "total_rows": int(total[1]) if total else None,
            "estimated_seconds": int(timing[1]) * 60 + int(timing[2]) if timing else None,
            "available_buttons": [{"text": c["text"], "enabled": c["enabled"]} for c in _children(w, "TButton")]}


def run_knit_check(program_path, timeout_seconds=40):
    path = Path(program_path).resolve(strict=True)
    if path.suffix.lower() != ".000" or not path.is_file():
        raise ValueError("Expected an existing .000 knitting program")
    if not 0 < timeout_seconds <= 50:
        raise ValueError("timeout_seconds must be > 0 and <= 50")
    w = _open_check_window()
    def responsive():
        try:
            b.send(w["hwnd"], 0, timeout_ms=150)
            return True
        except (OSError, RuntimeError):
            return False
    _wait(responsive, min(timeout_seconds, 40), "knit check UI to become responsive")
    edits = sorted(_children(w, "TEdit"), key=lambda c: c["rect"][1])
    if len(edits) != 2:
        raise RuntimeError("Knit check filename/model fields differ from profile")
    b.set_text(edits[0]["hwnd"], str(path))
    for memo in _children(w, "TMemo"):
        b.set_text(memo["hwnd"], "")
    _button(w, "模拟开始")
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        if _windows("TMessageForm"):
            return _dialog_state()
        try:
            result = get_check_result()
        except OSError as exc:
            if getattr(exc, "winerror", None) == 1460:
                continue
            raise
        if result["raw_text"].strip() and str(path).casefold() == result["program_path"].casefold():
            return result
        time.sleep(0.2)
    return {"state": "running", "operation": "knit_check", "program_path": str(path)}


def run_knitting_assist(timeout_seconds=40):
    w = _window("TfKnitSim")
    _button(w, "编织助手")
    result = _wait(lambda: _windows("TMachineSim") or _windows("TMessageForm"),
                   min(timeout_seconds, 50), "knitting assist result")
    return get_assist_result() if result[0]["class"] == "TMachineSim" else _dialog_state()


def get_assist_result():
    w = _window("TMachineSim")
    box = _one(_children(w, "TListBox"), "assistant messages list")
    count = b.send(box["hwnd"], 0x18B)
    if count > 10000:
        raise RuntimeError("Assistant list exceeds the supported bound")
    messages = []
    for index in range(count):
        length = b.send(box["hwnd"], 0x18A, index)
        if length > 65536:
            raise RuntimeError("Assistant message exceeds supported bounds")
        text = C.create_unicode_buffer(length + 1)
        b.send(box["hwnd"], 0x189, index, C.cast(text, C.c_void_p).value)
        messages.append(text.value)
    return {"state": "result_window", "messages": messages, "message_count": len(messages),
            "note": "Assistant messages are reported verbatim; they are not discarded when the knit check passes"}


def respond_dialog(window_class, button_text):
    if window_class in {"TShimaMainForm", "TApplication"}:
        raise ValueError("Use a dialog class, not the application main window")
    w = _window(window_class)
    _button(w, button_text)
    if window_class in {"TMessageForm", "TResultMessage"}:
        _wait(lambda: not b.is_window(w["hwnd"]) or not b.is_visible(w["hwnd"]), 3, "reviewed prompt to close")
    return {"submitted": True, "dialog": window_class, "button": button_text}


def close_dialog(window_class):
    if window_class not in CLOSABLE:
        raise ValueError(f"Dialog is not on the close allowlist: {window_class}")
    w = _window(window_class)
    _post(w["hwnd"], 0x10)
    _wait(lambda: not _windows(window_class), description=f"{window_class} to close")
    return {"closed": True, "window_class": window_class}


def open_3d_viewer():
    existing = get_viewer_state()
    if existing["windows"]:
        existing["note"] = "An existing viewer is open; no program was resent. Verify its course progress and rendered fabric."
        return existing
    blockers = [w for w in _windows() if w["class"] in {"#32770", "TMessageForm", "TResultMessage"}]
    if blockers:
        return _dialog_state()
    if _windows("TMachineSim"):
        close_dialog("TMachineSim")
    w = _restore(_window("TfKnitSim"))
    scale = b.ui_dpi(w["hwnd"]) / 96
    _click_client_point(w, int(140 * scale), int(158 * scale))
    deadline = time.monotonic() + 25
    while time.monotonic() < deadline:
        state = get_viewer_state()
        if state["windows"] and any(c["class"] == "TTrackBar" for c in state.get("controls", [])):
            # A single request is intentional: retransmitting while SDS is busy
            # can raise a native focus error and restart the external viewer.
            state["program_transfer_requested"] = True
            state["note"] = "A viewer window is open. Verify course progress or the rendered fabric; window existence alone does not prove a complete garment simulation."
            return state
        if any(w["class"] in {"#32770", "TMessageForm"} for w in _windows()):
            return _dialog_state()
        time.sleep(0.3)
    if get_viewer_state()["windows"] or any(w["class"] in PROGRESS_WINDOWS for w in _windows()):
        return {"state": "running", "operation": "open_3d_viewer", "note": "One request was sent; poll get_viewer_state and operation_status without resending"}
    return {"state": "unavailable", "reason": "No 3D viewer window appeared; the native 3D button can be unavailable for this program/session"}


def get_viewer_state():
    procs = b.processes()
    windows = [dict(w, process=procs.get(w["pid"])) for w in b.collect()
               if w["visible"] and procs.get(w["pid"], "").lower() in {"knittingviewer.exe", "knitmc3dsim.exe"}
               and w["class"] != "TApplication"]
    result = {"state": "open" if windows else "not_running", "windows": windows}
    frames = [w for w in windows if w["class"] == "TShimaMainForm"]
    if len(frames) == 1:
        w = frames[0]
        children = _children(w)
        result["controls"] = children
        result["menus"] = b.read_menu(b.get_menu(w["hwnd"]))
        result["values"] = []
        for c in children:
            if c["class"] in {"TEditUpDown", "TEdit", "TEditUpDownF", "TStatusBar"}:
                result["values"].append({"hwnd": c["hwnd"], "class": c["class"], "text": b.read_control_text(c["hwnd"])})
        bars = [c for c in children if c["class"] == "TStatusBar"]
        result["status_panels"] = _status_panels(bars[0]) if len(bars) == 1 else []
        course = re.search(r"主张数[：:]\s*(\d+)", " ".join(result["status_panels"]))
        result["course"] = int(course[1]) if course else None
    return result


def _status_panels(control):
    """Marshal SB_GETTEXT through a temporary target-process buffer, freed in finally.

    Status-bar messages are above WM_USER and Windows does not marshal their
    output pointers. No code is injected and no application data is edited.
    """
    open_process = b.bind(b.K, "OpenProcess", [b.W.DWORD, b.W.BOOL, b.W.DWORD], b.HANDLE)
    allocate = b.bind(b.K, "VirtualAllocEx", [b.HANDLE, C.c_void_p, C.c_size_t, b.W.DWORD, b.W.DWORD], C.c_void_p)
    release = b.bind(b.K, "VirtualFreeEx", [b.HANDLE, C.c_void_p, C.c_size_t, b.W.DWORD], b.W.BOOL)
    read = b.bind(b.K, "ReadProcessMemory", [b.HANDLE, C.c_void_p, C.c_void_p, C.c_size_t, C.POINTER(C.c_size_t)], b.W.BOOL)
    count = b.send(control["hwnd"], 0x406)
    if count > 64:
        raise RuntimeError("Viewer status bar has too many parts")
    process = open_process(0x1018, False, control["pid"])
    if not process:
        return []
    remote = None
    try:
        remote = allocate(process, None, 8192, 0x3000, 4)
        if not remote:
            return []
        texts = []
        for index in range(count):
            length = b.send(control["hwnd"], 0x40C, index) & 0xFFFF
            if length >= 4096:
                raise RuntimeError("Viewer status part exceeds buffer bounds")
            b.send(control["hwnd"], 0x40D, index, remote)
            local = C.create_unicode_buffer(length + 1)
            received = C.c_size_t()
            if not read(process, remote, C.cast(local, C.c_void_p), C.sizeof(local), C.byref(received)):
                raise C.WinError(C.get_last_error())
            texts.append(local.value)
        return texts
    finally:
        if remote:
            release(process, remote, 0, 0x8000)
        b.close_handle(process)


def viewer_action(action):
    actions = {"return_to_beginning": 22, "previous_course": 61, "previous_frame": 95,
               "toggle_play": 132, "next_frame": 168, "next_course": 202}
    if action not in actions:
        raise ValueError(f"Supported viewer actions: {list(actions)}")
    state = get_viewer_state()
    w = _one([w for w in state["windows"] if w["class"] == "TShimaMainForm"], "3D viewer")
    track = _one(_children(w, "TTrackBar"), "viewer playback speed")
    panel = b.window(b.get_parent(track["hwnd"]))
    scale = b.ui_dpi(w["hwnd"]) / 96
    _click_at(panel["hwnd"], int(actions[action] * scale), int(72 * scale))
    time.sleep(0.2)
    return {"submitted": True, "action": action, "state": get_viewer_state(),
            "note": "toggle_play toggles playback; other actions are single steps. Frame progress is visual and is not equated with one needle."}


def capture_viewer(output):
    from PIL import ImageGrab
    path = Path(output).resolve()
    if path.suffix.lower() != ".png" or path.exists():
        raise ValueError("Use a new .png path")
    state = get_viewer_state()
    w = _one([w for w in state["windows"] if w["class"] == "TShimaMainForm"], "3D viewer")
    # Read-only capture remains useful while the native viewer is rendering.
    # Focusing a temporarily disabled VCL form can trigger a native exception.
    if w["enabled"]:
        w = _restore(w)
    left, top, right, bottom = w["rect"]
    sx, sy = b.U.GetSystemMetrics(76), b.U.GetSystemMetrics(77)
    box = (max(left, sx), max(top, sy), min(right, sx + b.U.GetSystemMetrics(78)), min(bottom, sy + b.U.GetSystemMetrics(79)))
    pic = ImageGrab.grab(bbox=box, all_screens=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        pic.save(stream, format="PNG")
    return {"path": str(path), "width": pic.width, "height": pic.height, "course": state.get("course"),
            "note": "Visible desktop capture; another window can occlude the viewer"}
