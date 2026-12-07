"""Container and file-copy behavior, including real compressed sample patterns."""
import json
import os
from pathlib import Path
import struct
import tempfile
import unittest

import shima_files as files


class PatternTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        header = bytearray((i % 256 for i in range(files.HEADER_BYTES)))
        struct.pack_into("<4H", header, 0, 10, 20, 13, 22)
        struct.pack_into("<H", header, 8, 1000)
        struct.pack_into("<H", header, 16, 1000)
        self.header = bytes(header)
        self.source = self.root / "fixture.DAT"
        self.pixels = bytearray([0, 0, 0, 0, 0, 1, 2, 0, 0, 0, 0, 0])
        self.pattern = files._Pattern(self.source, self.header, self.pixels, 4, 3,
                                      (10, 20, 13, 22), False, "")
        self.source.write_bytes(files._encode(self.pattern))

    def tearDown(self):
        self.temp.cleanup()

    def test_summary_bounds_and_histogram(self):
        result = files.read_pattern(self.source)
        self.assertEqual(result["width"], 4)
        self.assertEqual(result["height"], 3)
        self.assertEqual(result["header_bounds"], {"min_x": 10, "min_y": 20, "max_x": 13, "max_y": 22})
        self.assertEqual(result["code_histogram"], {"0": 10, "1": 1, "2": 1})
        self.assertEqual(result["nonzero_bounds"], {"x": 1, "y": 1, "width": 2, "height": 1})

    def test_edit_preserves_all_header_bytes_and_other_cells(self):
        original = self.source.read_bytes()
        target = self.root / "edited.DAT"
        result = files.edit_pattern_rectangle(self.source, target, 1, 1, 2, 2, 255)
        actual = files._load(target)
        self.assertEqual(actual.header, self.header)
        self.assertEqual(actual.pixels, bytearray([0, 0, 0, 0, 0, 255, 255, 0, 0, 255, 255, 0]))
        self.assertEqual(result["changed_cells"], 4)
        self.assertEqual(result["previous_codes"], {"0": 2, "1": 1, "2": 1})
        self.assertEqual(self.source.read_bytes(), original)
        with self.assertRaises(FileExistsError):
            files.edit_pattern_rectangle(self.source, target, 0, 0, 1, 1, 3)
        with self.assertRaises(FileExistsError):
            files.edit_pattern_rectangle(self.source, self.source, 0, 0, 1, 1, 3)

    def test_invalid_rectangles_leave_no_file(self):
        for rect in [(-1, 0, 1, 1, 3), (3, 0, 2, 1, 3), (0, 0, 0, 1, 3),
                     (0, 0, 1, 1, 256), (True, 0, 1, 1, 2), (0, 0, 1.0, 1, 2)]:
            with self.subTest(rect=rect), self.assertRaises(ValueError):
                files.edit_pattern_rectangle(self.source, self.root / "bad.DAT", *rect)
        self.assertFalse((self.root / "bad.DAT").exists())

    def test_lzss_literals_and_size_guard(self):
        raw = self.source.read_bytes()
        wrapped = bytearray(68)
        wrapped[:len(files.LZSS_MAGIC)] = files.LZSS_MAGIC
        struct.pack_into("<I", wrapped, 64, len(raw))
        for offset in range(0, len(raw), 8):
            wrapped.append(255)
            wrapped.extend(raw[offset:offset + 8])
        compressed = self.root / "literal.DAT"
        compressed.write_bytes(wrapped)
        decoded = files._load(compressed)
        self.assertTrue(decoded.compressed)
        self.assertEqual(decoded.pixels, self.pixels)
        struct.pack_into("<I", wrapped, 64, files.MAX_FILE_BYTES + 1)
        compressed.write_bytes(wrapped)
        with self.assertRaisesRegex(ValueError, "bounds"):
            files.read_pattern(compressed)

    def test_rejects_malformed_streams(self):
        variants = [self.header + bytes([1, 13]), self.header + bytes([1, 11]),
                    self.header + bytes([1, 12, 2]), b"unknown" + bytes(1600),
                    files.LZSS_MAGIC + bytes(10)]
        for index, data in enumerate(variants):
            path = self.root / f"bad-{index}.DAT"
            path.write_bytes(data)
            with self.subTest(index=index), self.assertRaises(ValueError):
                files.read_pattern(path)

    def test_long_runs_split_without_changing_pixels(self):
        header = bytearray(self.header)
        struct.pack_into("<4H", header, 0, 0, 0, 1023, 1)
        pattern = files._Pattern(self.source, bytes(header), bytearray([7] * 2048), 1024, 2, (0, 0, 1023, 1), False, "")
        target = self.root / "long.DAT"
        target.write_bytes(files._encode(pattern))
        self.assertEqual(files._load(target).pixels, pattern.pixels)
        raw = target.read_bytes()
        cursor = 0
        for position in range(1536, len(raw), 2):
            count = raw[position + 1]
            self.assertEqual(cursor // pattern.width, (cursor + count - 1) // pattern.width)
            cursor += count

    def test_real_compressed_samples_round_trip(self):
        sample_dir = os.environ.get("SHIMA_TEST_SAMPLE_DIR")
        paths = sorted(Path(sample_dir).glob("*.DAT")) if sample_dir else []
        if not paths:
            self.skipTest("Local real sample project is unavailable")
        for sample in paths:
            with self.subTest(sample=sample.name):
                before = files._load(sample)
                output = self.root / sample.name
                output.write_bytes(files._encode(before))
                after = files._load(output)
                self.assertTrue(before.compressed)
                self.assertTrue(after.compressed)
                self.assertEqual(after.wrapper[:64], before.wrapper[:64])
                raw, wrapped = files._decompress(output.read_bytes())
                self.assertTrue(wrapped)
                self.assertEqual(struct.unpack_from("<I", after.wrapper, 64)[0], len(raw))
                native_raw, _ = files._decompress(sample.read_bytes())
                self.assertEqual(raw, native_raw)
                self.assertEqual(after.header, before.header)
                self.assertEqual(after.pixels, before.pixels)
                cursor = 0
                for position in range(1536, len(raw), 2):
                    count = raw[position + 1]
                    self.assertEqual(cursor // before.width, (cursor + count - 1) // before.width)
                    cursor += count

    def test_literal_wrapper_preserves_metadata_and_updates_decoded_size(self):
        wrapper = bytearray(68)
        wrapper[:len(files.LZSS_MAGIC)] = files.LZSS_MAGIC
        wrapper[24:32] = b"metadata"
        struct.pack_into("<I", wrapper, 64, 9999)
        for length in (1536, 1537, 1543, 1544, 1550):
            raw = bytes((index % 256 for index in range(length)))
            result = files._wrap_lzss_literals(raw, bytes(wrapper))
            decoded, compressed = files._decompress(result)
            self.assertTrue(compressed)
            self.assertEqual(decoded, raw)
            self.assertEqual(result[:64], bytes(wrapper[:64]))
            self.assertEqual(struct.unpack_from("<I", result, 64)[0], len(raw))

    def test_edit_of_compressed_source_retains_wrapper(self):
        wrapper = bytearray(68)
        wrapper[:len(files.LZSS_MAGIC)] = files.LZSS_MAGIC
        compressed_source = self.root / "compressed.DAT"
        compressed_source.write_bytes(files._wrap_lzss_literals(self.source.read_bytes(), bytes(wrapper)))
        target = self.root / "compressed-edit.DAT"
        result = files.edit_pattern_rectangle(compressed_source, target, 0, 0, 2, 2, 3)
        self.assertTrue(result["compressed"])
        self.assertTrue(result["wrapper_preserved"])
        self.assertEqual(target.read_bytes()[:64], compressed_source.read_bytes()[:64])
        self.assertEqual(files._load(target).header, self.header)


class ProjectTests(unittest.TestCase):
    def test_clone_preserves_hidden_names_empty_dirs_and_hashes(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "source"
            (source / "empty").mkdir(parents=True)
            (source / ".hidden").write_bytes(b"hidden data")
            (source / "folderdt.grp").write_bytes(b"group marker")
            (source / "sample.flg").write_bytes(b"unknown machine metadata")
            result = files.clone_project(source, root / "copy")
            manifest = json.loads(Path(result["manifest"]).read_text(encoding="utf-8"))
            self.assertTrue(result["verified"])
            self.assertTrue((root / "copy" / "empty").is_dir())
            self.assertEqual((root / "copy" / ".hidden").read_bytes(), b"hidden data")
            self.assertEqual(manifest["files"][".hidden"]["sha256"], files._sha(source / ".hidden"))
            inspection = files.inspect_project(source)
            self.assertIsNone(inspection["machine"])
            self.assertEqual(inspection["project_markers"], ["folderdt.grp", "sample.flg"])
            with self.assertRaises(FileExistsError):
                files.clone_project(source, root / "copy")
            with self.assertRaises(ValueError):
                files.clone_project(source, source / "nested")

    def test_project_does_not_claim_unknown_dat_is_supported(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp)
            (source / "unknown.DAT").write_bytes(b"unknown")
            result = files.inspect_project(source)
            self.assertFalse(result["top_level_patterns"][0]["supported"])
            self.assertIn("error", result["top_level_patterns"][0])


if __name__ == "__main__":
    unittest.main(verbosity=2)
