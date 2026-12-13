"""nested_repo.find_nested_repo: the first folder under an ignored folder that holds a `.git` entry."""

import os
import pathlib
import sys
import tempfile
import unittest

from stubs import SCRIPT_LIB_DIR

sys.path.insert(0, str(pathlib.Path(os.environ.get("WORKTREE_LIB") or SCRIPT_LIB_DIR)))

import nested_repo


class FindNestedRepoTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.tree = pathlib.Path(scratch.name)

    def test_a_git_folder_under_an_ignored_folder_is_named_relative_to_the_tree(self):
        (self.tree / "vendor" / "dep" / ".git").mkdir(parents=True)

        found = nested_repo.find_nested_repo(str(self.tree), "vendor/")

        self.assertEqual(found, "vendor/dep/")

    def test_a_git_file_counts_like_a_git_folder(self):
        (self.tree / "vendor").mkdir()
        (self.tree / "vendor" / ".git").write_text("gitdir: elsewhere\n")

        self.assertEqual(nested_repo.find_nested_repo(str(self.tree), "vendor/"), "vendor/")

    def test_an_ignored_file_and_a_folder_without_a_repo_are_none(self):
        (self.tree / "vendor" / "dep").mkdir(parents=True)
        (self.tree / "build.log").write_text("x\n")

        self.assertIsNone(nested_repo.find_nested_repo(str(self.tree), "build.log"))
        self.assertIsNone(nested_repo.find_nested_repo(str(self.tree), "vendor/"))

    def test_a_symlink_to_a_repo_is_not_followed(self):
        outside = self.tree / "outside"
        (outside / ".git").mkdir(parents=True)
        (self.tree / "vendor").mkdir()
        (self.tree / "vendor" / "link").symlink_to(outside)

        self.assertIsNone(nested_repo.find_nested_repo(str(self.tree), "vendor/"))

    def test_an_unreadable_subdir_raises_os_error(self):
        if os.geteuid() == 0:
            self.skipTest("root bypasses directory mode 000")
        locked = self.tree / "vendor" / "secret"
        locked.mkdir(parents=True)
        locked.chmod(0o000)
        self.addCleanup(locked.chmod, 0o700)

        with self.assertRaises(OSError):
            nested_repo.find_nested_repo(str(self.tree), "vendor/")


if __name__ == "__main__":
    unittest.main()
