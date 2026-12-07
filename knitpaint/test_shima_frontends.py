"""Real MCP contract checks using offline tools; no live desktop mutations."""
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from shima_api import OPERATIONS, VERSION
from shima_cli import build_parser


class CliTests(unittest.TestCase):
    def test_workflow_arguments(self):
        parsed = vars(build_parser().parse_args([
            "compile-project", "new.000", "--document-query", "S Paint", "--already-expanded",
            "--canvas-x", "0.3", "--canvas-y", "0.4", "--timeout-seconds", "25",
        ]))
        self.assertEqual(parsed["operation"], "compile_project")
        self.assertEqual(parsed["document_query"], "S Paint")
        self.assertTrue(parsed["already_expanded"])
        self.assertEqual(parsed["canvas_x"], 0.3)
        self.assertEqual(parsed["timeout_seconds"], 25)
        self.assertFalse(build_parser().parse_args(["open-project", "folder", "--no-all-pages"]).all_pages)


class McpTests(unittest.IsolatedAsyncioTestCase):
    async def test_structured_tools_and_offline_calls(self):
        root = Path(__file__).parent.resolve()
        params = StdioServerParameters(command=sys.executable, args=[str(root / "shima_server.py")])
        async with stdio_client(params) as (reader, writer):
            async with ClientSession(reader, writer) as session:
                init = await session.initialize()
                self.assertEqual(init.server_info.version, VERSION)
                listed = (await session.list_tools()).tools
                names = {item.name for item in listed}
                self.assertEqual(names, set(OPERATIONS) - {"focus", "verify_version"})
                self.assertTrue({"open_pattern", "open_project", "compile_project", "run_knit_check",
                                 "respond_dialog", "operation_status", "clone_project", "read_pattern"}.issubset(names))
                self.assertTrue(all(item.output_schema is not None for item in listed))
                fixture_directory = tempfile.TemporaryDirectory()
                self.addCleanup(fixture_directory.cleanup)
                sample = Path(fixture_directory.name) / "fixture.DAT"
                header = bytearray(1536)
                struct.pack_into("<4H", header, 0, 0, 0, 3, 2)
                struct.pack_into("<H", header, 8, 1000)
                struct.pack_into("<H", header, 16, 1000)
                sample.write_bytes(header + bytes((0, 12)))
                expected_width, expected_height = 4, 3
                result = await session.call_tool("read_pattern", {"path": str(sample)})
                self.assertFalse(result.is_error)
                self.assertIsInstance(result.structured_content, dict)
                self.assertEqual(result.structured_content["width"], expected_width)
                self.assertEqual(result.structured_content["height"], expected_height)
                with tempfile.TemporaryDirectory() as directory:
                    output = Path(directory) / "edited.DAT"
                    result = await session.call_tool("edit_pattern_rectangle", {
                        "source": str(sample), "output": str(output), "x": 0, "y": 0,
                        "width": 2, "height": 2, "code": 1,
                    })
                    self.assertFalse(result.is_error)
                    self.assertTrue(result.structured_content["header_preserved"])
                    self.assertEqual(result.structured_content["changed_cells"], 4)
                    duplicate = await session.call_tool("edit_pattern_rectangle", {
                        "source": str(sample), "output": str(output), "x": 0, "y": 0,
                        "width": 2, "height": 2, "code": 1,
                    })
                    self.assertTrue(duplicate.is_error)
                    error_text = " ".join(item.text for item in duplicate.content if item.type == "text")
                    self.assertIn("overwrite", error_text)
                    line = Path(directory) / "line.DAT"
                    mirrored = Path(directory) / "mirror.DAT"
                    copied = Path(directory) / "copy.DAT"
                    preview = Path(directory) / "preview.png"
                    calls = [
                        ("draw_pattern_line", {"source": str(sample), "output": str(line), "x1": 0, "y1": 0, "x2": 1, "y2": 1, "code": 3}),
                        ("get_pattern_code", {"path": str(line), "x": 0, "y": 0}),
                        ("mirror_pattern", {"source": str(line), "output": str(mirrored), "width": 2, "height": 2}),
                        ("copy_pattern_region", {"source": str(mirrored), "output": str(copied), "source_x": 0, "source_y": 0,
                                                 "width": 2, "height": 2, "target_x": 2, "target_y": 0}),
                        ("compare_patterns", {"left": str(sample), "right": str(copied), "max_examples": 1}),
                        ("render_pattern_preview", {"path": str(copied), "output": str(preview), "width": 4, "height": 3,
                                                     "scale": 4, "max_dimension": 32, "show_grid": True}),
                    ]
                    for tool, arguments in calls:
                        checked = await session.call_tool(tool, arguments)
                        self.assertFalse(checked.is_error, f"{tool}: {checked.content}")
                        self.assertIsInstance(checked.structured_content, dict)
                        if tool == "get_pattern_code":
                            self.assertEqual(checked.structured_content["code"], 3)
                    self.assertTrue(preview.is_file())
                report = {"version": VERSION, "tool_count": len(names), "tools": sorted(names),
                          "all_tools_have_output_schema": True, "offline_read": "passed",
                          "offline_edit": "passed", "overwrite_error": "passed",
                          "v03_editing_tools": "all six invoked through real stdio MCP",
                          "live_gui_operations": "not invoked by this contract test"}
                (root / "validation" / "frontend-contract.json").write_text(
                    json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    unittest.main(verbosity=2)
