"""Real stdio integration check, with optional visible pattern import and screenshot."""
import argparse
import asyncio
import json
from pathlib import Path
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def run(args):
    root = Path(__file__).resolve().parent
    records = {}
    params = StdioServerParameters(command=sys.executable, args=[str(root / "shima_server.py")])
    async with stdio_client(params) as (reader, writer):
        async with ClientSession(reader, writer) as session:
            init = await session.initialize()
            records["server"] = init.server_info.model_dump(mode="json", by_alias=True)
            records["tools"] = [t.name for t in (await session.list_tools()).tools]
            for name, arguments in [("get_status", {})] + (
                [("open_pattern", {"path": str(Path(args.open_pattern).resolve())})] if args.open_pattern else []
            ) + ([("capture_preview", {"output": str(Path(args.capture).resolve())})] if args.capture else []):
                result = await session.call_tool(name, arguments)
                records[name] = result.model_dump(mode="json", exclude_none=True, by_alias=True)
                if result.is_error:
                    raise RuntimeError(f"MCP tool {name} failed: {records[name]}")
                if name == "get_status":
                    status_result = result.structured_content
                    if status_result is None:
                        status_result = json.loads(next(c.text for c in result.content if c.type == "text"))
                    records["status_payload"] = status_result
            # Some SDK versions wrap a dictionary result in a `result` field.
            status_result = status_result.get("result", status_result)
            if not status_result.get("desktop_accessible") or not status_result.get("running"):
                raise RuntimeError(f"KnitPaint is not accessible from this desktop session: {status_result}")
            if args.check_errors:
                missing = root / "samples" / "DOES_NOT_EXIST_MCP_CHECK.DAT"
                if missing.exists():
                    raise RuntimeError("Missing-file test fixture unexpectedly exists")
                result = await session.call_tool("open_pattern", {"path": str(missing)})
                assert result.is_error, "Missing file must be reported as an MCP tool error"
                records["missing_file_error"] = result.model_dump(mode="json", exclude_none=True, by_alias=True)
                opened = await session.call_tool("open_project_browser", {})
                assert not opened.is_error, "Project browser should open"
                records["open_project_browser"] = opened.model_dump(mode="json", exclude_none=True, by_alias=True)
                try:
                    result = await session.call_tool("get_controls", {})
                    assert not result.is_error
                    records["get_controls"] = result.model_dump(mode="json", exclude_none=True, by_alias=True)
                    if args.open_pattern:
                        result = await session.call_tool("open_pattern", {"path": str(Path(args.open_pattern).resolve())})
                        assert result.is_error, "An existing project browser must block another import"
                        records["dialog_blocked_error"] = result.model_dump(mode="json", exclude_none=True, by_alias=True)
                finally:
                    result = await session.call_tool("close_project_browser", {})
                    assert not result.is_error, "Project browser should close after verification"
                    records["close_project_browser"] = result.model_dump(mode="json", exclude_none=True, by_alias=True)
    text = json.dumps(records, ensure_ascii=False, indent=2)
    if args.output:
        Path(args.output).write_text(text, encoding="utf-8")
    print(json.dumps({"ok": True, "server": records["server"], "tools": records["tools"],
                      "checks": list(records), "report": args.output}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("--open-pattern")
    parser.add_argument("--capture")
    parser.add_argument("--output")
    parser.add_argument("--check-errors", action="store_true")
    asyncio.run(run(parser.parse_args()))
