"""Offline project copying and the bounded DAT layout supported by this bridge.

The DAT decoder supports the observed bounded SDS grid layout. Encoding preserves
the decoded 1536-byte header and retains the SDS LZSS wrapper of compressed
sources using literal-only blocks. Storage rows have no inferred knitting direction.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import struct
from uuid import uuid4

MAX_FILE_BYTES = 64 * 1024 * 1024
MAX_PIXELS = 32 * 1024 * 1024
HEADER_BYTES = 1536
LZSS_MAGIC = b"SDS LZSS COMPRESS"


def _file(path: str | Path) -> Path:
    value = Path(path).resolve(strict=True)
    if not value.is_file():
        raise ValueError(f"Expected a file: {value}")
    if value.stat().st_size > MAX_FILE_BYTES:
        raise ValueError(f"File exceeds the {MAX_FILE_BYTES}-byte limit: {value}")
    return value


def _directory(path: str | Path) -> Path:
    value = Path(path).resolve(strict=True)
    if not value.is_dir():
        raise ValueError(f"Expected a directory: {value}")
    return value


def _sha(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _is_link(path: Path) -> bool:
    info = path.lstat()
    return path.is_symlink() or bool(getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def _inventory(root: Path) -> tuple[list[Path], list[Path]]:
    files, directories = [], []
    for current, child_dirs, child_files in os.walk(root, followlinks=False):
        for name in child_dirs:
            entry = Path(current) / name
            if _is_link(entry):
                raise ValueError(f"Project contains a symbolic link or reparse directory: {entry}")
            directories.append(entry)
        for name in child_files:
            entry = Path(current) / name
            if _is_link(entry) or not entry.is_file():
                raise ValueError(f"Project contains a link or unsupported file type: {entry}")
            files.append(entry)
    return sorted(files), sorted(directories)


def _decompress(data: bytes) -> tuple[bytes, bool]:
    if not data.startswith(LZSS_MAGIC):
        return data, False
    if len(data) < 68:
        raise ValueError("Truncated SDS LZSS wrapper")
    expected = struct.unpack_from("<I", data, 64)[0]
    if expected < HEADER_BYTES or expected > MAX_FILE_BYTES:
        raise ValueError("SDS LZSS declared size is outside supported bounds")
    ring, output = bytearray(4096), bytearray()
    cursor, position = 4078, 68
    while position < len(data):
        flags = data[position]
        position += 1
        for bit in range(8):
            if position >= len(data):
                break
            if flags & (1 << bit):
                values = (data[position],)
                position += 1
                for value in values:
                    output.append(value)
                    ring[cursor] = value
                    cursor = (cursor + 1) & 4095
            else:
                if position + 1 >= len(data):
                    raise ValueError("Truncated SDS LZSS back-reference")
                low, high = data[position:position + 2]
                position += 2
                source = low | ((high & 240) << 4)
                length = (high & 15) + 3
                for offset in range(length):
                    value = ring[(source + offset) & 4095]
                    output.append(value)
                    ring[cursor] = value
                    cursor = (cursor + 1) & 4095
            if len(output) > expected:
                raise ValueError("SDS LZSS output exceeds its declared size")
    if len(output) != expected:
        raise ValueError(f"SDS LZSS size mismatch: expected {expected}, decoded {len(output)}")
    return bytes(output), True


@dataclass
class _Pattern:
    path: Path
    header: bytes
    pixels: bytearray
    width: int
    height: int
    bounds: tuple[int, int, int, int]
    compressed: bool
    source_sha256: str
    wrapper: bytes | None = None


def _load(path: str | Path) -> _Pattern:
    path = _file(path)
    if path.suffix.casefold() != ".dat":
        raise ValueError("Only .DAT pattern files are supported")
    with path.open("rb") as stream:
        original = stream.read(MAX_FILE_BYTES + 1)
    if len(original) > MAX_FILE_BYTES:
        raise ValueError("File grew beyond the supported size limit while reading")
    data, compressed = _decompress(original)
    if len(data) < HEADER_BYTES or len(data) % 2:
        raise ValueError("Truncated or odd-length decoded DAT")
    if struct.unpack_from("<H", data, 8)[0] != 1000 or struct.unpack_from("<H", data, 16)[0] != 1000:
        raise ValueError("Unknown DAT header; only the observed SDS grid layout is supported")
    min_x, min_y, max_x, max_y = struct.unpack_from("<4H", data)
    width, height = max_x - min_x + 1, max_y - min_y + 1
    if not (0 < width <= 32768 and 0 < height <= 32768 and width * height <= MAX_PIXELS):
        raise ValueError("DAT grid dimensions are outside supported bounds")
    pixels = bytearray(width * height)
    cursor = 0
    for position in range(HEADER_BYTES, len(data), 2):
        code, count = data[position:position + 2]
        if cursor + count > len(pixels):
            raise ValueError("DAT RLE exceeds the declared grid size")
        pixels[cursor:cursor + count] = bytes((code,)) * count
        cursor += count
    if cursor != len(pixels):
        raise ValueError(f"DAT RLE size mismatch: expected {len(pixels)}, decoded {cursor}")
    return _Pattern(path, data[:HEADER_BYTES], pixels, width, height,
                    (min_x, min_y, max_x, max_y), compressed,
                    hashlib.sha256(original).hexdigest(), original[:68] if compressed else None)


def _wrap_lzss_literals(data: bytes, wrapper: bytes) -> bytes:
    """Retain the source's 68-byte wrapper and encode standard LZSS literals.

    A set flag bit means a literal, so 0xff precedes each block of up to eight
    bytes. The final block can have fewer bytes; the declared decoded size and
    payload end delimit it. This avoids guessing dictionary-match choices.
    """
    if len(wrapper) != 68 or not wrapper.startswith(LZSS_MAGIC):
        raise ValueError("Cannot preserve an invalid SDS LZSS wrapper")
    if len(data) > MAX_FILE_BYTES or len(data) + (len(data) + 7) // 8 + 68 > MAX_FILE_BYTES:
        raise ValueError("Literal-encoded SDS DAT would exceed the supported file-size limit")
    encoded = bytearray(wrapper)
    struct.pack_into("<I", encoded, 64, len(data))
    for offset in range(0, len(data), 8):
        encoded.append(255)
        encoded.extend(data[offset:offset + 8])
    return bytes(encoded)


def _encode(pattern: _Pattern) -> bytes:
    encoded = bytearray(pattern.header)
    pixels = pattern.pixels
    start = 0
    while start < len(pixels):
        code = pixels[start]
        end = start + 1
        # All native sample streams end each row's run at the row boundary.
        # A flat-pixel round trip alone would not establish native acceptance.
        row_end = min(len(pixels), (start // pattern.width + 1) * pattern.width)
        while end < row_end and pixels[end] == code and end - start < 255:
            end += 1
        encoded.extend((code, end - start))
        start = end
    if len(encoded) > MAX_FILE_BYTES:
        raise ValueError("Encoded DAT would exceed the supported file-size limit")
    if pattern.compressed:
        if pattern.wrapper is None:
            raise ValueError("Compressed pattern is missing its original SDS wrapper")
        return _wrap_lzss_literals(bytes(encoded), pattern.wrapper)
    return bytes(encoded)


def _summary(pattern: _Pattern) -> dict:
    histogram = Counter(pattern.pixels)
    bounds = None
    left, right, first_row, last_row = pattern.width, -1, pattern.height, -1
    for index, code in enumerate(pattern.pixels):
        if code:
            row, column = divmod(index, pattern.width)
            left, right = min(left, column), max(right, column)
            first_row, last_row = min(first_row, row), max(last_row, row)
    if right >= 0:
        bounds = {"x": left, "y": first_row, "width": right - left + 1, "height": last_row - first_row + 1}
    return {"path": str(pattern.path), "format": "observed-sds-grid-rle", "width": pattern.width,
            "height": pattern.height, "pixel_count": len(pattern.pixels),
            "compressed": pattern.compressed, "header_bytes": HEADER_BYTES,
            "header_bounds": dict(zip(("min_x", "min_y", "max_x", "max_y"), pattern.bounds)),
            "code_histogram": {str(code): histogram[code] for code in sorted(histogram)},
            "nonzero_bounds": bounds, "sha256": pattern.source_sha256,
            "pixels_sha256": hashlib.sha256(pattern.pixels).hexdigest(),
            "coordinates": "Zero-based row-major decoded storage order; physical knitting direction is not inferred"}


def read_pattern(path: str | Path) -> dict:
    """Summarize a supported DAT without returning potentially millions of pixels."""
    return _summary(_load(path))


def edit_pattern_rectangle(source: str | Path, output: str | Path, x: int, y: int,
                           width: int, height: int, code: int) -> dict:
    """Write a new DAT with one rectangle changed, preserving the decoded header.

    x/y index storage columns/rows from zero, not a physical needle/course origin.
    This validates the container, not the knitting meaning of a numeric code.
    """
    values = {"x": x, "y": y, "width": width, "height": height, "code": code}
    if any(type(value) is not int for value in values.values()):
        raise ValueError("Rectangle coordinates, dimensions and code must be integers")
    if x < 0 or y < 0 or width <= 0 or height <= 0 or not 0 <= code <= 255:
        raise ValueError("Invalid rectangle or numeric code (supported code range is 0..255)")
    pattern = _load(source)
    if x + width > pattern.width or y + height > pattern.height:
        raise ValueError("Rectangle extends beyond the DAT grid")
    target = Path(output).resolve()
    if target.suffix.casefold() != ".dat":
        raise ValueError("Output must end in .DAT")
    if target.exists():
        raise FileExistsError(f"Refusing to overwrite an existing file: {target}")
    if not target.parent.is_dir():
        raise ValueError(f"Output parent directory does not exist: {target.parent}")
    previous = Counter()
    for row in range(y, y + height):
        start = row * pattern.width + x
        previous.update(pattern.pixels[start:start + width])
        pattern.pixels[start:start + width] = bytes((code,)) * width
    encoded = _encode(pattern)
    with target.open("xb") as stream:
        stream.write(encoded)
    saved = _load(target)
    if saved.header != pattern.header or saved.pixels != pattern.pixels:
        raise RuntimeError(f"Written DAT did not round-trip correctly: {target}")
    result = _summary(saved)
    result.update({"source": str(pattern.path), "source_sha256": pattern.source_sha256,
                   "rectangle": values, "previous_codes": {str(key): value for key, value in sorted(previous.items())},
                   "changed_cells": width * height - previous.get(code, 0),
                   "header_preserved": True,
                   "wrapper_preserved": bool(pattern.wrapper and saved.wrapper and pattern.wrapper[:64] == saved.wrapper[:64]),
                   "encoding": "SDS LZSS literal blocks over preserved-header RLE" if saved.compressed else "uncompressed SDS grid RLE",
                   "limitation": "Numeric-code edit only; no knit simulation or machine validation is implied"})
    return result


def inspect_project(directory: str | Path) -> dict:
    """Inventory complete files and summarize supported top-level DAT patterns.

    Machine identity is deliberately unknown: filenames and extensions alone do
    not establish it, and this utility does not decode FLG or compiled programs.
    """
    root = _directory(directory)
    files, directories = _inventory(root)
    groups = defaultdict(list)
    patterns = []
    for path in files:
        relative = path.relative_to(root).as_posix()
        groups[path.suffix.upper() or "<no-extension>"].append(relative)
        if path.parent == root and path.suffix.casefold() == ".dat":
            try:
                patterns.append({"relative_path": relative, "supported": True, **read_pattern(path)})
            except (OSError, ValueError) as exc:
                patterns.append({"relative_path": relative, "supported": False, "error": str(exc)})
    return {"directory": str(root), "file_count": len(files), "directory_count": len(directories),
            "total_bytes": sum(path.stat().st_size for path in files),
            "files_by_extension": dict(sorted(groups.items())), "top_level_patterns": patterns,
            "project_markers": [p.name for p in files if p.parent == root and (p.name.casefold() == "folderdt.grp" or p.suffix.casefold() == ".flg")],
            "machine": None, "machine_metadata_status": "unknown; FLG/program metadata not decoded",
            "metadata_candidates": [p.relative_to(root).as_posix() for p in files if p.suffix.casefold() in (".flg", ".000", ".999")],
            "limitations": ["Only top-level DAT files are decoded", "No project semantics or machine compatibility are inferred"]}


def clone_project(source: str | Path, destination: str | Path) -> dict:
    """Copy every regular file and directory to a new path and verify file hashes.

    Hidden files are included. Reparse points are rejected. ACLs, alternate data
    streams and an application-consistent snapshot of an actively edited project
    are not promised. A failed copy is retained for diagnosis, never deleted.
    """
    origin = _directory(source)
    target = Path(destination).resolve()
    if origin.parent == origin:
        raise ValueError("A filesystem root cannot be cloned as a project")
    if target.exists():
        raise FileExistsError(f"Refusing to overwrite existing destination: {target}")
    if target == origin or origin in target.parents:
        raise ValueError("Destination cannot be inside the source project")
    if not target.parent.is_dir():
        raise ValueError(f"Destination parent does not exist: {target.parent}")
    files, directories = _inventory(origin)
    before = {p.relative_to(origin).as_posix(): {"bytes": p.stat().st_size, "sha256": _sha(p)} for p in files}
    shutil.copytree(origin, target, copy_function=shutil.copy2)
    copied, copied_dirs = _inventory(target)
    after = {p.relative_to(target).as_posix(): {"bytes": p.stat().st_size, "sha256": _sha(p)} for p in copied}
    current_files, current_dirs = _inventory(origin)
    current = {p.relative_to(origin).as_posix(): {"bytes": p.stat().st_size, "sha256": _sha(p)} for p in current_files}
    dir_names = {p.relative_to(origin).as_posix() for p in directories}
    if before != after or before != current or dir_names != {p.relative_to(target).as_posix() for p in copied_dirs} or dir_names != {p.relative_to(origin).as_posix() for p in current_dirs}:
        raise RuntimeError(f"Project changed during copy or verification failed; partial copy retained at {target}")
    manifest = {"source": str(origin), "destination": str(target), "verified": True,
                "file_count": len(files), "directory_count": len(directories),
                "total_bytes": sum(item["bytes"] for item in before.values()),
                "files": before, "directories": sorted(dir_names),
                "limitations": ["Filesystem copy; does not repair internal absolute paths", "ACLs and alternate data streams are not copied", "No application-consistent snapshot guarantee"]}
    manifest_path = target / f".shima-clone-manifest-{uuid4().hex}.json"
    with manifest_path.open("x", encoding="utf-8") as stream:
        json.dump(manifest, stream, ensure_ascii=False, indent=2)
    return {key: value for key, value in manifest.items() if key not in ("files", "directories")} | {"manifest": str(manifest_path)}
