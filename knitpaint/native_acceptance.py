"""Run an explicit acceptance scenario against a real local MCP server and UI.

GUI operations are only run when this script is explicitly invoked with a
scenario file. No native operations run as part of unittest discovery.
"""
import asyncio
import datetime
import json
from pathlib import Path
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


def error_detail(exc):
    nested = getattr(exc, "exceptions", None)
    return "; ".join(error_detail(item) for item in nested) if nested else f"{type(exc).__name__}: {exc}"


async def run(scenario_path):
    root = Path(__file__).resolve().parent
    scenario = json.loads(Path(scenario_path).read_text(encoding="utf-8-sig"))
    report = {"scenario": str(scenario_path), "utc": datetime.datetime.now(datetime.timezone.utc).isoformat(), "steps": []}
    passed = True
    try:
        params = StdioServerParameters(command=sys.executable, args=[str(root / "shima_server.py")])
        async with stdio_client(params) as (reader, writer):
            async with ClientSession(reader, writer) as session:
                info = await session.initialize()
                report["server"] = info.server_info.model_dump(mode="json")
                for step in scenario["steps"]:
                    if "when_window_class" in step:
                        current = await session.call_tool("get_status", {})
                        data = current.structured_content or {}
                        if not any(w["class"] == step["when_window_class"] for w in data.get("windows", [])):
                            report["steps"].append({"tool": step["tool"], "is_error": False, "skipped": True, "result": {}})
                            continue
                    result = await asyncio.wait_for(session.call_tool(step["tool"], step.get("arguments", {})), timeout=58)
                    value = result.structured_content
                    if value is None:
                        value = json.loads(next(c.text for c in result.content if c.type == "text")) if not result.is_error else None
                    entry = {"tool": step["tool"], "arguments": step.get("arguments", {}), "is_error": result.is_error,
                             "result": value, "content": [c.model_dump(mode="json") for c in result.content] if result.is_error else []}
                    report["steps"].append(entry)
                    if result.is_error:
                        raise RuntimeError(f"Tool failed: {step['tool']}: {entry['content']}")
                    for key, expected in step.get("expect", {}).items():
                        actual = value
                        for part in key.split("."):
                            actual = actual[part]
                        if actual != expected:
                            raise AssertionError(f"{step['tool']} {key}: expected {expected!r}, got {actual!r}")
    except Exception as exc:
        passed, report["error"] = False, error_detail(exc)
    report["passed"] = passed
    output = Path(scenario["output"])
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"passed": passed, "output": str(output), "error": report.get("error"),
                      "steps": [{"tool": s["tool"], "is_error": s["is_error"],
                                 "state": (s["result"] or {}).get("state") if isinstance((s["result"] or {}).get("state"), str) else None,
                                 "course": (s["result"] or {}).get("course")} for s in report["steps"]]}, ensure_ascii=False, indent=2))
    return passed


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(0 if asyncio.run(run(sys.argv[1])) else 1)
