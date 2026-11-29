"""branch_reflog.has_own_commit: a commit or cherry-pick in the branch's reflog, and nothing else."""
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

from stubs import SCRIPT_LIB_DIR

sys.path.insert(0, str(pathlib.Path(os.environ.get("WORKTREE_LIB") or SCRIPT_LIB_DIR)))

import branch_reflog

GIT_IDENTITY = {
    "GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "test@example.invalid",
    "GIT_COMMITTER_NAME": "Test", "GIT_COMMITTER_EMAIL": "test@example.invalid",
    "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1",
}


class HasOwnCommitTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.repo = pathlib.Path(scratch.name) / "repo"
        self.repo.mkdir()
        self.git("init", "-q", "-b", "main")
        self.commit("base.txt")

    def git(self, *args):
        env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
        env.update(GIT_IDENTITY)
        done = subprocess.run(["git", "-C", str(self.repo), *args], env=env, capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)

    def commit(self, name):
        (self.repo / name).write_text("x\n")
        self.git("add", name)
        self.git("commit", "-q", "-m", name)

    def test_a_branch_with_a_commit_of_its_own_is_true(self):
        self.git("switch", "-q", "-c", "lane")
        self.commit("own.txt")

        self.assertTrue(branch_reflog.has_own_commit(self.repo, "lane"))

    def test_a_cherry_pick_counts_as_a_commit_of_its_own(self):
        self.git("switch", "-q", "-c", "other")
        self.commit("picked.txt")
        self.git("switch", "-q", "main")
        self.git("switch", "-q", "-c", "lane")
        self.git("cherry-pick", "other")

        self.assertTrue(branch_reflog.has_own_commit(self.repo, "lane"))

    def test_a_branch_that_only_fast_forwarded_is_false(self):
        self.git("switch", "-q", "-c", "lane")
        self.git("switch", "-q", "main")
        self.commit("newer.txt")
        self.git("switch", "-q", "lane")
        self.git("merge", "-q", "--ff-only", "main")

        self.assertFalse(branch_reflog.has_own_commit(self.repo, "lane"))

    def test_a_branch_that_does_not_exist_is_false(self):
        self.assertFalse(branch_reflog.has_own_commit(self.repo, "gone"))

    def test_a_folder_that_is_no_repository_is_false(self):
        with tempfile.TemporaryDirectory() as empty:
            self.assertFalse(branch_reflog.has_own_commit(empty, "main"))

    def test_a_branch_whose_reflog_is_gone_is_false(self):
        self.git("switch", "-q", "-c", "lane")
        self.commit("own.txt")
        reflog_file = self.repo / ".git" / "logs" / "refs" / "heads" / "lane"
        reflog_file.unlink()

        self.assertFalse(branch_reflog.has_own_commit(self.repo, "lane"))


if __name__ == "__main__":
    unittest.main()
