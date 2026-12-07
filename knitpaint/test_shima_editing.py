"""Editing geometry, container preservation and preview semantics."""
from pathlib import Path
import struct
import tempfile
import unittest

from PIL import Image
import shima_editing as e
import shima_files as f


class EditingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.source = self.fixture("source.DAT", 6, 4, list(range(24)))
        self.original = self.source.read_bytes()

    def tearDown(self):
        self.assertEqual(self.source.read_bytes(), self.original)
        self.temp.cleanup()

    def fixture(self, name, width, height, pixels, marker=23):
        path = self.root / name
        header = bytearray(1536)
        struct.pack_into("<4H", header, 0, 7, 11, 7 + width - 1, 11 + height - 1)
        struct.pack_into("<H", header, 8, 1000)
        struct.pack_into("<H", header, 16, 1000)
        header[123] = marker
        wrapper = bytearray(68)
        wrapper[:len(f.LZSS_MAGIC)] = f.LZSS_MAGIC
        wrapper[40] = marker
        pattern = f._Pattern(path, bytes(header), bytearray(pixels), width, height,
                             (7, 11, 7 + width - 1, 11 + height - 1), True, "", bytes(wrapper))
        path.write_bytes(f._encode(pattern))
        return path

    def assert_container(self, output, base=None):
        first, saved = f._load(base or self.source), f._load(output)
        self.assertEqual(saved.header, first.header)
        self.assertEqual(saved.wrapper[:64], first.wrapper[:64])
        self.assertTrue(saved.compressed)
        return saved

    def test_pick_exact_code_and_reject_invalid_coordinates(self):
        result = e.get_pattern_code(self.source, 3, 2)
        self.assertEqual(result["code"], 15)
        self.assertIn("not the native", result["palette_note"])
        for x, y in ((-1, 0), (6, 0), (0, 4), (True, 0), (1.5, 0)):
            with self.subTest(point=(x, y)), self.assertRaises(ValueError):
                e.get_pattern_code(self.source, x, y)

    def test_preview_crop_pixels_legend_metadata_and_grid(self):
        output = self.root / "crop.png"
        report = e.render_pattern_preview(self.source, output, x=2, y=1, width=2, height=2, scale=4, show_grid=True)
        self.assertEqual((report["width"], report["height"]), (8, 8))
        self.assertEqual([item["code"] for item in report["palette"]], [8, 9, 14, 15])
        with Image.open(output) as image:
            self.assertEqual(image.getpixel((1, 1)), e._rgb(8))
            self.assertEqual(image.getpixel((5, 5)), e._rgb(15))
            self.assertEqual(image.getpixel((4, 1)), (110, 110, 110))
            self.assertIn("not the native", image.info["Palette"])
        with self.assertRaises(FileExistsError):
            e.render_pattern_preview(self.source, output)

    def test_preview_limits_and_invalid_grid_leave_no_file(self):
        big = self.fixture("wide.DAT", 80, 2, [7] * 160)
        report = e.render_pattern_preview(big, self.root / "small.png", max_dimension=32)
        self.assertTrue(report["downsampled"])
        self.assertEqual(report["width"], 32)
        for kwargs in ({"show_grid": True}, {"show_grid": True, "scale": 8, "max_dimension": 32},
                       {"scale": 0}, {"max_dimension": 8192}, {"width": 7}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                e.render_pattern_preview(self.source, self.root / "invalid.png", **kwargs)
            self.assertFalse((self.root / "invalid.png").exists())

    def test_line_includes_endpoints_and_preserves_container(self):
        blank = self.fixture("blank.DAT", 6, 4, [0] * 24)
        output = self.root / "line.DAT"
        report = e.draw_pattern_line(blank, output, 0, 0, 3, 3, 7)
        expected = bytearray(24)
        for index in (0, 7, 14, 21):
            expected[index] = 7
        self.assertEqual(self.assert_container(output, blank).pixels, expected)
        self.assertEqual(report["changed_cells"], 4)

    def test_line_ties_are_invariant_to_reversing_endpoints(self):
        a, b = self.root / "forward.DAT", self.root / "reverse.DAT"
        e.draw_pattern_line(self.source, a, 0, 0, 2, 1, 83)
        e.draw_pattern_line(self.source, b, 2, 1, 0, 0, 83)
        self.assertTrue(e.compare_patterns(a, b)["same_pixels"])

    def test_thick_single_point_clips_brush_at_edges(self):
        blank = self.fixture("blank.DAT", 6, 4, [0] * 24)
        output = self.root / "thick.DAT"
        report = e.draw_pattern_line(blank, output, 0, 0, 0, 0, 9, thickness=3)
        self.assertEqual(report["changed_cells"], 4)
        self.assertEqual([i for i, value in enumerate(f._load(output).pixels) if value], [0, 1, 6, 7])

    def test_mirror_all_axes_and_double_mirror_identity(self):
        rows = [list(range(row * 6, row * 6 + 6)) for row in range(4)]
        for axis in ("horizontal", "vertical", "both"):
            with self.subTest(axis=axis):
                output = self.root / f"{axis}.DAT"
                restored = self.root / f"{axis}-restored.DAT"
                e.mirror_pattern(self.source, output, axis)
                expected_rows = rows[::-1] if axis in {"vertical", "both"} else rows
                expected = [value for row in expected_rows for value in (row[::-1] if axis in {"horizontal", "both"} else row)]
                self.assertEqual(self.assert_container(output).pixels, bytearray(expected))
                e.mirror_pattern(output, restored, axis)
                self.assertTrue(e.compare_patterns(self.source, restored)["same_pixels"])

    def test_region_mirror_leaves_every_other_cell_unchanged(self):
        output = self.root / "region.DAT"
        e.mirror_pattern(self.source, output, x=1, y=1, width=3, height=2)
        expected = bytearray(range(24))
        expected[7:10] = bytes((9, 8, 7))
        expected[13:16] = bytes((15, 14, 13))
        self.assertEqual(self.assert_container(output).pixels, expected)

    def test_overlapping_copy_snapshots_rows_before_editing(self):
        output = self.root / "overlap.DAT"
        e.copy_pattern_region(self.source, output, 0, 0, 5, 3, 1, 1)
        expected = bytearray(range(24))
        original = bytes(expected)
        for row in range(3):
            expected[(row + 1) * 6 + 1:(row + 1) * 6 + 6] = original[row * 6:row * 6 + 5]
        self.assertEqual(self.assert_container(output).pixels, expected)

    def test_cross_pattern_copy_transparency_preserves_target_header(self):
        base = self.fixture("target.DAT", 8, 5, [99] * 40, marker=42)
        base_raw = base.read_bytes()
        output = self.root / "paste.DAT"
        report = e.copy_pattern_region(self.source, output, 0, 0, 3, 1, 2, 3, target_pattern=base, transparent_code=0)
        expected = bytearray([99] * 40)
        expected[27:29] = bytes((1, 2))
        self.assertEqual(self.assert_container(output, base).pixels, expected)
        self.assertEqual(report["changed_cells"], 2)
        self.assertEqual(base.read_bytes(), base_raw)

    def test_compare_bounds_examples_and_header_only_differences(self):
        output = self.root / "changed.DAT"
        e.draw_pattern_line(self.source, output, 1, 2, 3, 2, 77)
        result = e.compare_patterns(self.source, output, max_examples=1)
        self.assertEqual(result["changed_cells"], 3)
        self.assertEqual(result["changed_bounds"], {"x": 1, "y": 2, "width": 3, "height": 1})
        self.assertEqual(result["examples"], [{"x": 1, "y": 2, "before": 13, "after": 77}])
        self.assertTrue(result["examples_truncated"])
        header_only = self.fixture("header.DAT", 6, 4, list(range(24)), marker=66)
        result = e.compare_patterns(self.source, header_only)
        self.assertTrue(result["same_pixels"])
        self.assertFalse(result["header_equal"])
        self.assertIsNone(result["changed_bounds"])
        resized = self.fixture("other-size.DAT", 4, 6, list(range(24)))
        self.assertFalse(e.compare_patterns(self.source, resized)["comparable"])

    def test_invalid_edits_and_overwrite_never_change_inputs(self):
        output = self.root / "bad.DAT"
        calls = [lambda: e.draw_pattern_line(self.source, output, 0, 0, 6, 3, 5),
                 lambda: e.draw_pattern_line(self.source, output, 0, 0, 1, 1, 256),
                 lambda: e.draw_pattern_line(self.source, output, 0, 0, 1, 1, 5, thickness=2),
                 lambda: e.mirror_pattern(self.source, output, axis="diagonal"),
                 lambda: e.mirror_pattern(self.source, output, x=5, width=2),
                 lambda: e.copy_pattern_region(self.source, output, 0, 0, 4, 3, 3, 2),
                 lambda: e.copy_pattern_region(self.source, output, 0, 0, 1, 1, 0, 0, transparent_code=True)]
        for call in calls:
            with self.assertRaises(ValueError):
                call()
            self.assertFalse(output.exists())
        with self.assertRaises(FileExistsError):
            e.mirror_pattern(self.source, self.source)


if __name__ == "__main__":
    unittest.main(verbosity=2)
