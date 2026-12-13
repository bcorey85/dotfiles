import importlib.util
import pathlib
import unittest

import toolkit_paths

module_spec = importlib.util.spec_from_file_location("numstat", toolkit_paths.LIB_DIR / "numstat.py")
numstat = importlib.util.module_from_spec(module_spec)
module_spec.loader.exec_module(numstat)

NUMSTAT = "12\t3\tsrc/a/one.py\x0030\t0\tsrc/a/two.py\x005\t5\tsrc/b/three.py\x00-\t-\tlogo.png\x007\t0\tlock.json\x00"


class NumstatRowsTest(unittest.TestCase):
    def test_a_plain_row_gives_its_counts_and_path(self):
        self.assertEqual([(12, 3, "src/a/one.py")], list(numstat.numstat_rows("12\t3\tsrc/a/one.py\0")))

    def test_a_binary_row_gives_no_counts(self):
        self.assertEqual([(None, None, "logo.png")], list(numstat.numstat_rows("-\t-\tlogo.png\0")))

    def test_a_rename_row_gives_its_new_path(self):
        text = "2\t1\t\x00src/old.py\x00src/new.py\x003\t0\tplain.py\x00"

        self.assertEqual([(2, 1, "src/new.py"), (3, 0, "plain.py")], list(numstat.numstat_rows(text)))


class AddedLinesByGroupTest(unittest.TestCase):
    def test_added_lines_are_summed_per_group_and_binary_and_skipped_files_count_nowhere(self):
        totals = numstat.added_lines_by_group(
            NUMSTAT, lambda path: str(pathlib.PurePosixPath(path).parent), lambda path: path == "lock.json"
        )

        self.assertEqual({"src/a": 42, "src/b": 5}, totals)

    def test_a_renamed_file_counts_under_its_new_path(self):
        text = "0\t0\t\x00old.py\x00new.py\x002\t1\t\x00src/old/mod.py\x00src/new/mod.py\x003\t0\tplain.py\x00"

        self.assertEqual(
            {"new.py": (0, 0), "src/new/mod.py": (2, 1), "plain.py": (3, 0)}, numstat.changed_lines_by_path(text)
        )

    def test_paths_with_odd_characters_come_back_exactly(self):
        text = (
            '1\t0\ta b => c.py\x002\t0\tq"uote.py\x00'
            "4\t0\tdir/{x => y}/f.py\x005\t0\t\x00old name.py\x00new => name.py\x00"
        )

        self.assertEqual(
            {"a b => c.py": (1, 0), 'q"uote.py': (2, 0), "dir/{x => y}/f.py": (4, 0), "new => name.py": (5, 0)},
            numstat.changed_lines_by_path(text),
        )

    def test_empty_text_gives_no_groups(self):
        self.assertEqual({}, numstat.added_lines_by_group("", lambda path: path))


if __name__ == "__main__":
    unittest.main()
