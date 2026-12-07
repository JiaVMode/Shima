"""File-level editing of the observed SDS grid layout, with explicit provenance.

These tools use decoded storage coordinates. Preview colors are diagnostic and
do not represent KnitPaint's native palette or the knitting meaning of a code.
"""
from collections import Counter
from pathlib import Path

import shima_files as f

COORDINATES = "Zero-based decoded storage columns/rows, origin at preview top-left; no physical knitting direction is inferred"
PALETTE_NOTE = "Diagnostic code colors, not the native KnitPaint palette or yarn colors"


def _integer(name, value, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{name} must be an integer in {low}..{high}")


def _point(pattern, x, y):
    _integer("x", x, 0, pattern.width - 1)
    _integer("y", y, 0, pattern.height - 1)


def _region(pattern, x, y, width, height):
    _point(pattern, x, y)
    width = pattern.width - x if width is None else width
    height = pattern.height - y if height is None else height
    _integer("width", width, 1, pattern.width - x)
    _integer("height", height, 1, pattern.height - y)
    return x, y, width, height


def _target(output, suffix):
    target = Path(output).resolve()
    if target.suffix.lower() != suffix:
        raise ValueError(f"Output must end in {suffix}")
    if target.exists():
        raise FileExistsError(f"Refusing to overwrite an existing file: {target}")
    if not target.parent.is_dir():
        raise ValueError(f"Output parent directory does not exist: {target.parent}")
    return target


def _rgb(code):
    if code == 0:
        return (0, 0, 0)
    if code == 255:
        return (255, 255, 255)
    return ((code * 73) & 255, (code * 151 + 61) & 255, (code * 199 + 113) & 255)


def _write_edit(pattern, output, before, operation, **details):
    target = _target(output, ".dat")
    encoded = f._encode(pattern)
    with target.open("xb") as stream:
        stream.write(encoded)
    saved = f._load(target)
    if saved.header != pattern.header or saved.pixels != pattern.pixels or saved.compressed != pattern.compressed:
        raise RuntimeError(f"Written DAT failed round-trip verification; retained for diagnosis: {target}")
    return {**f._summary(saved), "operation": operation, "source": str(pattern.path),
            "source_sha256": pattern.source_sha256,
            "changed_cells": sum(a != b for a, b in zip(before, saved.pixels)),
            "header_preserved": True,
            "wrapper_preserved": bool(pattern.wrapper and saved.wrapper and pattern.wrapper[:64] == saved.wrapper[:64]),
            "coordinates": COORDINATES, **details,
            "limitation": "File-level numeric-code edit; no native pen operation, knit correctness or machine validation is implied"}


def get_pattern_code(path, x, y):
    pattern = f._load(path)
    _point(pattern, x, y)
    code = pattern.pixels[y * pattern.width + x]
    return {"path": str(pattern.path), "x": x, "y": y, "code": code,
            "width": pattern.width, "height": pattern.height,
            "diagnostic_rgb": list(_rgb(code)), "palette_note": PALETTE_NOTE,
            "source_sha256": pattern.source_sha256, "coordinates": COORDINATES}


def render_pattern_preview(path, output, scale=1, max_dimension=2048,
                           x=0, y=0, width=None, height=None, show_grid=False):
    from PIL import Image, ImageDraw, PngImagePlugin
    pattern = f._load(path)
    x, y, width, height = _region(pattern, x, y, width, height)
    _integer("scale", scale, 1, 32)
    _integer("max_dimension", max_dimension, 32, 4096)
    if type(show_grid) is not bool:
        raise ValueError("show_grid must be a boolean")
    target = _target(output, ".png")
    raw = b"".join(pattern.pixels[row * pattern.width + x:row * pattern.width + x + width]
                   for row in range(y, y + height))
    image = Image.frombytes("P", (width, height), raw)
    image.putpalette([channel for code in range(256) for channel in _rgb(code)])
    fit = min(1.0, max_dimension / (width * scale), max_dimension / (height * scale))
    size = (max(1, int(width * scale * fit)), max(1, int(height * scale * fit)))
    if show_grid and (scale < 4 or fit != 1):
        raise ValueError("Grid preview requires scale >= 4 and a crop fitting max_dimension without downscaling")
    image = image.resize(size, Image.Resampling.NEAREST).convert("RGB")
    if show_grid:
        draw = ImageDraw.Draw(image)
        for column in range(0, size[0], scale):
            draw.line((column, 0, column, size[1] - 1), fill=(110, 110, 110))
        for row in range(0, size[1], scale):
            draw.line((0, row, size[0] - 1, row), fill=(110, 110, 110))
    metadata = PngImagePlugin.PngInfo()
    metadata.add_text("Palette", PALETTE_NOTE)
    metadata.add_text("Coordinates", COORDINATES)
    metadata.add_text("SourceSHA256", pattern.source_sha256)
    with target.open("xb") as stream:
        image.save(stream, format="PNG", pnginfo=metadata)
    histogram = Counter(raw)
    return {"path": str(target), "source": str(pattern.path), "source_sha256": pattern.source_sha256,
            "width": size[0], "height": size[1], "region": {"x": x, "y": y, "width": width, "height": height},
            "requested_scale": scale, "downsampled": fit < 1, "grid_drawn": show_grid,
            "palette": [{"code": code, "rgb": list(_rgb(code)), "cells": count} for code, count in sorted(histogram.items())],
            "palette_note": PALETTE_NOTE, "coordinates": COORDINATES,
            "note": "Nearest-neighbor diagnostic preview; downsampling can hide small details. Crop and enlarge for exact cell inspection."}


def draw_pattern_line(source, output, x1, y1, x2, y2, code, thickness=1):
    pattern = f._load(source)
    _point(pattern, x1, y1)
    _point(pattern, x2, y2)
    _integer("code", code, 0, 255)
    _integer("thickness", thickness, 1, 31)
    if thickness % 2 == 0:
        raise ValueError("thickness must be odd so the square brush has a defined center")
    _target(output, ".dat")
    before = bytes(pattern.pixels)
    # Canonical direction makes tie-breaking invariant when endpoints reverse.
    (x, y), (end_x, end_y) = sorted(((x1, y1), (x2, y2)))
    dx, dy = abs(end_x - x), -abs(end_y - y)
    sx, sy = 1 if x < end_x else -1, 1 if y < end_y else -1
    error, radius = dx + dy, thickness // 2
    while True:
        left, right = max(0, x - radius), min(pattern.width, x + radius + 1)
        for row in range(max(0, y - radius), min(pattern.height, y + radius + 1)):
            start = row * pattern.width + left
            pattern.pixels[start:start + right - left] = bytes((code,)) * (right - left)
        if x == end_x and y == end_y:
            break
        doubled = 2 * error
        if doubled >= dy:
            error += dy
            x += sx
        if doubled <= dx:
            error += dx
            y += sy
    return _write_edit(pattern, output, before, "draw_line",
                       line={"x1": x1, "y1": y1, "x2": x2, "y2": y2, "code": code, "thickness": thickness},
                       brush="Centered square brush; cells outside the grid are clipped; both endpoints are included")


def mirror_pattern(source, output, axis="horizontal", x=0, y=0, width=None, height=None):
    pattern = f._load(source)
    x, y, width, height = _region(pattern, x, y, width, height)
    if axis not in {"horizontal", "vertical", "both"}:
        raise ValueError("axis must be horizontal (left/right), vertical (top/bottom), or both")
    _target(output, ".dat")
    before = bytes(pattern.pixels)
    rows = [before[row * pattern.width + x:row * pattern.width + x + width] for row in range(y, y + height)]
    if axis in {"vertical", "both"}:
        rows.reverse()
    for index, row in enumerate(rows):
        start = (y + index) * pattern.width + x
        pattern.pixels[start:start + width] = row[::-1] if axis in {"horizontal", "both"} else row
    return _write_edit(pattern, output, before, "mirror", axis=axis,
                       region={"x": x, "y": y, "width": width, "height": height})


def copy_pattern_region(source, output, source_x, source_y, width, height,
                        target_x, target_y, target_pattern="", transparent_code=None):
    origin = f._load(source)
    source_x, source_y, width, height = _region(origin, source_x, source_y, width, height)
    destination = f._load(target_pattern) if target_pattern else origin
    _region(destination, target_x, target_y, width, height)
    if transparent_code is not None:
        _integer("transparent_code", transparent_code, 0, 255)
    _target(output, ".dat")
    before = bytes(destination.pixels)
    # Snapshot every source row first, including when source and target overlap.
    rows = [bytes(origin.pixels[row * origin.width + source_x:row * origin.width + source_x + width])
            for row in range(source_y, source_y + height)]
    for index, row in enumerate(rows):
        start = (target_y + index) * destination.width + target_x
        if transparent_code is None:
            destination.pixels[start:start + width] = row
        else:
            destination.pixels[start:start + width] = bytes(
                before[start + column] if code == transparent_code else code for column, code in enumerate(row))
    return _write_edit(destination, output, before, "copy_region",
                       copied_from=str(origin.path), copied_from_sha256=origin.source_sha256,
                       source_region={"x": source_x, "y": source_y, "width": width, "height": height},
                       target_origin={"x": target_x, "y": target_y}, transparent_code=transparent_code)


def compare_patterns(left, right, max_examples=20):
    _integer("max_examples", max_examples, 0, 100)
    first, second = f._load(left), f._load(right)
    result = {"left": str(first.path), "right": str(second.path),
              "left_sha256": first.source_sha256, "right_sha256": second.source_sha256,
              "left_size": {"width": first.width, "height": first.height},
              "right_size": {"width": second.width, "height": second.height},
              "header_equal": first.header == second.header, "coordinates": COORDINATES}
    if (first.width, first.height) != (second.width, second.height):
        return {**result, "comparable": False, "same_pixels": False, "changed_cells": None,
                "reason": "Different grid dimensions; no implicit alignment or resampling is performed"}
    count, examples, transitions = 0, [], Counter()
    min_x, max_x, min_y, max_y = first.width, -1, first.height, -1
    for index, (a, b) in enumerate(zip(first.pixels, second.pixels)):
        if a == b:
            continue
        y, x = divmod(index, first.width)
        count += 1
        min_x, max_x, min_y, max_y = min(min_x, x), max(max_x, x), min(min_y, y), max(max_y, y)
        transitions[(a, b)] += 1
        if len(examples) < max_examples:
            examples.append({"x": x, "y": y, "before": a, "after": b})
    bounds = {"x": min_x, "y": min_y, "width": max_x - min_x + 1, "height": max_y - min_y + 1} if count else None
    return {**result, "comparable": True, "same_pixels": count == 0, "changed_cells": count,
            "changed_bounds": bounds, "examples": examples, "examples_truncated": count > len(examples),
            "code_transitions": [{"before": a, "after": b, "cells": n} for (a, b), n in transitions.most_common(64)],
            "transition_types": len(transitions), "transitions_truncated": len(transitions) > 64}
