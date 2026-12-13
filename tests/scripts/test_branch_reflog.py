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
    "GIT_AUTHOR_NAME": "Test",
    "GIT_AUTHOR_EMAIL": "test@example.invalid",
    "GIT_COMMITTER_NAME": "Test",
    "GIT_COMMITTER_EMAIL": "test@example.invalid",
    "GIT_CONFIG_GLOBAL": "/dev/null",
    "GIT_CONFIG_NOSYSTEM": "1",
}


class HasOwnCommitTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.repo = pathlib.Path(scratch.name) / "repo"
        self.repo.mkdir()
        self.git("init", "-q", "-b", "main")
        self.commit("base.txt")

    def git_output(self, *args, cwd=None):
        env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
        env.update(GIT_IDENTITY)
        done = subprocess.run(["git", "-C", str(cwd or self.repo), *args], env=env, capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout

    def git(self, *args):
        self.git_output(*args)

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

    def test_a_latin_1_commit_message_still_counts(self):
        message_file = self.repo / "message.txt"
        message_file.write_bytes("caf\xe9 menu\n".encode("latin-1"))
        self.git("switch", "-q", "-c", "lane")
        (self.repo / "own.txt").write_text("x\n")
        self.git("add", "own.txt")
        self.git("commit", "-q", "-F", str(message_file))

        self.assertTrue(branch_reflog.has_own_commit(self.repo, "lane"))

    def test_a_commit_the_lane_reset_away_does_not_count(self):
        self.git("switch", "-q", "-c", "lane")
        self.commit("own.txt")
        self.git("reset", "-q", "--hard", "HEAD~1")

        self.assertFalse(branch_reflog.has_own_commit(self.repo, "lane"))

    def test_a_commit_rewritten_by_a_finished_rebase_counts(self):
        self.git("switch", "-q", "-c", "lane")
        self.commit("own.txt")
        self.git("switch", "-q", "main")
        self.commit("newer.txt")
        self.git("switch", "-q", "lane")
        self.git("rebase", "-q", "main")

        self.assertTrue(branch_reflog.has_own_commit(self.repo, "lane"))

    def lane_clone_behind_main(self, *, own_commit):
        """A clone of the repo on branch `lane`, with a commit of its own or none, while main moves on."""
        clone = self.repo.parent / "clone"
        self.git_output("clone", "-q", str(self.repo), str(clone), cwd=self.repo.parent)
        self.git_output("switch", "-q", "-c", "lane", cwd=clone)
        if own_commit:
            (clone / "own.txt").write_text("x\n")
            self.git_output("add", "own.txt", cwd=clone)
            self.git_output("commit", "-q", "-m", "own", cwd=clone)
        self.commit("newer.txt")
        return clone

    def test_a_commit_rewritten_by_pull_rebase_merges_counts(self):
        clone = self.lane_clone_behind_main(own_commit=True)

        self.git_output("pull", "-q", "--rebase=merges", "origin", "main", cwd=clone)

        self.assertTrue(branch_reflog.has_own_commit(clone, "lane"))

    def test_a_commit_rewritten_by_a_bare_pull_under_pull_rebase_counts(self):
        clone = self.lane_clone_behind_main(own_commit=True)

        self.git_output("-c", "pull.rebase=true", "pull", "-q", "origin", "main", cwd=clone)

        self.assertTrue(branch_reflog.has_own_commit(clone, "lane"))

    def test_a_fast_forward_by_pull_does_not_count(self):
        clone = self.lane_clone_behind_main(own_commit=False)

        self.git_output("pull", "-q", "--ff-only", "origin", "main", cwd=clone)

        self.assertFalse(branch_reflog.has_own_commit(clone, "lane"))

    def test_a_revert_counts_as_a_commit_of_its_own(self):
        self.commit("second.txt")
        self.git("switch", "-q", "-c", "lane")
        self.git("revert", "--no-edit", "HEAD")

        self.assertTrue(branch_reflog.has_own_commit(self.repo, "lane"))

    def test_a_clean_merge_counts_as_a_commit_of_its_own(self):
        self.git("switch", "-q", "-c", "side")
        self.commit("side.txt")
        self.git("switch", "-q", "main")
        self.commit("main.txt")
        self.git("switch", "-q", "-c", "lane")
        self.git("merge", "-q", "--no-edit", "side")

        self.assertTrue(branch_reflog.has_own_commit(self.repo, "lane"))

    def test_a_git_am_patch_counts_as_a_commit_of_its_own(self):
        self.git("switch", "-q", "-c", "other")
        self.commit("patched.txt")
        patch_file = self.repo / "change.patch"
        patch_text = self.git_output("format-patch", "-1", "--stdout")
        patch_file.write_text(patch_text)
        self.git("switch", "-q", "main")
        self.git("switch", "-q", "-c", "lane")
        self.git("am", "-q", str(patch_file))

        self.assertTrue(branch_reflog.has_own_commit(self.repo, "lane"))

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
