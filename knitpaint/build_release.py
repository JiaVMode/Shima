"""Build a small source release, excluding user projects and large UI captures."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import zipfile

from shima_api import VERSION

ROOT = Path(__file__).resolve().parent
REQUIRED = (
    "shima_api.py", "shima_bridge.py", "shima_cli.py", "shima_files.py", "shima_editing.py",
    "shima_lock.py", "shima_server.py", "shima_workflows.py", "shima.ps1",
    "requirements.txt", "pyproject.toml", "README.md", "mcp-config.example.json",
    "smoke_mcp.py", "native_acceptance.py", "acceptance-scenario.example.json", "build_release.py",
    "check_connection.py", "codex-mcp.example.toml", "INTEGRATION.md", "EDITING.md", "NOTICE.md", "MANIFEST.in",
)


def build(summary_path: Path, name: str | None = None, final: bool = False, dry_run: bool = False) -> dict:
    summary_path = summary_path.resolve(strict=True)
    if summary_path.stat().st_size > 65536:
        raise ValueError("Release summary must be concise (at most 64 KiB)")
    summary = json.loads(summary_path.read_text(encoding="utf-8-sig"))
    if not isinstance(summary, dict) or summary.get("version") != VERSION:
        raise ValueError(f"Release summary must be an object for version {VERSION}")
    if final and summary.get("release_status") != "verified":
        raise ValueError("A final release requires release_status=verified in the supplied summary")
    release_status = "verified" if final else "candidate"
    suffix = "" if final else "-rc"
    name = name or f"shima-knitpaint-mcp-{VERSION}{suffix}.zip"
    if not re.fullmatch(r"[A-Za-z0-9._-]+\.zip", name):
        raise ValueError("Archive name must be a plain .zip filename")
    destination = ROOT / "dist" / name
    if destination.exists():
        raise FileExistsError(f"Refusing to overwrite an existing archive: {destination}")
    source_paths = [ROOT / name for name in REQUIRED]
    source_paths.extend(sorted(ROOT.glob("test_*.py")))
    absent = [str(path) for path in source_paths if not path.is_file()]
    if absent:
        raise FileNotFoundError(f"Required release source files are missing: {absent}")
    payloads = {path.name: path.read_bytes() for path in source_paths}
    summary = {**summary, "archive_release_status": release_status}
    payloads["validation/release-summary.json"] = json.dumps(summary, ensure_ascii=False, indent=2).encode("utf-8")
    manifest = {
        "name": "shima-knitpaint-mcp", "version": VERSION, "release_status": release_status,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "files": {name: {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
                  for name, data in sorted(payloads.items())},
        "excluded": ["samples", "development", "__pycache__", "probe snapshots", "raw validation captures"],
    }
    payloads["RELEASE-MANIFEST.json"] = json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8")
    result = {"version": VERSION, "release_status": release_status, "archive": str(destination),
              "file_count": len(payloads), "uncompressed_bytes": sum(map(len, payloads.values())),
              "files": sorted(payloads), "dry_run": dry_run}
    if dry_run:
        return result
    destination.parent.mkdir(exist_ok=True)
    prefix = f"shima-knitpaint-mcp-{VERSION}/"
    with zipfile.ZipFile(destination, "x", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, data in sorted(payloads.items()):
            archive.writestr(prefix + name, data)
    with zipfile.ZipFile(destination) as archive:
        if archive.testzip() is not None or len(archive.namelist()) != len(payloads):
            raise RuntimeError(f"Archive verification failed: {destination}")
        for name, data in payloads.items():
            if hashlib.sha256(archive.read(prefix + name)).digest() != hashlib.sha256(data).digest():
                raise RuntimeError(f"Archive content verification failed for {name}")
    result.update({"archive_bytes": destination.stat().st_size,
                   "archive_sha256": hashlib.sha256(destination.read_bytes()).hexdigest(), "verified": True})
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--summary", type=Path, default=ROOT / "validation" / "release-summary.json")
    parser.add_argument("--name")
    parser.add_argument("--final", action="store_true", help="Require finalized evidence and omit the candidate suffix")
    parser.add_argument("--dry-run", action="store_true", help="List archive contents without writing a ZIP")
    args = parser.parse_args()
    print(json.dumps(build(args.summary, args.name, args.final, args.dry_run), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
