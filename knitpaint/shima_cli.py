"""JSON command-line frontend for the same operations exposed by MCP."""
import argparse
import json
import math
import sys
from shima_api import VERSION, execute


def finite_timeout(value):
    number = float(value)
    if not math.isfinite(number) or not 0 < number <= 50:
        raise argparse.ArgumentTypeError("Timeout must be greater than 0 and at most 50 seconds")
    return number


def fraction(value):
    number = float(value)
    if not math.isfinite(number) or not 0 < number < 1:
        raise argparse.ArgumentTypeError("Canvas position must be strictly between 0 and 1")
    return number


def build_parser():
    parser = argparse.ArgumentParser(description="Control the observed KnitPaint R-18.A installation; results are JSON")
    parser.add_argument("--version", action="version", version=f"shima-knitpaint-mcp {VERSION}")
    sub = parser.add_subparsers(dest="command", required=True)
    def add(command, operation, help_text):
        item = sub.add_parser(command, help=help_text)
        item.set_defaults(operation=operation)
        return item
    simple = {
        "status": ("get_status", "Read live process, window and desktop status"),
        "controls": ("get_controls", "Read live window/control details"),
        "menus": ("get_menus", "Read menu IDs and enabled states"),
        "focus": ("focus", "Bring KnitPaint to the foreground"),
        "open-dialog": ("open_project_browser", "Open the native project browser"),
        "close-browser": ("close_project_browser", "Close the native project browser"),
        "version": ("verify_version", "Verify the installed KnitPaint executable"),
        "capabilities": ("capabilities", "Read workflow validation limits"),
        "launch": ("launch", "Launch KnitPaint through the installed SDS launcher"),
        "list-documents": ("list_documents", "List open pattern documents"),
        "save-project": ("save_project", "Save the currently loaded project"),
        "get-check-result": ("get_check_result", "Read the current knit-check result"),
        "get-assist-result": ("get_assist_result", "Read the native assistant messages"),
        "open-3d-viewer": ("open_3d_viewer", "Open the native 3D knitting viewer"),
        "get-viewer-state": ("get_viewer_state", "Read native 3D viewer state"),
    }
    for command, (operation, help_text) in simple.items():
        add(command, operation, help_text)
    add("open-pattern", "open_pattern", "Import a standalone DAT into a new page").add_argument("path")
    add("capture", "capture_preview", "Save a new PNG of the visible KnitPaint window").add_argument("output")
    add("capture-viewer", "capture_viewer", "Capture the visible 3D viewer to a new PNG").add_argument("output")
    add("activate-document", "activate_document", "Activate one document by a unique title match").add_argument("query")
    project = add("open-project", "open_project", "Open a full native group project")
    project.add_argument("path")
    project.add_argument("--all-pages", action=argparse.BooleanOptionalAction, default=True)
    add("save-project-as", "save_project_as", "Save the active native project to a new destination").add_argument("destination")
    def compile_options(item):
        item.add_argument("--document-query", default="(S Paint)")
        item.add_argument("--already-expanded", action="store_true")
        item.add_argument("--canvas-x", type=fraction, default=0.5)
        item.add_argument("--canvas-y", type=fraction, default=0.25)
    compile_options(add("prepare-compile", "prepare_compile", "Prepare native automatic-control options"))
    compile_command = add("compile-project", "compile_project", "Run native compilation and verify output")
    compile_command.add_argument("output_path")
    compile_options(compile_command)
    compile_command.add_argument("--timeout-seconds", type=finite_timeout, default=40)
    knit = add("run-knit-check", "run_knit_check", "Check an existing .000 knitting program")
    knit.add_argument("program_path")
    knit.add_argument("--timeout-seconds", type=finite_timeout, default=40)
    assist = add("run-knitting-assist", "run_knitting_assist", "Run the native knitting-assist check")
    assist.add_argument("--timeout-seconds", type=finite_timeout, default=40)
    add("viewer-action", "viewer_action", "Perform a supported native viewer action").add_argument("action")
    add("close-dialog", "close_dialog", "Close one explicitly identified dialog class").add_argument("window_class")
    operation = add("operation-status", "operation_status", "Read current workflow state and optional output file")
    operation.add_argument("--output-path", default="")
    response = add("respond-dialog", "respond_dialog", "Click a named button in an explicitly identified dialog")
    response.add_argument("window_class")
    response.add_argument("button_text")
    add("inspect-project", "inspect_project", "Inventory project files and supported DATs").add_argument("directory")
    clone = add("clone-project", "clone_project", "Copy a complete project and verify file hashes")
    clone.add_argument("source")
    clone.add_argument("destination")
    add("read-pattern", "read_pattern", "Read DAT dimensions and code statistics").add_argument("path")
    edit = add("edit-pattern-rectangle", "edit_pattern_rectangle", "Write a new DAT with a rectangle changed")
    edit.add_argument("source")
    edit.add_argument("output")
    for name in ("x", "y", "width", "height", "code"):
        edit.add_argument(name, type=int)
    pick = add("get-pattern-code", "get_pattern_code", "Read the numeric code at a DAT storage cell")
    pick.add_argument("path")
    pick.add_argument("x", type=int)
    pick.add_argument("y", type=int)
    def region_options(item):
        item.add_argument("--x", type=int, default=0)
        item.add_argument("--y", type=int, default=0)
        item.add_argument("--width", type=int)
        item.add_argument("--height", type=int)
    preview = add("render-pattern-preview", "render_pattern_preview", "Export a diagnostic PNG with numeric-code color legend")
    preview.add_argument("path")
    preview.add_argument("output")
    preview.add_argument("--scale", type=int, default=1)
    preview.add_argument("--max-dimension", type=int, default=2048)
    preview.add_argument("--show-grid", action="store_true")
    region_options(preview)
    line = add("draw-pattern-line", "draw_pattern_line", "Write a new DAT with a numeric-code line")
    line.add_argument("source")
    line.add_argument("output")
    for name in ("x1", "y1", "x2", "y2", "code"):
        line.add_argument(name, type=int)
    line.add_argument("--thickness", type=int, default=1)
    mirror = add("mirror-pattern", "mirror_pattern", "Mirror a DAT or region into a new file")
    mirror.add_argument("source")
    mirror.add_argument("output")
    mirror.add_argument("--axis", choices=("horizontal", "vertical", "both"), default="horizontal")
    region_options(mirror)
    copy = add("copy-pattern-region", "copy_pattern_region", "Copy a DAT region into a new file, optionally using a different base DAT")
    copy.add_argument("source")
    copy.add_argument("output")
    for name in ("source_x", "source_y", "width", "height", "target_x", "target_y"):
        copy.add_argument(name, type=int)
    copy.add_argument("--target-pattern", default="")
    copy.add_argument("--transparent-code", type=int)
    compare = add("compare-patterns", "compare_patterns", "Report decoded DAT changes with bounded examples")
    compare.add_argument("left")
    compare.add_argument("right")
    compare.add_argument("--max-examples", type=int, default=20)
    sub.add_parser("serve", help="Run the MCP stdio server; stdout is reserved for MCP messages")
    return parser


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    args = vars(build_parser().parse_args())
    command = args.pop("command")
    if command == "serve":
        from shima_server import mcp
        mcp.run(transport="stdio")
        return
    operation = args.pop("operation")
    try:
        value = execute(operation, **args)
        print(json.dumps({"ok": True, "result": value}, ensure_ascii=False, indent=2))
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        raise SystemExit(1)


if __name__ == "__main__":
    main()
