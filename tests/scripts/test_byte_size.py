"""byte_size.human_size: the unit steps at each power of 1024."""

import os
import pathlib
import sys
import tempfile
import unittest

from stubs import SCRIPT_LIB_DIR

sys.path.insert(0, str(pathlib.Path(os.environ.get("WORKTREE_LIB") or SCRIPT_LIB_DIR)))

import byte_size


class HumanSizeTest(unittest.TestCase):
    def test_each_unit_starts_at_its_power_of_1024(self):
        cases = {
            0: "0 B",
            1023: "1023 B",
            1024: "1.0 KiB",
            1024**2: "1.0 MiB",
            1024**3: "1.0 GiB",
            1024**4: "1.0 TiB",
            None: "size unknown",
        }
        for size, expected in cases.items():
            with self.subTest(size):
                self.assertEqual(byte_size.human_size(size), expected)


class FolderBytesTest(unittest.TestCase):
    def test_a_folder_with_a_file_counts_whole_kilobytes(self):
        with tempfile.TemporaryDirectory() as scratch:
            (pathlib.Path(scratch) / "data.bin").write_bytes(b"x" * 20000)

            size = byte_size.folder_bytes(scratch)

        self.assertGreaterEqual(size, 20000)
        self.assertEqual(size % 1024, 0)

    def test_a_missing_folder_is_none(self):
        with tempfile.TemporaryDirectory() as scratch:
            missing = pathlib.Path(scratch) / "gone"

            self.assertIsNone(byte_size.folder_bytes(missing))


if __name__ == "__main__":
    unittest.main()
