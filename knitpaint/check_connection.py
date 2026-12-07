"""Read-only MCP handshake, tool discovery and KnitPaint desktop probe.

With --config, launch exactly the named server registered in a Codex TOML file.
This script does not focus, launch, edit or save the native application.
"""
import argparse
import asyncio
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import tomllib

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def check(config=None, name="shima-knitpaint"):
    if config:
        parsed = tomllib.loads(Path(config).read_text(encoding="utf-8-sig"))
        entry = parsed.get("mcp_servers", {}).get(name)
        if entry is None:
            raise ValueError(f"MCP server is not registered: {name}")
        if entry.get("enabled") is False:
            raise ValueError(f"MCP server is disabled: {name}")
        if "url" in entry:
            raise ValueError("This local desktop probe expects a stdio MCP server")
        params = StdioServerParameters(command=entry["command"], args=entry.get("args", []),
                                       env=entry.get("env"), cwd=entry.get("cwd"))
    else:
        params = StdioServerParameters(command=sys.executable,
            args=[str(Path(__file__).resolve().with_name("shima_server.py"))], env={"PYTHONUTF8": "1"})
    async with stdio_client(params) as (reader, writer):
        async with ClientSession(reader, writer) as session:
            info = await asyncio.wait_for(session.initialize(), 30)
            listed = (await asyncio.wait_for(session.list_tools(), 30)).tools
            names = sorted(tool.name for tool in listed)
            required = {"get_status", "open_project", "save_project_as", "compile_project", "run_knit_check",
                        "clone_project", "read_pattern", "edit_pattern_rectangle", "get_viewer_state"}
            if not required.issubset(names):
                raise RuntimeError(f"Missing workflow tools: {sorted(required - set(names))}")
            status = await asyncio.wait_for(session.call_tool("get_status", {}), 30)
            if status.is_error:
                raise RuntimeError("get_status failed: " + " ".join(c.text for c in status.content if c.type == "text"))
            data = status.structured_content
            if not isinstance(data, dict):
                raise RuntimeError("get_status did not return a structured object")
            return {"ok": True, "checked_utc": datetime.now(timezone.utc).isoformat(),
                    "server": info.server_info.model_dump(mode="json"), "configured_name": name,
                    "config": str(Path(config).resolve()) if config else None,
                    "tool_count": len(names), "tools": names,
                    "all_tools_have_output_schema": all(t.output_schema is not None for t in listed),
                    "native_application_running": data.get("running"),
                    "desktop_accessible": data.get("desktop_accessible"),
                    "native_window_classes": sorted({w["class"] for w in data.get("windows", [])}),
                    "gui_mutations": False,
                    "note": "Read-only connection check; client UI reload and native workflow acceptance are separate"}


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path)
    parser.add_argument("--name", default="shima-knitpaint")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        report = asyncio.run(check(args.config, args.name))
    except Exception as exc:
        report = {"ok": False, "error": str(exc)}
    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("x", encoding="utf-8") as stream:
            stream.write(rendered + "\n")
    print(rendered)
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
