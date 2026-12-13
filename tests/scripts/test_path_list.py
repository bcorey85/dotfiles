"""path_list.py: the grammar of a repo-root-relative path-list file and how an entry matches a path."""

import sys
import unittest

import toolkit_paths

sys.path.insert(0, str(toolkit_paths.LIB_DIR))
import path_list


class PathListTests(unittest.TestCase):
    def test_list_entries_skips_blank_and_comment_lines_with_numbers(self):
        text = "# c\n\n  a/b/  \nfile.py\n   # indented comment\n"
        self.assertEqual(path_list.list_entries(text), [(3, "a/b/"), (4, "file.py")])

    def test_entry_error_accepts_literals_and_rejects_the_rest(self):
        for good in ("a/", "a/b.py", "a b/c"):
            self.assertIsNone(path_list.entry_error(good), good)
        for bad in (
            "*",
            "a?",
            "a[1]",
            "{a}",
            "a]",
            "a}",
            "$x",
            "`x`",
            "~",
            "a\\b",
            "/a",
            "./a",
            "a/./b",
            "a/../b",
            "..",
            "a//b",
            "a\nb",
        ):
            self.assertIn(path_list.ENTRY_FORM, path_list.entry_error(bad) or "", repr(bad))

    def test_list_errors_name_the_line(self):
        errors = path_list.list_errors("ok/\n*.py\n", "lst")
        self.assertEqual(len(errors), 1)
        self.assertTrue(errors[0].startswith("lst:2: entry '*.py' is not "), errors)

    def test_matches_entry_folder_prefix_versus_exact_file(self):
        self.assertTrue(path_list.matches_entry("a/b.py", "a/"))
        self.assertFalse(path_list.matches_entry("ab/c.py", "a/"))
        self.assertTrue(path_list.matches_entry("a", "a"))
        self.assertFalse(path_list.matches_entry("a/b", "a"))


if __name__ == "__main__":
    unittest.main()
