"""The untracked plan files of a lane: when herdr-worktree-prune deletes them and when they keep the tree."""

import json
import os
import unittest
from unittest import mock

from herdr_worktree_prune_fixture import (
    REAL_GIT,
    STUB_GIT_FAILING_ONE_REMOVAL,
    PruneTestCase,
    load_lib_module,
)
from stubs import write_stub

worktree_git = load_lib_module("worktree_git")


class PlanFilesTest(PruneTestCase):
    def test_delete_plan_files_refuses_a_nested_repo_entry_and_deletes_nothing(self):
        lane = self.lab.lane("lane-a")
        plan_file = self.add_plan_file(lane, "lane-a")
        tree = worktree_git.Worktree(path=str(lane), branch="feature/lane-a")
        listed = ["docs/plans/lane-a/00-ticket.md", "docs/plans/lane-a/sub/"]

        plan_files = load_lib_module("worktree_plan_files")
        with mock.patch.object(plan_files, "untracked_plan_files", return_value=listed):
            result = plan_files.delete_plan_files(tree)

        self.assertIn("nested repository", result.failure)
        self.assertEqual([], result.deleted)
        self.assertTrue(plan_file.exists())

    def test_a_refused_worktree_remove_names_the_plan_files_already_deleted(self):
        lane = self.lab.merged_lane("lane-a")
        plan_file = self.add_plan_file(lane, "lane-a")
        write_stub(self.lab.bin_dir / "git", STUB_GIT_FAILING_ONE_REMOVAL)
        self.lab.env.update({"FAIL_PATH": str(lane), "REAL_GIT": REAL_GIT})

        applied = self.lab.prune("--apply")

        expected = (
            f"failed  {lane}: git worktree remove refused; plan files already deleted: docs/plans/lane-a/00-ticket.md"
        )
        self.assertIn(expected, applied.stdout)
        self.assertFalse(plan_file.exists())

    def test_untracked_plan_files_of_a_merged_branch_are_deleted_and_the_tree_removed(self):
        integration = self.integration_lab()
        base_commit = self.lab.tip("integration")
        lane = self.lab.lane("lane-a")
        self.lab.open_lane("lane-a", lane, base_commit=base_commit, base_branch="integration")
        self.merge_into_integration(integration, "feature/lane-a")
        plan_file = self.add_plan_file(lane, "lane-a")
        nested_file = self.add_plan_file(lane, "lane-a", "sub/notes.md")
        self.lab.git(integration, "push", "-q", "origin", "integration")

        checked = json.loads(self.lab.prune("--check", str(lane), "--lane", "lane-a").stdout)
        self.assertTrue(plan_file.exists())
        self.assertTrue(nested_file.exists())
        removed = self.lab.prune("--remove", str(lane), "--lane", "lane-a")

        self.assertEqual(checked["verdict"], "remove", checked)
        self.assertEqual(removed.returncode, 0, removed.stdout + removed.stderr)
        self.assertFalse(plan_file.exists())
        self.assertFalse(nested_file.exists())
        self.assertFalse(lane.exists(), removed.stdout + removed.stderr)
        self.assertNotIn("feature/lane-a", self.lab.branches())

    def test_a_nested_repo_under_the_plan_folder_keeps_the_tree_and_its_plan_files(self):
        lane = self.lab.merged_lane("lane-a")
        plan_file = self.add_plan_file(lane, "lane-a")
        nested = lane / "docs" / "plans" / "lane-a" / "sub"
        nested.mkdir()
        self.lab.git(nested, "init", "-q")
        (nested / "f.txt").write_text("x\n")
        self.lab.git(nested, "add", "f.txt")
        self.lab.git(nested, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "x")

        applied = self.lab.prune("--apply")

        self.assert_kept_and_untouched(lane, "feature/lane-a", applied, "uncommitted changes")
        self.assertTrue(plan_file.exists())

    @unittest.skipIf(os.geteuid() == 0, "root ignores directory permissions")
    def test_a_plan_file_that_cannot_be_deleted_fails_the_tree_and_keeps_it_and_its_branch(self):
        lane = self.lab.merged_lane("lane-a")
        plan_file = self.add_plan_file(lane, "lane-a")
        plan_file.parent.chmod(0o555)
        self.addCleanup(plan_file.parent.chmod, 0o755)

        applied = self.lab.prune("--apply")

        self.assertIn("plan files stay", applied.stdout)
        self.assertIn("failed 1", applied.stdout)
        self.assertTrue(lane.exists())
        self.assertIn("feature/lane-a", self.lab.branches())

    def test_a_slashed_branch_names_the_plan_folder_by_its_last_segment_only(self):
        lane = self.lab.lane("lane-a", branch="fix/deep/lane-a")
        self.lab.merge("fix/deep/lane-a")
        self.add_plan_file(lane, "lane-a")

        applied = self.lab.prune("--apply")

        self.assertFalse(lane.exists(), applied.stdout + applied.stderr)

    def test_another_untracked_file_keeps_a_merged_tree_and_its_plan_files(self):
        lane = self.lab.merged_lane("lane-a")
        plan_file = self.add_plan_file(lane, "lane-a")
        self.add_plan_file(lane, "other-lane")

        applied = self.lab.prune("--apply")

        self.assert_kept_and_untouched(lane, "feature/lane-a", applied, "uncommitted changes")
        self.assertTrue(plan_file.exists())

    def test_a_modified_or_staged_file_keeps_a_merged_tree_with_plan_files(self):
        lane = self.lab.merged_lane("lane-a")
        plan_file = self.add_plan_file(lane, "lane-a")
        (lane / "lane-a-0.txt").write_text("changed\n")
        staged = self.lab.merged_lane("lane-b")
        self.add_plan_file(staged, "lane-b")
        (staged / "new.txt").write_text("new\n")
        self.lab.git(staged, "add", "new.txt")

        applied = self.lab.prune("--apply")

        self.assert_kept_and_untouched(lane, "feature/lane-a", applied, "uncommitted changes")
        self.assert_kept_and_untouched(staged, "feature/lane-b", applied, "uncommitted changes")
        self.assertTrue(plan_file.exists())

    def test_plan_files_on_an_unmerged_branch_keep_the_tree(self):
        lane = self.lab.lane("lane-a")
        plan_file = self.add_plan_file(lane, "lane-a")

        applied = self.lab.prune("--apply")

        self.assert_kept_and_untouched(lane, "feature/lane-a", applied, "commits not on origin/main")
        self.assertTrue(plan_file.exists())


if __name__ == "__main__":
    unittest.main()
