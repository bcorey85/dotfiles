"""Merge and removal tests for herdr-worktree-prune."""

import json
import os
import shutil
import types
import unittest
from unittest import mock

from herdr_worktree_prune_fixture import (
    REAL_GIT,
    STUB_GIT_FAILING_ONE_REMOVAL,
    STUB_GIT_LOGGING_CALLS,
    Lab,
    PruneTestCase,
    line_of,
    load_lib_module,
    load_script_module,
)
from stubs import write_stub


class RemovalTest(PruneTestCase):
    def test_a_merged_clean_worktree_is_listed_and_apply_removes_it_and_its_local_branch(self):
        tree = self.lab.merged_lane("lane-a")
        self.lab.git(tree, "push", "-q", "origin", "feature/lane-a")
        before = (self.lab.worktree_list(), self.lab.branches(), tree.exists())

        listed = self.lab.prune()

        self.assertEqual(listed.returncode, 0, listed.stderr)
        self.assertTrue(listed.stdout.startswith("compare ref: origin/main ("), listed.stdout)
        self.assertTrue(line_of(listed, tree).startswith("remove  "), line_of(listed, tree))
        self.assertIn("[feature/lane-a]", line_of(listed, tree))
        self.assertIn("would remove 1,", listed.stdout)
        self.assertIn("kept 1: 1 main checkout", listed.stdout)
        self.assertEqual((self.lab.worktree_list(), self.lab.branches(), tree.exists()), before)

        applied = self.lab.prune("--apply")

        self.assertEqual(applied.returncode, 0, applied.stderr)
        self.assertFalse(tree.exists())
        self.assertNotIn("feature/lane-a", self.lab.branches())
        self.assertNotIn(str(tree), self.lab.worktree_list())
        remote = self.lab.git(self.lab.main, "ls-remote", "--heads", "origin").stdout
        self.assertIn("refs/heads/feature/lane-a", remote)
        self.assertIn("removed 1, freed ", applied.stdout)
        self.assertIn("kept 1, failed 0", applied.stdout)

    def test_a_worktree_path_with_spaces_is_listed_and_removed(self):
        tree = self.lab.merged_lane("my lane", "feature/spaced")

        listed = self.lab.prune()
        self.assertTrue(line_of(listed, tree).startswith("remove  "), listed.stdout)
        applied = self.lab.prune("--apply")

        self.assertEqual(applied.returncode, 0, applied.stderr)
        self.assertFalse(tree.exists())
        self.assertNotIn("feature/spaced", self.lab.branches())

    def test_a_folder_deleted_by_hand_is_kept_and_its_entry_and_branch_stay(self):
        tree = self.lab.merged_lane("lane-a")
        shutil.rmtree(tree)
        before = self.lab.worktree_list()

        applied = self.lab.prune("--apply")

        self.assertEqual(applied.returncode, 0, applied.stderr)
        self.assertIn("the folder is gone; `git worktree prune` clears the entry", line_of(applied, tree))
        self.assertIn("feature/lane-a", self.lab.branches())
        self.assertEqual(self.lab.worktree_list(), before)

    def test_ignored_files_do_not_keep_a_tree_and_plain_worktree_remove_deletes_them(self):
        tree = self.lab.lane("lane-a")
        self.lab.commit(tree, ".gitignore", "node_modules/\n")
        self.lab.merge("feature/lane-a")
        (tree / "node_modules").mkdir()
        (tree / "node_modules" / "x").write_text("ignored\n")

        listed = self.lab.prune()
        self.assertTrue(line_of(listed, tree).startswith("remove  "), listed.stdout)
        applied = self.lab.prune("--apply")

        self.assertEqual(applied.returncode, 0, applied.stderr)
        self.assertFalse(tree.exists(), "git worktree remove leaves the folder, ignored files and all")
        self.assertNotIn("feature/lane-a", self.lab.branches())

    def test_the_default_branch_may_be_trunk(self):
        lab = Lab(self.root / "trunk-lab", default="trunk")
        lab.env["XDG_STATE_HOME"] = self.lab.env["XDG_STATE_HOME"]
        lab.env["HERDR_LANES_CLI"] = self.lab.env["HERDR_LANES_CLI"]
        tree = lab.merged_lane("lane-a")

        applied = lab.prune("--apply")

        self.assertIn("compare ref: origin/trunk (", applied.stdout)
        self.assertEqual(applied.returncode, 0, applied.stderr)
        self.assertFalse(tree.exists())

    def test_apply_ends_with_exit_zero_and_totals_when_nothing_is_removable(self):
        applied = self.lab.prune("--apply")

        self.assertEqual(applied.returncode, 0, applied.stderr)
        self.assertIn("removed 0, freed 0 bytes", applied.stdout)


class CheckedOutBranchMergeTest(PruneTestCase):
    """The main checkout sits on a working branch that origin's default branch does not hold."""

    def working_branch_lab(self):
        self.lab.git(self.lab.main, "checkout", "-q", "-b", "bench-base")
        merged = self.lab.lane("lane-a")
        self.lab.git(self.lab.main, "merge", "-q", "--no-ff", "--no-edit", "feature/lane-a")
        unmerged = self.lab.lane("lane-b")
        return merged, unmerged

    def test_a_clean_worktree_merged_into_the_checked_out_branch_is_removed_with_its_branch(self):
        merged, _unmerged = self.working_branch_lab()

        applied = self.lab.prune("--apply")

        self.assertEqual(applied.returncode, 0, applied.stdout + applied.stderr)
        self.assertFalse(merged.exists(), applied.stdout)
        self.assertNotIn("feature/lane-a", self.lab.branches())
        self.assertIn("removed 1,", applied.stdout)

    def test_an_unmerged_worktree_is_kept_and_names_both_refs(self):
        _merged, unmerged = self.working_branch_lab()

        applied = self.lab.prune("--apply")

        self.assert_kept_and_untouched(unmerged, "feature/lane-b", applied, "1 commits not on origin/main")
        self.assertIn("nor on bench-base", line_of(applied, unmerged))

    def test_check_wants_the_commits_on_origin_not_on_the_checked_out_branch(self):
        merged, unmerged = self.working_branch_lab()

        merged_answer = json.loads(self.lab.prune("--check", str(merged)).stdout)
        unmerged_answer = json.loads(self.lab.prune("--check", str(unmerged)).stdout)
        self.lab.git(self.lab.main, "push", "-q", "origin", "bench-base")
        pushed_answer = json.loads(self.lab.prune("--check", str(merged)).stdout)

        self.assertEqual((merged_answer["verdict"], merged_answer["code"]), ("keep", "not pushed"))
        self.assertEqual((unmerged_answer["verdict"], unmerged_answer["code"]), ("keep", "not pushed"))
        self.assertEqual(pushed_answer["verdict"], "remove", pushed_answer)

    def test_a_tree_on_a_checkout_branch_equal_to_the_compare_ref_still_removes_a_merged_lane(self):
        merged = self.lab.merged_lane("lane-a")
        self.lab.git(self.lab.main, "checkout", "-q", "-b", "same-as-main")
        unmerged = self.lab.lane("lane-b")

        applied = self.lab.prune("--apply")

        self.assertFalse(merged.exists(), applied.stdout + applied.stderr)
        self.assertTrue(unmerged.exists())
        self.assertIn("1 commits not on origin/main; a squash", line_of(applied, unmerged))

    def test_a_tip_ahead_of_its_upstream_and_held_only_by_the_checked_out_branch_names_that_branch(self):
        self.lab.git(self.lab.main, "checkout", "-q", "-b", "bench-base")
        tree = self.lab.lane("lane-a")
        self.lab.git(tree, "push", "-q", "-u", "origin", "feature/lane-a")
        self.lab.commit(tree, "after-push.txt")
        self.lab.git(self.lab.main, "merge", "-q", "--no-ff", "--no-edit", "feature/lane-a")

        listed = self.lab.prune()

        self.assertIn("ahead of its own remote branch, fully on bench-base", line_of(listed, tree))

    def test_a_failing_merge_base_on_the_compare_ref_is_cannot_check_and_blocks_a_branch_delete(self):
        module = load_script_module()
        tip = self.lab.tip("main")
        repo = module.Repo(str(self.lab.main), "main", "origin/main", "0" * 40, str(self.lab.main))
        unmerged = self.lab.git(self.lab.main, "commit-tree", "-m", "x", f"{tip}^{{tree}}").stdout.strip()
        tree = module.Worktree(path=str(self.lab.main), head=unmerged)
        world = types.SimpleNamespace(worktrees=[tree], lanes=module.LaneRead([]))

        keep = module.check_merged(repo, world, tree)

        self.assertEqual(keep.code, module.CANNOT_CHECK)
        self.lab.git(self.lab.main, "branch", "-f", "probe", unmerged)
        deletion = load_lib_module("worktree_branches").delete_branch(repo, "probe")
        self.assertTrue(deletion.failure.startswith("git merge-base failed"), deletion.failure)
        self.assertIn("probe", self.lab.branches())

    def test_delete_branch_asks_the_live_checkout_branch_not_the_start_up_hash(self):
        self.lab.git(self.lab.main, "checkout", "-q", "-b", "bench-base")
        self.lab.commit(self.lab.main, "bench.txt")
        stale_hash = self.lab.tip("bench-base")
        self.lab.git(self.lab.main, "branch", "feature/old-lane", stale_hash)
        self.lab.git(self.lab.main, "reset", "-q", "--hard", "main")
        module = load_script_module()
        repo = module.Repo(
            str(self.lab.main),
            "main",
            "origin/main",
            self.lab.tip("main"),
            str(self.lab.main),
            "bench-base",
            stale_hash,
        )

        deletion = load_lib_module("worktree_branches").delete_branch(repo, "feature/old-lane")

        self.assertIn("is not on", deletion.failure)
        self.assertIn("feature/old-lane", self.lab.branches())

    def test_a_tree_at_the_checkout_branch_tip_is_kept_and_its_branch_survives(self):
        self.lab.git(self.lab.main, "checkout", "-q", "-b", "bench-base")
        self.lab.commit(self.lab.main, "bench.txt")
        fresh = self.lab.lane("lane-fresh", commits=0)

        applied = self.lab.prune("--apply")

        self.assert_kept_and_untouched(fresh, "feature/lane-fresh", applied, "0 commits not on origin/main")
        self.assertIn("nor on bench-base", line_of(applied, fresh))

    def test_delete_branch_refuses_a_branch_at_the_checkout_branch_tip(self):
        self.lab.git(self.lab.main, "checkout", "-q", "-b", "bench-base")
        self.lab.commit(self.lab.main, "bench.txt")
        self.lab.git(self.lab.main, "branch", "feature/cut-from-bench", "bench-base")
        repo = load_script_module().Repo(
            str(self.lab.main),
            "main",
            "origin/main",
            self.lab.tip("main"),
            str(self.lab.main),
            "bench-base",
            self.lab.tip("bench-base"),
        )

        deletion = load_lib_module("worktree_branches").delete_branch(repo, "feature/cut-from-bench")

        self.assertIn("is not on", deletion.failure)
        self.assertIn("feature/cut-from-bench", self.lab.branches())

    def test_the_list_header_names_the_checkout_branch_when_it_is_a_second_target(self):
        self.working_branch_lab()

        listed = self.lab.prune()

        self.assertTrue(listed.stdout.startswith("compare ref: origin/main ("), listed.stdout)
        self.assertIn("also merged into: bench-base\n", listed.stdout)

    def test_a_dirty_worktree_merged_into_the_checked_out_branch_is_kept(self):
        merged, _unmerged = self.working_branch_lab()
        (merged / "scratch.txt").write_text("dirty\n")

        applied = self.lab.prune("--apply")

        self.assertTrue(merged.exists())
        self.assertTrue(line_of(applied, merged).startswith("keep"), line_of(applied, merged))
        self.assertIn("uncommitted changes", line_of(applied, merged))
        self.assertIn("feature/lane-a", self.lab.branches())

    def test_a_lane_is_kept_without_a_second_ref_when_the_main_checkout_is_detached(self):
        _merged, unmerged = self.working_branch_lab()
        self.lab.git(self.lab.main, "checkout", "-q", "--detach")

        applied = self.lab.prune("--apply")

        self.assert_kept_and_untouched(unmerged, "feature/lane-b", applied, "commits not on origin/main")
        self.assertIn("3 commits not on origin/main; a squash", line_of(applied, unmerged))

    def test_branch_mode_does_not_delete_a_branch_merged_only_into_the_checked_out_branch(self):
        self.lab.git(self.lab.main, "checkout", "-q", "-b", "bench-base")
        self.lab.commit(self.lab.main, "bench.txt")
        self.lab.git(self.lab.main, "branch", "feature/behind-bench", "bench-base")

        applied = self.lab.prune("--branches", "--apply")

        self.assertEqual(applied.returncode, 0, applied.stdout + applied.stderr)
        self.assertIn("feature/behind-bench", self.lab.branches())


class LinkedIntegrationMergeTest(PruneTestCase):
    """The main checkout is on main; an integration branch is checked out in a linked worktree."""

    def integration_lab(self):
        integration = self.root / "integration"
        self.lab.git(self.lab.main, "worktree", "add", "-q", "-b", "integration", str(integration))
        return integration

    def merge_into_integration(self, integration, branch):
        self.lab.git(integration, "merge", "-q", "--no-ff", "--no-edit", branch)

    def test_a_worktree_merged_into_a_linked_worktree_branch_is_removed_with_its_branch(self):
        integration = self.integration_lab()
        base_commit = self.lab.tip("integration")
        lane = self.lab.lane("lane-a")
        self.lab.open_lane("lane-a", lane, base_commit=base_commit, base_branch="integration")
        self.merge_into_integration(integration, "feature/lane-a")

        unpushed = json.loads(self.lab.prune("--check", str(lane), "--lane", "lane-a").stdout)
        self.lab.git(integration, "push", "-q", "origin", "integration")
        checked = json.loads(self.lab.prune("--check", str(lane), "--lane", "lane-a").stdout)
        removed = self.lab.prune("--remove", str(lane), "--lane", "lane-a")

        self.assertEqual((unpushed["verdict"], unpushed["code"]), ("keep", "not pushed"))
        self.assertEqual(checked["verdict"], "remove", checked)
        self.assertEqual(removed.returncode, 0, removed.stdout + removed.stderr)
        self.assertFalse(lane.exists(), removed.stdout + removed.stderr)
        self.assertNotIn("feature/lane-a", self.lab.branches())
        self.assertTrue(integration.exists())

    def test_a_plain_worktree_descending_from_linked_integration_keeps_integration_while_recorded_lane_credits_it(self):
        integration = self.integration_lab()
        self.lab.commit(integration, "integration.txt")
        base_commit = self.lab.tip("integration")
        plain_child = self.lab.lane("plain-child", commits=0)
        self.lab.git(plain_child, "reset", "-q", "--hard", "integration")
        self.lab.commit(plain_child, "child.txt")

        recorded = self.lab.lane("lane-a", commits=0)
        self.lab.git(recorded, "reset", "-q", "--hard", "integration")
        self.lab.commit(recorded, "lane-a.txt")
        self.lab.open_lane("lane-a", recorded, base_commit=base_commit, base_branch="integration")
        self.merge_into_integration(integration, "feature/lane-a")
        self.lab.git(integration, "push", "-q", "origin", "integration")

        applied = self.lab.prune("--apply")
        self.assert_kept_and_untouched(integration, "integration", applied, "commits not on origin/main")

        removed = self.lab.prune("--remove", str(recorded), "--lane", "lane-a")
        self.assertEqual(removed.returncode, 0, removed.stdout + removed.stderr)
        self.assertFalse(recorded.exists())
        self.assertNotIn("feature/lane-a", self.lab.branches())
        self.assertTrue(integration.exists())

    def test_a_fresh_lane_cut_from_the_linked_worktree_branch_is_kept(self):
        integration = self.integration_lab()
        self.lab.commit(integration, "integration.txt")
        fresh = self.lab.lane("lane-fresh", commits=0)
        self.lab.git(fresh, "reset", "-q", "--hard", "integration")

        applied = self.lab.prune("--apply")

        self.assert_kept_and_untouched(fresh, "feature/lane-fresh", applied, "commits not on origin/main")
        self.assertNotIn("nor on feature/lane-fresh", line_of(applied, fresh))

    def test_the_branch_delete_after_a_removal_counts_a_linked_worktree_branch(self):
        integration = self.integration_lab()
        self.lab.lane("lane-a")
        self.merge_into_integration(integration, "feature/lane-a")
        self.lab.git(self.lab.main, "worktree", "remove", str(self.lab.root / "lane-a"))
        module = load_script_module()
        repo = module.Repo(str(self.lab.main), "main", "origin/main", self.lab.tip("main"), str(self.lab.main))
        linked = module.list_worktrees(str(self.lab.main))[1:]

        deletion = load_lib_module("worktree_branches").delete_branch(repo, "feature/lane-a", linked)

        self.assertIsNone(deletion.failure)
        self.assertNotIn("feature/lane-a", self.lab.branches())

    def test_a_lane_is_not_merged_into_its_own_branch_after_it_commits_again(self):
        module = load_script_module()
        lane = self.lab.lane("lane-a")
        old_head = self.lab.tip("feature/lane-a")
        self.lab.commit(lane, "more.txt")
        repo = module.Repo(str(self.lab.main), "main", "origin/main", self.lab.tip("main"), str(self.lab.main))
        world = types.SimpleNamespace(worktrees=module.list_worktrees(str(self.lab.main)), lanes=module.LaneRead([]))
        tree = module.Worktree(path=str(lane), head=old_head, branch="feature/lane-a")

        keep = module.check_merged(repo, world, tree)

        self.assertEqual(keep.code, module.NOT_MERGED)

    def test_an_integration_tree_with_an_open_child_lane_is_kept(self):
        integration = self.integration_lab()
        self.lab.commit(integration, "integration.txt")
        child = self.lab.lane("lane-child", commits=0)
        self.lab.git(child, "reset", "-q", "--hard", "integration")
        self.lab.commit(child, "child.txt")
        self.lab.open_lane("lane-child", child)

        applied = self.lab.prune("--apply")

        self.assert_kept_and_untouched(integration, "integration", applied, "commits not on origin/main")
        self.assert_kept_and_untouched(child, "feature/lane-child", applied, "lane lane-child is open")

    def test_a_stacked_parent_with_an_open_child_lane_is_kept(self):
        parent = self.lab.lane("lane-parent")
        child = self.lab.lane("lane-child", commits=0)
        self.lab.git(child, "reset", "-q", "--hard", "feature/lane-parent")
        self.lab.commit(child, "child.txt")
        self.lab.open_lane("lane-child", child)

        applied = self.lab.prune("--apply")

        self.assert_kept_and_untouched(parent, "feature/lane-parent", applied, "commits not on origin/main")
        self.assert_kept_and_untouched(child, "feature/lane-child", applied, "lane lane-child is open")

    def test_a_linked_branch_gives_no_credit_when_the_lane_list_cannot_be_read(self):
        integration = self.integration_lab()
        lane = self.lab.lane("lane-a")
        self.merge_into_integration(integration, "feature/lane-a")
        self.lab.env["HERDR_LANES_CLI"] = str(self.root / "missing-lanes.py")

        checked = json.loads(self.lab.prune("--check", str(lane)).stdout)

        self.assertEqual(checked["verdict"], "keep", checked)
        self.assertEqual(checked["code"], "cannot check", checked)
        self.assertIn("the lane list could not be read", checked["reason"])

    def test_apply_keeps_a_linked_lane_when_the_lane_list_cannot_be_read(self):
        integration = self.integration_lab()
        lane = self.lab.lane("lane-a")
        self.merge_into_integration(integration, "feature/lane-a")
        self.lab.env["HERDR_LANES_CLI"] = str(self.root / "missing-lanes.py")

        self.lab.prune("--apply")

        self.assertTrue(lane.exists())
        self.assertIn("feature/lane-a", self.lab.branches())

    def test_apply_keeps_the_branch_when_the_lane_list_fails_after_the_tree_is_removed(self):
        integration = self.integration_lab()
        lane = self.lab.lane("lane-a")
        self.merge_into_integration(integration, "feature/lane-a")
        self.lab.git(integration, "push", "-q", "origin", "integration")
        counter = self.root / "lanes-calls"
        stub = self.root / "stub-fails-late.py"
        stub.write_text(
            "import json, pathlib, sys\n"
            f"counter = pathlib.Path({str(counter)!r})\n"
            "calls = int(counter.read_text()) if counter.exists() else 0\n"
            "counter.write_text(str(calls + 1))\n"
            "if calls >= 2:\n"
            "    sys.exit(1)\n"
            f"print(json.dumps({{'lanes': [{{'name': 'lane-a', 'worktree': {str(lane)!r}, "
            "'base_branch': 'integration'}]}))\n"
        )
        self.lab.env["HERDR_LANES_CLI"] = str(stub)

        removed = self.lab.prune("--remove", str(lane), "--lane", "lane-a")

        self.assertFalse(lane.exists(), removed.stdout + removed.stderr)
        self.assertIn("feature/lane-a", self.lab.branches())
        self.assertIn("branch feature/lane-a kept (not merged)", removed.stdout)

    def test_apply_removes_a_merged_tree_without_force(self):
        lane = self.lab.merged_lane("lane-a")
        self.add_plan_file(lane, "lane-a")
        git_log = self.root / "git-calls.log"
        write_stub(self.lab.bin_dir / "git", STUB_GIT_LOGGING_CALLS)
        self.lab.env.update({"GIT_LOG": str(git_log), "REAL_GIT": REAL_GIT})

        self.lab.prune("--apply")

        removals = [call for call in git_log.read_text().splitlines() if "worktree remove" in call]
        self.assertTrue(removals, "no worktree remove call was logged")
        for call in removals:
            self.assertNotIn("--force", call)

    def test_delete_plan_files_refuses_a_nested_repo_entry_and_deletes_nothing(self):
        module = load_script_module()
        lane = self.lab.lane("lane-a")
        plan_file = self.add_plan_file(lane, "lane-a")
        tree = module.Worktree(path=str(lane), branch="feature/lane-a")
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

    def test_a_detached_integration_worktree_is_not_a_merge_target(self):
        integration = self.integration_lab()
        lane = self.lab.lane("lane-a")
        self.merge_into_integration(integration, "feature/lane-a")
        self.lab.git(integration, "checkout", "-q", "--detach")

        applied = self.lab.prune("--apply")

        self.assert_kept_and_untouched(lane, "feature/lane-a", applied, "commits not on origin/main")

    def test_an_unborn_linked_worktree_is_not_a_merge_target(self):
        lane = self.lab.lane("lane-a")
        orphan = self.root / "orphan"
        self.lab.git(self.lab.main, "worktree", "add", "-q", "--orphan", "-b", "orphan", str(orphan))

        applied = self.lab.prune("--apply")

        self.assert_kept_and_untouched(lane, "feature/lane-a", applied, "commits not on origin/main")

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
