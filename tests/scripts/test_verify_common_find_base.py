"""Checks for verify_common.find_base: the remote default wins, the checked-out branch is never its own base, and a
base that cannot be resolved raises a VerifyError that names what was tried.

run: python3 tests/scripts/test_verify_common_find_base.py
"""
import pathlib
import subprocess
import sys
import tempfile
import unittest

import toolkit_paths

sys.path.insert(0, str(toolkit_paths.REVIEW_DIR))
sys.path.insert(0, str(toolkit_paths.LIB_DIR))
import verify_common


class FindBase(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.repo = pathlib.Path(self.directory.name).resolve()
        self.git("init", "-q", "-b", "master")
        self.git("config", "user.email", "t@example.com")
        self.git("config", "user.name", "t")
        (self.repo / "app.py").write_text("x = 1\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "first")

    def git(self, *args):
        subprocess.run(["git", "-C", str(self.repo), *args], check=True, capture_output=True, text=True)

    def test_remote_default_wins_when_the_checked_out_branch_is_master(self):
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.git("symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main")

        ref, merge_base = verify_common.find_base(self.repo)

        self.assertEqual(ref, "origin/main")
        self.assertTrue(merge_base)

    def test_an_unknown_override_names_itself_in_the_error(self):
        with self.assertRaises(verify_common.VerifyError) as raised:
            verify_common.find_base(self.repo, override="no-such-ref")

        self.assertEqual(str(raised.exception), "no base found (tried no-such-ref); pass --base <ref>")

    def test_no_base_at_all_lists_every_default_tried(self):
        with self.assertRaises(verify_common.VerifyError) as raised:
            verify_common.find_base(self.repo)

        expected = "no base found (tried origin/master, origin/main, master, main, origin/HEAD); pass --base <ref>"
        self.assertEqual(str(raised.exception), expected)


if __name__ == "__main__":
    unittest.main()
