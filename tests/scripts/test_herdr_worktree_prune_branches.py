"""Branch pruning and failure handling of herdr-worktree-prune."""

import contextlib
import io
import pathlib
import shutil
import subprocess
import unittest

from herdr_worktree_prune_fixture import (
    REAL_GIT,
    STUB_GIT_FAILING_CONFIG,
    STUB_GIT_FAILING_ONE_REMOVAL,
    STUB_GIT_FAILING_ONE_WORKTREE_LIST,
    STUB_GIT_MOVING_ONE_BRANCH,
    STUB_SEQUENCE_EDITOR,
    PruneTestCase,
    line_of,
    load_lib_module,
    load_script_module,
)
from stubs import write_stub

byte_size = load_lib_module("byte_size")
prune_eval = load_lib_module("worktree_prune_eval")
worktree_git = load_lib_module("worktree_git")


class BranchesTest(PruneTestCase):
    def test_merged_branches_without_a_worktree_are_deleted_and_nothing_else(self):
        done = self.lab.merged_lane("done")
        self.lab.git(self.lab.main, "worktree", "remove", str(done))
        unmerged = self.lab.lane("unmerged")
        self.lab.git(self.lab.main, "worktree", "remove", "--force", str(unmerged))
        self.lab.merged_lane("intree")
        gone = self.lab.merged_lane("gone")
        shutil.rmtree(gone)
        self.lab.git(self.lab.main, "update-ref", "refs/review-snapshots/x", "HEAD")

        listed = self.lab.prune("--branches")

        self.assertEqual(listed.returncode, 0, listed.stderr)
        self.assertEqual(
            [line for line in listed.stdout.splitlines() if line.startswith("delete")], ["delete  branch feature/done"]
        )
        self.assertIn("feature/done", self.lab.branches())

        applied = self.lab.prune("--branches", "--apply")
        worktrees = self.lab.prune("--apply")

        self.assertEqual(applied.returncode, 0, applied.stderr)
        self.assertEqual(worktrees.returncode, 0, worktrees.stderr)
        self.assertIn("deleted 1, kept 0, failed 0", applied.stdout)
        self.assertEqual(self.lab.branches() & {"feature/done"}, set())
        for kept in ("main", "feature/unmerged", "feature/gone"):
            self.assertIn(kept, self.lab.branches())
        refs = self.lab.git(self.lab.main, "for-each-ref", "refs/review-snapshots").stdout
        self.assertIn("refs/review-snapshots/x", refs)

    def test_a_branch_a_worktree_has_checked_out_is_never_listed(self):
        self.lab.merged_lane("intree")

        listed = self.lab.prune("--branches")

        self.assertNotIn("feature/intree", listed.stdout)
        self.assertIn("would delete 0 merged branches", listed.stdout)


class InProgressBranchTest(PruneTestCase):
    """A rebase or bisect leaves the worktree's HEAD detached; its branch is still in use."""

    def sequence_editor_env(self):
        editor = self.lab.bin_dir / "edit-first-commit"
        write_stub(editor, STUB_SEQUENCE_EDITOR)
        return dict(self.lab.env, GIT_SEQUENCE_EDITOR=str(editor))

    def assert_branch_survives_branches_apply(self, branch):
        listed = self.lab.prune("--branches")
        applied = self.lab.prune("--branches", "--apply")

        self.assertEqual(applied.returncode, 0, applied.stderr)
        self.assertNotIn(f"delete  branch {branch}", listed.stdout)
        self.assertIn(branch, self.lab.branches())
        self.assertIn("deleted 0, kept 0, failed 0", applied.stdout)

    def test_a_bisect_in_a_worktree_keeps_its_branch(self):
        tree = self.lab.lane("lane-a", commits=3)
        self.lab.merge("feature/lane-a")
        self.lab.git(tree, "bisect", "start", "HEAD", self.lab.root_commit())
        head = self.lab.git(tree, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
        self.assertEqual(head, "HEAD", "the bisect did not detach the worktree")

        self.assert_branch_survives_branches_apply("feature/lane-a")

    def test_an_interactive_rebase_stopped_on_edit_keeps_its_branch(self):
        tree = self.lab.lane("lane-a", commits=2)
        self.lab.merge("feature/lane-a")
        subprocess.run(
            [REAL_GIT, "-C", str(tree), "rebase", "-q", "-i", "HEAD~1"],
            env=self.sequence_editor_env(),
            capture_output=True,
            text=True,
            timeout=60,
            check=True,
        )
        self.assertTrue(
            list(
                pathlib.Path(
                    self.lab.git(tree, "rev-parse", "--absolute-git-dir").stdout.strip(), "rebase-merge"
                ).iterdir()
            ),
            "no rebase is in progress",
        )

        self.assert_branch_survives_branches_apply("feature/lane-a")

    def test_a_rebase_stopped_on_a_conflict_keeps_its_branch(self):
        tree = self.lab.lane("lane-a")
        self.lab.commit(tree, "base.txt", "lane\n")
        self.lab.merge("feature/lane-a")
        self.lab.git(self.lab.main, "checkout", "-q", "-b", "other", self.lab.root_commit())
        self.lab.commit(self.lab.main, "base.txt", "other\n")
        self.lab.git(self.lab.main, "checkout", "-q", self.lab.default)
        stopped = self.lab.git(tree, "rebase", "--apply", "other", check=False)
        self.assertNotEqual(stopped.returncode, 0, "the rebase did not stop on a conflict")
        git_dir = self.lab.git(tree, "rev-parse", "--absolute-git-dir").stdout.strip()
        self.assertTrue(pathlib.Path(git_dir, "rebase-apply", "head-name").is_file())

        self.assert_branch_survives_branches_apply("feature/lane-a")

    def test_a_detached_worktree_with_no_rebase_or_bisect_does_not_protect_an_unrelated_branch(self):
        tree = self.lab.merged_lane("lane-a")
        self.lab.git(tree, "checkout", "-q", "--detach")

        applied = self.lab.prune("--branches", "--apply")

        self.assertEqual(applied.returncode, 0, applied.stderr)
        self.assertNotIn("feature/lane-a", self.lab.branches())
        self.assertIn("deleted 1, kept 0, failed 0", applied.stdout)

    def test_the_kept_reason_names_the_rebase_or_bisect_and_its_worktree(self):
        tree = self.lab.lane("lane-a", commits=3)
        self.lab.merge("feature/lane-a")
        self.lab.git(tree, "bisect", "start", "HEAD", self.lab.root_commit())
        module = load_script_module()

        taken = load_lib_module("worktree_branches").checked_out_branches(module.list_worktrees(str(self.lab.main)))

        self.assertIn("rebase or bisect", taken["feature/lane-a"])
        self.assertIn(str(tree), taken["feature/lane-a"])
        self.assertEqual(taken["main"], "a worktree has it checked out now")

    def test_a_bisect_started_on_a_commit_hash_protects_no_branch_name(self):
        module = load_script_module()
        tree = self.lab.merged_lane("lane-a")
        self.lab.git(tree, "checkout", "-q", "--detach")
        git_dir = self.lab.git(tree, "rev-parse", "--absolute-git-dir").stdout.strip()
        pathlib.Path(git_dir, "BISECT_START").write_text(self.lab.tip("feature/lane-a") + "\n")

        taken = load_lib_module("worktree_branches").checked_out_branches(module.list_worktrees(str(self.lab.main)))

        self.assertNotIn("feature/lane-a", taken)


AHEAD_TEXT = "ahead of its own remote branch, fully on origin/main"


def delete_lines(finished):
    return [line for line in finished.stdout.splitlines() if line.startswith("delete  ")]


class BranchDeletionTest(PruneTestCase):
    def test_a_branch_ahead_of_its_own_upstream_is_listed_with_the_text_and_deleted_after_its_worktree(self):
        ahead = self.lab.ahead_lane("lane-a", "feature/ahead")
        level = self.lab.lane("lane-b", "feature/level")
        self.lab.git(level, "push", "-q", "-u", "origin", "feature/level")
        self.lab.merge("feature/level")
        local_only = self.lab.merged_lane("lane-c")

        listed = self.lab.prune()

        self.assertIn(AHEAD_TEXT, line_of(listed, ahead))
        self.assertNotIn("ahead of", line_of(listed, level))
        self.assertNotIn("ahead of", line_of(listed, local_only))
        applied = self.lab.prune("--apply")
        self.assertEqual(applied.returncode, 0, applied.stderr)
        self.assertEqual(self.lab.branches(), {"main"})
        self.assertIn("deleted branch feature/ahead", applied.stdout)
        self.assertIn("kept 1, failed 0", applied.stdout)

    def test_a_branch_ahead_of_its_own_upstream_is_listed_with_the_text_and_deleted_in_branches_mode(self):
        ahead = self.lab.ahead_lane("lane-a", "feature/ahead")
        self.lab.git(self.lab.main, "worktree", "remove", str(ahead))
        self.lab.worktree_free_lane("lane-b", "feature/level")

        listed = self.lab.prune("--branches")

        self.assertEqual(
            delete_lines(listed), [f"delete  branch feature/ahead  {AHEAD_TEXT}", "delete  branch feature/level"]
        )
        applied = self.lab.prune("--branches", "--apply")
        self.assertEqual(applied.returncode, 0, applied.stderr)
        self.assertIn("deleted 2, kept 0, failed 0", applied.stdout)
        self.assertEqual(self.lab.branches(), {"main"})

    def test_the_branch_config_goes_with_the_branch_and_a_prefix_named_branch_keeps_its_own(self):
        self.lab.worktree_free_lane("lane-a", "fix/a")
        other = self.lab.lane("lane-b", "fix/a-b")
        self.lab.git(other, "push", "-q", "-u", "origin", "fix/a-b")
        self.lab.git(self.lab.main, "worktree", "remove", str(other))
        self.assertIn("branch.fix/a.remote origin", self.lab.branch_config())

        applied = self.lab.prune("--branches", "--apply")

        self.assertEqual(applied.returncode, 0, applied.stderr)
        self.assertEqual(self.lab.branches(), {"main", "fix/a-b"})
        remaining = [line for line in self.lab.branch_config() if line.startswith("branch.fix/")]
        self.assertEqual(remaining, ["branch.fix/a-b.merge refs/heads/fix/a-b", "branch.fix/a-b.remote origin"])

    def test_a_branch_with_no_config_section_is_deleted_without_a_warning(self):
        tree = self.lab.merged_lane("lane-a")
        self.lab.git(self.lab.main, "worktree", "remove", str(tree))
        self.assertEqual([line for line in self.lab.branch_config() if "lane-a" in line], [])

        applied = self.lab.prune("--branches", "--apply")

        self.assertEqual(applied.returncode, 0, applied.stderr)
        self.assertEqual(applied.stderr, "")
        self.assertNotIn("warning", applied.stdout)
        self.assertNotIn("feature/lane-a", self.lab.branches())

    def test_a_config_section_that_cannot_be_removed_is_a_warning_and_the_branch_still_counts_as_deleted(self):
        self.lab.worktree_free_lane("lane-a", "feature/lane-a")
        write_stub(self.lab.bin_dir / "git", STUB_GIT_FAILING_CONFIG)
        self.lab.env["REAL_GIT"] = REAL_GIT

        applied = self.lab.prune("--branches", "--apply")

        self.assertEqual(applied.returncode, 0, applied.stderr)
        self.assertIn("warning: branch feature/lane-a is deleted but its config section stays", applied.stdout)
        self.assertIn("deleted 1, kept 0, failed 0", applied.stdout)
        self.assertNotIn("feature/lane-a", self.lab.branches())

    def test_a_deleted_branch_can_be_created_again_and_leaves_no_old_reflog(self):
        self.lab.worktree_free_lane("lane-a", "feature/lane-a")
        old_tip = self.lab.tip("feature/lane-a")

        applied = self.lab.prune("--branches", "--apply")
        self.lab.git(self.lab.main, "branch", "feature/lane-a", "main")

        self.assertEqual(applied.returncode, 0, applied.stderr)
        reflog = self.lab.git(self.lab.main, "reflog", "show", "feature/lane-a").stdout.splitlines()
        self.assertEqual(len(reflog), 1, reflog)
        self.assertNotIn(old_tip[:7], reflog[0].split(" ")[0])

    def test_the_branches_delete_never_touches_the_default_branch_or_a_checked_out_branch(self):
        module = load_script_module()
        tree = self.lab.merged_lane("lane-a")
        self.lab.git(self.lab.main, "checkout", "-q", "-b", "scratch")
        repo = module.Repo(str(self.lab.main), "main", "origin/main", self.lab.tip("main"), str(self.root))
        tally = module.Tally()

        with contextlib.redirect_stdout(io.TextIOWrapper(io.BytesIO(), encoding="utf-8")):
            load_lib_module("worktree_branches").delete_one_branch(repo, "main", tally)
            load_lib_module("worktree_branches").delete_one_branch(repo, "feature/lane-a", tally)

        self.assertEqual((tally.kept, tally.removed, tally.failed), (2, 0, 0))
        self.assertEqual(self.lab.branches(), {"main", "scratch", "feature/lane-a"})
        self.assertTrue(tree.exists())

    def test_a_branch_that_moved_between_the_check_and_the_delete_fails_alone_in_worktree_mode(self):
        moved = self.lab.merged_lane("lane-a")
        other = self.lab.merged_lane("lane-b")
        write_stub(self.lab.bin_dir / "git", STUB_GIT_MOVING_ONE_BRANCH)
        moved_to = self.lab.root_commit()
        self.lab.env.update({"REAL_GIT": REAL_GIT, "MOVE_BRANCH": "feature/lane-a", "MOVE_TO": moved_to})

        applied = self.lab.prune("--apply")

        self.assertEqual(applied.returncode, 1)
        self.assertFalse(moved.exists())
        self.assertFalse(other.exists())
        self.assertEqual(self.lab.branches(), {"main", "feature/lane-a"})
        self.assertEqual(self.lab.tip("feature/lane-a"), moved_to)
        self.assertIn("failed  branch feature/lane-a stays: git update-ref -d refused", applied.stdout)
        self.assertIn("removed 2, freed ", applied.stdout)
        self.assertIn("failed 1", applied.stdout)

    def test_a_branch_that_moved_between_the_check_and_the_delete_fails_alone_in_branches_mode(self):
        moved = self.lab.merged_lane("lane-a")
        other = self.lab.merged_lane("lane-b")
        for tree in (moved, other):
            self.lab.git(self.lab.main, "worktree", "remove", str(tree))
        self.lab.git(self.lab.main, "update-ref", "refs/review-snapshots/x", "HEAD")
        write_stub(self.lab.bin_dir / "git", STUB_GIT_MOVING_ONE_BRANCH)
        moved_to = self.lab.root_commit()
        self.lab.env.update({"REAL_GIT": REAL_GIT, "MOVE_BRANCH": "feature/lane-a", "MOVE_TO": moved_to})

        applied = self.lab.prune("--branches", "--apply")

        self.assertEqual(applied.returncode, 1)
        self.assertEqual(self.lab.branches(), {"main", "feature/lane-a"})
        self.assertIn("failed  branch feature/lane-a: git update-ref -d refused", applied.stdout)
        self.assertIn("deleted 1, kept 0, failed 1", applied.stdout)
        refs = self.lab.git(self.lab.main, "for-each-ref", "refs/review-snapshots").stdout
        self.assertIn("refs/review-snapshots/x", refs)

    def test_a_tip_that_is_no_longer_on_the_compare_ref_is_not_deleted(self):
        module = load_script_module()
        tree = self.lab.merged_lane("lane-a")
        self.lab.git(self.lab.main, "worktree", "remove", str(tree))
        self.lab.commit(self.lab.main, "other.txt")
        stray = self.lab.git(self.lab.main, "rev-parse", "HEAD").stdout.strip()
        self.lab.git(self.lab.main, "update-ref", "refs/heads/feature/lane-a", stray)
        self.lab.git(self.lab.main, "reset", "-q", "--hard", "HEAD~1")
        repo = module.Repo(str(self.lab.main), "main", "origin/main", self.lab.tip("main"), str(self.root))

        outcome = module.delete_branch(repo, "feature/lane-a")

        self.assertIn("is not on origin/main", outcome.failure)
        self.assertIn("feature/lane-a", self.lab.branches())


class FailureTest(PruneTestCase):
    def test_one_failed_removal_is_reported_and_the_run_goes_on(self):
        first = self.lab.merged_lane("lane-a")
        failing = self.lab.merged_lane("lane-b")
        last = self.lab.merged_lane("lane-c")
        write_stub(self.lab.bin_dir / "git", STUB_GIT_FAILING_ONE_REMOVAL)
        self.lab.env.update({"FAIL_PATH": str(failing), "REAL_GIT": REAL_GIT})

        applied = self.lab.prune("--apply")

        self.assertEqual(applied.returncode, 1)
        self.assertFalse(first.exists())
        self.assertTrue(failing.exists())
        self.assertFalse(last.exists())
        self.assertIn("feature/lane-b", self.lab.branches())
        self.assertIn(f"failed  {failing}: git worktree remove refused", applied.stdout)
        self.assertIn("fatal: simulated removal failure", applied.stderr)
        self.assertIn("removed 2, freed ", applied.stdout)
        self.assertIn("failed 1", applied.stdout)

    def fail_one_worktree_list(self, call_number):
        write_stub(self.lab.bin_dir / "git", STUB_GIT_FAILING_ONE_WORKTREE_LIST)
        self.lab.env.update({"FAIL_LIST_CALL": str(call_number), "REAL_GIT": REAL_GIT})

    def test_a_failed_re_read_of_the_worktree_list_fails_that_tree_alone_and_the_run_goes_on(self):
        first = self.lab.merged_lane("lane-a")
        second = self.lab.merged_lane("lane-b")
        # Call 1 reads the world for the plan; call 2 is the first tree's re-check.
        self.fail_one_worktree_list(2)

        applied = self.lab.prune("--apply")

        self.assertEqual(applied.returncode, 1, applied.stderr)
        self.assertTrue(first.exists())
        self.assertIn("feature/lane-a", self.lab.branches())
        self.assertFalse(second.exists())
        self.assertIn(
            f"failed  {first}: the re-check could not read git state: git worktree list failed: "
            "fatal: simulated list failure",
            applied.stdout,
        )
        self.assertIn("removed 1, freed ", applied.stdout)
        self.assertIn("kept 1, failed 1", applied.stdout)

    def test_a_failed_re_read_of_the_worktree_list_fails_that_branch_alone_in_branches_mode(self):
        self.lab.worktree_free_lane("lane-a", "feature/a")
        self.lab.worktree_free_lane("lane-b", "feature/b")
        # Call 1 lists the branches without a worktree; call 2 is the first branch's re-check.
        self.fail_one_worktree_list(2)

        applied = self.lab.prune("--branches", "--apply")

        self.assertEqual(applied.returncode, 1, applied.stderr)
        self.assertIn("feature/a", self.lab.branches())
        self.assertNotIn("feature/b", self.lab.branches())
        self.assertIn(
            "failed  branch feature/a: the re-check could not read git state: git worktree list failed: "
            "fatal: simulated list failure",
            applied.stdout,
        )
        self.assertIn("deleted 1, kept 0, failed 1", applied.stdout)

    def test_a_local_default_branch_behind_origin_does_not_stop_the_branch_delete(self):
        tree = self.lab.lane("lane-a")
        # origin's main gains the commit, the local main does not: the compare ref is origin/main, not the local main.
        self.lab.git(tree, "push", "-q", "origin", "HEAD:main")

        applied = self.lab.prune("--apply")

        self.assertEqual(applied.returncode, 0, applied.stderr)
        self.assertFalse(tree.exists())
        self.assertNotIn("feature/lane-a", self.lab.branches())
        self.assertNotIn("Update the local main", applied.stdout)


if __name__ == "__main__":
    unittest.main()
