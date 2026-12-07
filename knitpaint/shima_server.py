"""MCP stdio frontend for native KnitPaint workflows and offline project files."""
from typing import Any
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from shima_api import VERSION, execute

mcp = MCPServer("shima-knitpaint", version=VERSION, instructions=(
    "Controls verified KnitPaint R-18.A and provides offline project/DAT operations. "
    "Read capabilities and get_status before selecting a workflow. Native GUI tools require the "
    "interactive Windows desktop; GUI mutations share a process-independent Windows mutex. "
    "open_pattern imports a standalone DAT; open_project loads a native group project. "
    "Offline numeric-code edits do not imply knitting correctness. Respect returned validation "
    "limits and inspect controls when an unexpected dialog blocks an operation."
))


def invoke(operation, **arguments):
    try:
        return execute(operation, **arguments)
    except (OSError, ValueError, RuntimeError, ImportError) as exc:
        raise ToolError(str(exc)) from exc


@mcp.tool(structured_output=True)
def get_status() -> dict[str, Any]:
    """Read the KnitPaint processes, visible windows and desktop availability."""
    return invoke("get_status")


@mcp.tool(structured_output=True)
def get_controls() -> dict[str, Any]:
    """Read native controls and their text, including visible dialogs and pattern titles."""
    return invoke("get_controls")


@mcp.tool(structured_output=True)
def get_menus() -> dict[str, Any]:
    """Read menu IDs, positions and enabled states. Self-drawn labels can be empty."""
    return invoke("get_menus")


@mcp.tool(structured_output=True)
def open_pattern(path: str) -> dict[str, Any]:
    """Import an existing standalone .DAT to a new page; verify its full path in a new window title. Changes the visible UI."""
    return invoke("open_pattern", path=path)


@mcp.tool(structured_output=True)
def open_project_browser() -> dict[str, Any]:
    """Open KnitPaint's native project browser. Does not load or save a project."""
    return invoke("open_project_browser")


@mcp.tool(structured_output=True)
def close_project_browser() -> dict[str, Any]:
    """Close only the native project browser opened for browsing."""
    return invoke("close_project_browser")


@mcp.tool(structured_output=True)
def capture_preview(output: str) -> dict[str, Any]:
    """Focus KnitPaint and save its visible window to a new PNG path. Returns the local path, not image bytes."""
    return invoke("capture_preview", output=output)


@mcp.tool(structured_output=True)
def capabilities() -> dict[str, Any]:
    """Read implemented workflows, validation evidence and remaining limits."""
    return invoke("capabilities")


@mcp.tool(structured_output=True)
def launch() -> dict[str, Any]:
    """Launch KnitPaint through the installed SDS launcher and wait for its native window."""
    return invoke("launch")


@mcp.tool(structured_output=True)
def list_documents() -> dict[str, Any]:
    """List native open documents and their identifiers or titles."""
    return invoke("list_documents")


@mcp.tool(structured_output=True)
def activate_document(query: str) -> dict[str, Any]:
    """Activate one native document matched by its unique title/query."""
    return invoke("activate_document", query=query)


@mcp.tool(structured_output=True)
def open_project(path: str, all_pages: bool = True) -> dict[str, Any]:
    """Open a native full group project through its browser and verify loaded pages."""
    return invoke("open_project", path=path, all_pages=all_pages)


@mcp.tool(structured_output=True)
def save_project_as(destination: str) -> dict[str, Any]:
    """Save the active native project to a new destination and verify resulting files."""
    return invoke("save_project_as", destination=destination)


@mcp.tool(structured_output=True)
def save_project() -> dict[str, Any]:
    """Save changes to the currently loaded native project. Writes project files."""
    return invoke("save_project")


@mcp.tool(structured_output=True)
def prepare_compile(document_query: str = "(S Paint)", already_expanded: bool = False,
                    canvas_x: float = 0.5, canvas_y: float = 0.25) -> dict[str, Any]:
    """Prepare native automatic-control options. Canvas coordinates are normalized."""
    return invoke("prepare_compile", document_query=document_query, already_expanded=already_expanded,
                  canvas_x=canvas_x, canvas_y=canvas_y)


@mcp.tool(structured_output=True)
def compile_project(output_path: str, document_query: str = "(S Paint)", already_expanded: bool = False,
                    canvas_x: float = 0.5, canvas_y: float = 0.25, timeout_seconds: float = 40) -> dict[str, Any]:
    """Run native automatic-control compilation and inspect the output state."""
    return invoke("compile_project", output_path=output_path, document_query=document_query,
                  already_expanded=already_expanded, canvas_x=canvas_x, canvas_y=canvas_y,
                  timeout_seconds=timeout_seconds)


@mcp.tool(structured_output=True)
def run_knit_check(program_path: str, timeout_seconds: float = 40) -> dict[str, Any]:
    """Run the native knit simulation/check for a .000 knitting program and read its result."""
    return invoke("run_knit_check", program_path=program_path, timeout_seconds=timeout_seconds)


@mcp.tool(structured_output=True)
def get_check_result() -> dict[str, Any]:
    """Read the current native knitting-check result without starting a new check."""
    return invoke("get_check_result")


@mcp.tool(structured_output=True)
def get_assist_result() -> dict[str, Any]:
    """Read the visible native assistant message list, including warnings."""
    return invoke("get_assist_result")


@mcp.tool(structured_output=True)
def capture_viewer(output: str) -> dict[str, Any]:
    """Focus the native 3D viewer and capture its visible window to a new PNG."""
    return invoke("capture_viewer", output=output)


@mcp.tool(structured_output=True)
def run_knitting_assist(timeout_seconds: float = 40) -> dict[str, Any]:
    """Run native knitting assist from an eligible check context and read its result."""
    return invoke("run_knitting_assist", timeout_seconds=timeout_seconds)


@mcp.tool(structured_output=True)
def open_3d_viewer() -> dict[str, Any]:
    """Open the native 3D knitting viewer from its eligible simulation context."""
    return invoke("open_3d_viewer")


@mcp.tool(structured_output=True)
def get_viewer_state() -> dict[str, Any]:
    """Read native 3D knitting-viewer state and exposed controls."""
    return invoke("get_viewer_state")


@mcp.tool(structured_output=True)
def viewer_action(action: str) -> dict[str, Any]:
    """Perform a viewer action supported by the current workflows; check capabilities first."""
    return invoke("viewer_action", action=action)


@mcp.tool(structured_output=True)
def close_dialog(window_class: str) -> dict[str, Any]:
    """Close one explicitly identified, supported native dialog class."""
    return invoke("close_dialog", window_class=window_class)


@mcp.tool(structured_output=True)
def inspect_project(directory: str) -> dict[str, Any]:
    """Inventory project files and supported top-level DATs; does not infer machine metadata."""
    return invoke("inspect_project", directory=directory)


@mcp.tool(structured_output=True)
def operation_status(output_path: str = "") -> dict[str, Any]:
    """Inspect a pending native operation, visible prompts and optional generated output file."""
    return invoke("operation_status", output_path=output_path)


@mcp.tool(structured_output=True)
def respond_dialog(window_class: str, button_text: str) -> dict[str, Any]:
    """Click a named button in one explicitly identified native dialog after reviewing its prompt."""
    return invoke("respond_dialog", window_class=window_class, button_text=button_text)


@mcp.tool(structured_output=True)
def clone_project(source: str, destination: str) -> dict[str, Any]:
    """Copy a complete project to a new directory, verify file hashes and write a manifest."""
    return invoke("clone_project", source=source, destination=destination)


@mcp.tool(structured_output=True)
def read_pattern(path: str) -> dict[str, Any]:
    """Read DAT dimensions, numeric-code statistics and storage bounds without opening KnitPaint."""
    return invoke("read_pattern", path=path)


@mcp.tool(structured_output=True)
def edit_pattern_rectangle(source: str, output: str, x: int, y: int, width: int, height: int, code: int) -> dict[str, Any]:
    """Write a new DAT with one rectangle changed in zero-based decoded storage coordinates."""
    return invoke("edit_pattern_rectangle", source=source, output=output, x=x, y=y,
                  width=width, height=height, code=code)


@mcp.tool(structured_output=True)
def get_pattern_code(path: str, x: int, y: int) -> dict[str, Any]:
    """Pick the exact numeric DAT code at zero-based storage x/y; returned RGB is diagnostic, not the native palette."""
    return invoke("get_pattern_code", path=path, x=x, y=y)


@mcp.tool(structured_output=True)
def render_pattern_preview(path: str, output: str, scale: int = 1, max_dimension: int = 2048,
                           x: int = 0, y: int = 0, width: int | None = None, height: int | None = None,
                           show_grid: bool = False) -> dict[str, Any]:
    """Export a new diagnostic PNG with code/color legend. Optional crop, nearest-neighbor scale and grid; no native palette is inferred."""
    return invoke("render_pattern_preview", path=path, output=output, scale=scale, max_dimension=max_dimension,
                  x=x, y=y, width=width, height=height, show_grid=show_grid)


@mcp.tool(structured_output=True)
def draw_pattern_line(source: str, output: str, x1: int, y1: int, x2: int, y2: int,
                      code: int, thickness: int = 1) -> dict[str, Any]:
    """Draw an endpoint-inclusive DAT line to a new file. Odd square brush 1..31; coordinates are storage cells, not physical needles."""
    return invoke("draw_pattern_line", source=source, output=output, x1=x1, y1=y1, x2=x2, y2=y2, code=code, thickness=thickness)


@mcp.tool(structured_output=True)
def mirror_pattern(source: str, output: str, axis: str = "horizontal", x: int = 0, y: int = 0,
                    width: int | None = None, height: int | None = None) -> dict[str, Any]:
    """Mirror a DAT or rectangular region to a new file: horizontal swaps left/right, vertical swaps top/bottom, both swaps both."""
    return invoke("mirror_pattern", source=source, output=output, axis=axis, x=x, y=y, width=width, height=height)


@mcp.tool(structured_output=True)
def copy_pattern_region(source: str, output: str, source_x: int, source_y: int, width: int, height: int,
                         target_x: int, target_y: int, target_pattern: str = "",
                         transparent_code: int | None = None) -> dict[str, Any]:
    """Copy a DAT region, including overlapping moves, into a new file. Optional different base DAT and transparent code; preserve target header."""
    return invoke("copy_pattern_region", source=source, output=output, source_x=source_x, source_y=source_y,
                  width=width, height=height, target_x=target_x, target_y=target_y,
                  target_pattern=target_pattern, transparent_code=transparent_code)


@mcp.tool(structured_output=True)
def compare_patterns(left: str, right: str, max_examples: int = 20) -> dict[str, Any]:
    """Compare DAT pixels, changed bounds and code transitions with bounded examples; different grid dimensions are reported without alignment."""
    return invoke("compare_patterns", left=left, right=right, max_examples=max_examples)


if __name__ == "__main__":
    mcp.run(transport="stdio")
