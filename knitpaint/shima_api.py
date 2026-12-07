"""Lazy operation registry shared by the command-line and MCP frontends."""
from importlib import import_module

VERSION = "0.3.0"

# Boolean: mutates the live GUI. Offline file creation does not need this lock.
OPERATIONS = {
    "get_status": ("shima_bridge", "status", False),
    "get_controls": ("shima_bridge", "controls", False),
    "get_menus": ("shima_bridge", "menus", False),
    "open_pattern": ("shima_bridge", "open_pattern", True),
    "open_project_browser": ("shima_bridge", "open_dialog", True),
    "close_project_browser": ("shima_bridge", "close_browser", True),
    "capture_preview": ("shima_bridge", "capture_preview", True),
    "focus": ("shima_bridge", "focus", True),
    "verify_version": ("shima_bridge", "verify_version", False),
    "capabilities": ("shima_workflows", "capabilities", False),
    "launch": ("shima_workflows", "launch", True),
    "list_documents": ("shima_workflows", "list_documents", False),
    "activate_document": ("shima_workflows", "activate_document", True),
    "open_project": ("shima_workflows", "open_project", True),
    "save_project_as": ("shima_workflows", "save_project_as", True),
    "save_project": ("shima_workflows", "save_project", True),
    "prepare_compile": ("shima_workflows", "prepare_compile", True),
    "compile_project": ("shima_workflows", "compile_project", True),
    "run_knit_check": ("shima_workflows", "run_knit_check", True),
    "get_check_result": ("shima_workflows", "get_check_result", False),
    "get_assist_result": ("shima_workflows", "get_assist_result", False),
    "capture_viewer": ("shima_workflows", "capture_viewer", True),
    "run_knitting_assist": ("shima_workflows", "run_knitting_assist", True),
    "open_3d_viewer": ("shima_workflows", "open_3d_viewer", True),
    "get_viewer_state": ("shima_workflows", "get_viewer_state", False),
    "viewer_action": ("shima_workflows", "viewer_action", True),
    "close_dialog": ("shima_workflows", "close_dialog", True),
    "operation_status": ("shima_workflows", "operation_status", False),
    "respond_dialog": ("shima_workflows", "respond_dialog", True),
    "inspect_project": ("shima_files", "inspect_project", False),
    "clone_project": ("shima_files", "clone_project", False),
    "read_pattern": ("shima_files", "read_pattern", False),
    "edit_pattern_rectangle": ("shima_files", "edit_pattern_rectangle", False),
    "get_pattern_code": ("shima_editing", "get_pattern_code", False),
    "render_pattern_preview": ("shima_editing", "render_pattern_preview", False),
    "draw_pattern_line": ("shima_editing", "draw_pattern_line", False),
    "mirror_pattern": ("shima_editing", "mirror_pattern", False),
    "copy_pattern_region": ("shima_editing", "copy_pattern_region", False),
    "compare_patterns": ("shima_editing", "compare_patterns", False),
}


def execute(operation: str, **arguments) -> dict:
    try:
        module, function_name, mutates_gui = OPERATIONS[operation]
    except KeyError as exc:
        raise ValueError(f"Unknown operation: {operation}") from exc
    function = getattr(import_module(module), function_name)
    if mutates_gui:
        from shima_lock import gui_lock
        with gui_lock(operation):
            return function(**arguments)
    return function(**arguments)
