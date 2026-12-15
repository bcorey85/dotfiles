"""--remove verb tests for herdr-worktree-prune."""

import contextlib
import io
import os
import re
import shutil
import subprocess
import time
import unittest
from unittest import mock

from herdr_worktree_prune_fixture import (
    HERDR_WORKTREE_PRUNE,
    REAL_GIT,
    STUB_GIT_FAILING_ONE_REMOVAL,
    STUB_GIT_MOVING_ONE_BRANCH,
    STUB_GIT_SLOW_LS_REMOTE,
    PruneTestCase,
    load_lib_module,
    load_script_module,
)
from stubs import write_stub


class RemoveVerbTest(PruneTestCase):
    def remove(self, tree, *extra, env=None):
        return self.lab.prune("--remove", str(tree), *extra, env=env)

    def pushed_lane(self, name):
        tree = self.lab.lane(name)
        self.lab.git(tree, "push", "-q", "origin", f"feature/{name}")
        return tree

    def stub_slow_ls_remote(self):
        """`git ls-remote` writes $STATE_DIR/asked, then waits for $STATE_DIR/proceed before it runs."""
        write_stub(self.lab.bin_dir / "git", STUB_GIT_SLOW_LS_REMOTE)
        self.lab.env.update({"REAL_GIT": REAL_GIT})

    def remove_while_origin_is_slow(self, tree, during):
        """Run --remove on `tree`; `during` runs once git is asking origin; returns the finished process."""
        self.stub_slow_ls_remote()
        running = subprocess.Popen(
            [str(HERDR_WORKTREE_PRUNE), "--remove", str(tree)],
            cwd=str(self.lab.main),
            env=self.lab.env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        self.addCleanup(running.kill)
        asked = self.lab.state_dir / "asked"
        deadline = time.monotonic() + 60
        while not asked.exists() and time.monotonic() < deadline:
            time.sleep(0.05)
        self.assertTrue(asked.exists(), "git ls-remote was never asked")
        during()
        (self.lab.state_dir / "proceed").write_text("")
        stdout, stderr = running.communicate(timeout=60)
        return subprocess.CompletedProcess(running.args, running.returncode, stdout, stderr)

    def test_a_process_that_enters_while_origin_is_asked_keeps_the_tree(self):
        tree = self.pushed_lane("lane-a")

        finished = self.remove_while_origin_is_slow(tree, lambda: self.hold_cwd(tree))

        self.assertEqual(finished.returncode, 1, finished.stdout)
        self.assertTrue(tree.exists())
        self.assertTrue(finished.stderr.startswith(f"kept {tree} (process running)"), finished.stderr)

    def test_a_commit_that_lands_while_origin_is_asked_keeps_the_tree(self):
        tree = self.pushed_lane("lane-a")

        finished = self.remove_while_origin_is_slow(tree, lambda: self.lab.commit(tree, "late.txt"))

        self.assertEqual(finished.returncode, 1, finished.stdout)
        self.assertTrue(tree.exists())
        self.assertTrue(finished.stderr.startswith(f"kept {tree} (not pushed)"), finished.stderr)

    def test_remove_leaves_every_other_merged_tree(self):
        named = self.lab.merged_lane("lane-a")
        other = self.lab.merged_lane("lane-b")
        self.lab.git(named, "push", "-q", "origin", "feature/lane-a")
        self.lab.git(other, "push", "-q", "origin", "feature/lane-b")

        finished = self.remove(named)

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertFalse(named.exists())
        self.assertTrue(other.exists())
        self.assertIn("feature/lane-b", self.lab.branches())

    def test_a_pushed_unmerged_tree_is_removed_and_its_branch_kept(self):
        tree = self.pushed_lane("lane-a")

        finished = self.remove(tree)

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertFalse(tree.exists())
        self.assertRegex(
            finished.stdout,
            rf"(?m)^removed {re.escape(str(tree))}  \[feature/lane-a\]  "
            r"\d+(\.\d)? (B|KiB|MiB|GiB|TiB)$",
        )
        self.assertIn("branch feature/lane-a kept (not merged)", finished.stdout)
        self.assertIn("feature/lane-a", self.lab.branches())

    def test_a_merged_pushed_tree_is_removed_with_its_branch(self):
        tree = self.lab.merged_lane("lane-a")

        finished = self.remove(tree)

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertFalse(tree.exists())
        self.assertIn("deleted branch feature/lane-a", finished.stdout)
        self.assertNotIn("feature/lane-a", self.lab.branches())

    def test_an_unpushed_tree_is_kept_with_the_reason_on_stderr(self):
        tree = self.lab.lane("lane-a")

        finished = self.remove(tree)

        self.assertEqual(finished.returncode, 1)
        self.assertTrue(tree.exists())
        self.assertEqual(finished.stderr.strip(), f"kept {tree} (not pushed): 1 commits not on any branch of origin")

    def test_apply_still_keeps_a_pushed_unmerged_tree(self):
        tree = self.pushed_lane("lane-a")

        applied = self.lab.prune("--apply")

        self.assert_kept_and_untouched(tree, "feature/lane-a", applied, "commits not on origin/main")

    def test_the_named_lane_entry_is_waived_and_another_keeps_the_tree(self):
        tree = self.pushed_lane("lane-a")
        self.lab.open_lane("lane-a", tree)

        without = self.remove(tree)
        self.assertEqual(without.returncode, 1)
        self.assertIn("lane lane-a is open; herdr-lane-resume --close lane-a closes it", without.stderr)

        named = self.remove(tree, "--lane", "lane-a")
        self.assertEqual(named.returncode, 0, named.stderr)
        self.assertFalse(tree.exists())

    def test_a_same_named_entry_for_an_enclosing_path_keeps_the_tree(self):
        outer = self.root / "outer"
        outer.mkdir()
        tree = outer / "inner"
        self.lab.git(self.lab.main, "worktree", "add", "-q", "-b", "feature/inner", str(tree))
        self.lab.commit(tree, "inner.txt")
        self.lab.git(tree, "push", "-q", "origin", "feature/inner")
        self.lab.lanes(
            "add",
            "--name",
            "inner",
            "--worktree",
            str(outer),
            "--main-checkout",
            str(self.lab.main),
            "--branch",
            "feature/inner",
        )

        finished = self.remove(tree, "--lane", "inner")

        self.assertEqual(finished.returncode, 1)
        self.assertIn("(open lane): it lies inside open lane inner's worktree; close inner first", finished.stderr)
        self.assertTrue(tree.exists())

    def test_two_entries_on_one_path_keep_the_tree_in_both_orders(self):
        for first, second in (("lane-a", "other"), ("other", "lane-a")):
            with self.subTest(first):
                tree = self.pushed_lane(f"t-{first}-{second}")
                for name in (first, second):
                    self.lab.lanes(
                        "add",
                        "--name",
                        name,
                        "--worktree",
                        str(tree),
                        "--main-checkout",
                        str(self.lab.main),
                        "--branch",
                        "feature/x",
                    )

                finished = self.remove(tree, "--lane", "lane-a")

                self.assertEqual(finished.returncode, 1, finished.stderr)
                self.assertIn(
                    "lane other also names this worktree; remove its entry (lanes.py remove other) first",
                    finished.stderr,
                )
                self.assertTrue(tree.exists())
                for name in (first, second):
                    self.lab.lanes("remove", name)

    def test_an_unreadable_lane_list_is_cannot_check(self):
        tree = self.pushed_lane("lane-a")
        env = {**self.lab.env, "HERDR_LANES_CLI": str(self.root / "missing.py")}

        for extra in ((), ("--lane", "lane-a")):
            with self.subTest(extra):
                finished = self.remove(tree, *extra, env=env)

                self.assertEqual(finished.returncode, 1)
                self.assertIn("(cannot check)", finished.stderr)
                self.assertTrue(tree.exists())

    def test_trees_git_or_the_close_rules_refuse_are_kept(self):
        def locked(tree):
            self.lab.git(self.lab.main, "worktree", "lock", "--reason", "busy", str(tree))

        def detached(tree):
            self.lab.git(tree, "checkout", "-q", "--detach")

        def stashed(tree):
            (tree / f"{tree.name}-0.txt").write_text("changed\n")
            self.lab.git(tree, "stash")

        def nested(tree):
            self.lab.git(self.root, "init", "-q", str(tree / "nested"))

        def dirty(tree):
            (tree / "lane-dirty-0.txt").write_text("changed\n")

        def ignored_nested(tree):
            self.lab.commit(tree, ".gitignore", "vendor/\n")
            self.lab.git(tree, "push", "-q", "origin", f"feature/{tree.name}")
            self.lab.git(self.root, "init", "-q", str(tree / "vendor"))

        def submodule(tree):
            sub = self.root / "sub"
            self.lab.git(self.root, "init", "-q", "-b", "main", str(sub))
            self.lab.commit(sub, "s.txt")
            self.lab.git(tree, "-c", "protocol.file.allow=always", "submodule", "add", "-q", str(sub), "subm")
            self.lab.git(tree, "commit", "-q", "-m", "add submodule")
            self.lab.git(tree, "push", "-q", "origin", f"feature/{tree.name}")
            (tree / "subm" / "dirty.txt").write_text("uncommitted\n")

        def main_checkout(tree):
            return self.lab.main

        def folder_gone(tree):
            shutil.rmtree(tree)

        rows = (
            ("main", main_checkout, "main checkout"),
            ("folder-gone", folder_gone, "folder gone"),
            ("locked", locked, "locked"),
            ("detached", detached, "detached"),
            ("stashed", stashed, "stash entry"),
            ("untracked-repo", nested, "uncommitted changes"),
            ("dirty", dirty, "uncommitted changes"),
            ("ignored-nested", ignored_nested, "nested repo"),
            ("submodule", submodule, "submodule"),
        )
        for name, prepare, code in rows:
            with self.subTest(name):
                tree = self.pushed_lane(f"lane-{name}")
                tree = prepare(tree) or tree

                finished = self.remove(tree)

                self.assertEqual(finished.returncode, 1, finished.stdout)
                self.assertEqual(tree.exists(), name != "folder-gone")
                self.assertTrue(finished.stderr.startswith(f"kept {tree} ({code}): "), finished.stderr)

    def test_a_tree_on_the_default_branch_is_kept(self):
        self.lab.git(self.lab.main, "checkout", "-q", "-b", "scratch")
        tree = self.root / "on-default"
        self.lab.git(self.lab.main, "worktree", "add", "-q", str(tree), "main")

        finished = self.remove(tree)

        self.assertEqual(finished.returncode, 1)
        self.assertTrue(tree.exists())
        self.assertTrue(finished.stderr.startswith(f"kept {tree} (default branch): "), finished.stderr)

    def test_a_label_workspace_is_kept_with_and_without_tuios(self):
        tree = self.pushed_lane("lane-a")
        self.lab.set_workspaces([{"label": "lane-a"}])
        reason = f"kept {tree} (herdr workspace): herdr workspace 'lane-a' carries this folder's name"

        for name, env in (("herdr", None), ("tuios", {**self.lab.env, "TUIOS_SOCKET": "/x"})):
            with self.subTest(name):
                finished = self.remove(tree, env=env)

                self.assertEqual(finished.returncode, 1)
                self.assertTrue(finished.stderr.startswith(reason), finished.stderr)
                self.assertNotIn("kept ", finished.stdout)
                self.assertTrue(tree.exists())

    def test_a_workspace_with_a_checkout_path_on_the_tree_keeps_it(self):
        tree = self.pushed_lane("lane-a")
        self.lab.set_workspaces([{"label": "elsewhere", "worktree": {"checkout_path": str(tree)}}])

        finished = self.remove(tree)

        self.assertEqual(finished.returncode, 1)
        reason = f"kept {tree} (herdr workspace): herdr workspace 'elsewhere' is on this tree"
        self.assertTrue(finished.stderr.startswith(reason), finished.stderr)
        self.assertNotIn("kept ", finished.stdout)
        self.assertTrue(tree.exists())

    def test_a_herdr_list_that_does_not_answer_keeps_the_tree(self):
        tree = self.pushed_lane("lane-a")
        (self.lab.state_dir / "fail").write_text("")

        finished = self.remove(tree)

        self.assertEqual(finished.returncode, 1)
        self.assertIn("(cannot check)", finished.stderr)
        self.assertTrue(tree.exists())
        self.assertIn("note: herdr workspaces and agents were not checked", finished.stdout)
        self.assertNotIn("note:", finished.stderr)
        self.assertNotIn("kept ", finished.stdout)

    def test_a_caller_inside_the_tree_keeps_it(self):
        tree = self.pushed_lane("lane-a")

        finished = self.lab.prune("--remove", str(tree), cwd=tree)

        self.assertEqual(finished.returncode, 1, finished.stdout)
        self.assertIn("the command runs from this worktree", finished.stderr)
        self.assertTrue(tree.exists())

    def test_a_refused_git_removal_prints_failed_on_stderr_and_keeps_the_tree_and_branch(self):
        tree = self.lab.merged_lane("lane-a")
        write_stub(self.lab.bin_dir / "git", STUB_GIT_FAILING_ONE_REMOVAL)
        self.lab.env.update({"FAIL_PATH": str(tree), "REAL_GIT": REAL_GIT})

        finished = self.remove(tree)

        self.assertEqual(finished.returncode, 1)
        self.assertIn(f"failed  {tree}: git worktree remove refused", finished.stderr)
        self.assertIn("fatal: simulated removal failure", finished.stderr)
        self.assertNotIn("failed", finished.stdout)
        self.assertTrue(tree.exists())
        self.assertIn("feature/lane-a", self.lab.branches())

    def test_wait_lets_a_holder_leave(self):
        leaving = self.pushed_lane("lane-leaving")
        holder = subprocess.Popen(["sleep", "2"], cwd=str(leaving))
        self.addCleanup(holder.wait)

        finished = self.remove(leaving, "--wait", "30")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertFalse(leaving.exists())

    def test_wait_gives_up_on_a_holder_that_stays(self):
        staying = self.pushed_lane("lane-staying")
        self.hold_cwd(staying)

        finished = self.remove(staying, "--wait", "1")

        self.assertEqual(finished.returncode, 1)
        self.assertTrue(staying.exists())
        self.assertTrue(finished.stderr.startswith(f"kept {staying} (process running): "), finished.stderr)

    def test_without_wait_a_holder_keeps_the_tree(self):
        tree = self.pushed_lane("lane-a")
        self.hold_cwd(tree)

        finished = self.remove(tree)

        self.assertEqual(finished.returncode, 1)
        self.assertTrue(tree.exists())
        self.assertTrue(finished.stderr.startswith(f"kept {tree} (process running): "), finished.stderr)

    def remove_in_process(self, tree, **replaced):
        """`--remove <tree> --wait 60` run in this process from the main checkout with the named script attributes
        replaced: (exit code, stderr)."""
        module = load_script_module()
        previous_folder = os.getcwd()
        self.addCleanup(os.chdir, previous_folder)
        os.chdir(self.lab.main)
        stderr_bytes = io.BytesIO()
        stderr = io.TextIOWrapper(stderr_bytes, encoding="utf-8", write_through=True)
        with contextlib.ExitStack() as stack:
            stack.enter_context(mock.patch.dict(os.environ, self.lab.env))
            for name, replacement in replaced.items():
                stack.enter_context(mock.patch.object(module, name, replacement))
            stack.enter_context(contextlib.redirect_stderr(stderr))
            stack.enter_context(contextlib.redirect_stdout(io.TextIOWrapper(io.BytesIO(), encoding="utf-8")))
            returned = module.main(["--remove", str(tree), "--wait", "60"])
        return returned, stderr_bytes.getvalue().decode()

    def test_a_tree_dirtied_during_the_wait_is_kept(self):
        tree = self.pushed_lane("lane-a")
        calls = []

        def dirty_the_tree_while_waiting(tree_path, seconds):
            calls.append((tree_path, seconds))
            (tree / "late.txt").write_text("late\n")

        returned, written = self.remove_in_process(tree, wait_for_processes_to_leave=dirty_the_tree_while_waiting)

        self.assertEqual(len(calls), 1)
        self.assertEqual(returned, 1, written)
        self.assertTrue(written.startswith(f"kept {tree} (uncommitted changes): "), written)
        self.assertTrue((tree / "late.txt").exists())

    def test_a_tree_that_vanishes_during_the_wait_exits_1_and_says_the_entry_is_gone(self):
        tree = self.pushed_lane("lane-a")

        def remove_the_tree_while_waiting(tree_path, seconds):
            self.lab.git(self.lab.main, "worktree", "remove", "--force", str(tree))

        returned, written = self.remove_in_process(tree, wait_for_processes_to_leave=remove_the_tree_while_waiting)

        self.assertEqual(returned, 1, written)
        self.assertIn("the worktree entry is gone", written)

    def test_an_unreadable_process_list_ends_the_wait_and_keeps_the_tree_as_unchecked(self):
        tree = self.pushed_lane("lane-a")
        processes = load_lib_module("worktree_processes")
        with (
            mock.patch.object(processes, "read_processes", return_value=None) as read,
            mock.patch.object(processes.time, "sleep", side_effect=AssertionError("slept")),
        ):
            processes.wait_for_processes_to_leave(str(tree), 60)
        read.assert_called_once()

        with mock.patch.object(processes, "read_processes") as read:
            processes.wait_for_processes_to_leave(str(tree), 0)
        read.assert_not_called()

        returned, written = self.remove_in_process(tree, read_processes=lambda: None)

        self.assertEqual(returned, 1, written)
        self.assertTrue(written.startswith(f"kept {tree} (cannot check): "), written)
        self.assertTrue(tree.exists())

    def test_an_undeletable_branch_warns_on_stderr_and_still_exits_0(self):
        tree = self.lab.merged_lane("lane-a")
        stub_dir = self.root / "git-bin"
        stub_dir.mkdir()
        write_stub(stub_dir / "git", STUB_GIT_MOVING_ONE_BRANCH)
        env = {
            **self.lab.env,
            "PATH": f"{stub_dir}{os.pathsep}{self.lab.env['PATH']}",
            "REAL_GIT": REAL_GIT,
            "MOVE_BRANCH": "feature/lane-a",
            "MOVE_TO": self.lab.root_commit(),
        }

        finished = self.remove(tree, env=env)

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertFalse(tree.exists())
        self.assertIn("warning: branch feature/lane-a stays:", finished.stderr)

    def test_a_path_that_is_no_worktree_exits_1(self):
        missing = self.remove(self.root / "nowhere")
        self.assertEqual(missing.returncode, 1)
        self.assertIn("is not a worktree of this repository", missing.stderr)
        self.assertNotIn("delete the leftover folder", missing.stderr)

    def test_a_removal_that_stopped_part_way_names_the_leftover_folder_on_the_rerun(self):
        tree = self.lab.lane("lane-a")
        self.lab.commit(tree, ".gitignore", "vendor/\n")
        self.lab.git(tree, "push", "-q", "origin", "feature/lane-a")
        vendor = tree / "vendor"
        vendor.mkdir()
        (vendor / "kept.txt").write_text("x\n")
        vendor.chmod(0o555)
        self.addCleanup(vendor.chmod, 0o755)

        first = self.remove(tree)
        second = self.remove(tree)

        self.assertEqual(first.returncode, 1, first.stderr)
        self.assertEqual(second.returncode, 1)
        self.assertIn(
            "is not a worktree of this repository; if a removal stopped part way, delete the leftover "
            "folder by hand, then rerun",
            second.stderr,
        )

    def test_untracked_plan_files_follow_the_merged_rule(self):
        pushed = self.pushed_lane("lane-pushed")
        pushed_plan_file = self.add_plan_file(pushed, "lane-pushed", name="spec.md")
        kept = self.remove(pushed)
        self.assertEqual(kept.returncode, 1)
        self.assertIn("uncommitted changes", kept.stderr)
        self.assertTrue(pushed.exists())
        self.assertTrue(pushed_plan_file.exists())

        merged = self.lab.merged_lane("lane-merged")
        self.add_plan_file(merged, "lane-merged", name="spec.md")
        removed = self.remove(merged)
        self.assertEqual(removed.returncode, 0, removed.stderr)
        self.assertFalse(merged.exists())
        self.assertIn("deleted plan files: docs/plans/lane-merged/spec.md", removed.stdout)

    def test_the_removed_line_comes_before_the_deleted_plan_files_line(self):
        tree = self.lab.merged_lane("lane-a")
        self.lab.open_lane("lane-a", tree, base_commit=self.lab.root_commit())
        self.add_plan_file(tree, "lane-a")

        removed = self.remove(tree, "--lane", "lane-a")

        self.assertEqual(removed.returncode, 0, removed.stderr)
        lines = removed.stdout.splitlines()
        removed_at = next(number for number, line in enumerate(lines) if line.startswith(f"removed {tree}"))
        self.assertEqual(lines[removed_at + 1], "deleted plan files: docs/plans/lane-a/00-ticket.md")

    def test_a_removal_without_plan_files_prints_no_deleted_plan_files_line(self):
        tree = self.lab.merged_lane("lane-a")

        removed = self.remove(tree)

        self.assertEqual(removed.returncode, 0, removed.stderr)
        self.assertNotIn("deleted plan files", removed.stdout)

    def test_a_lane_with_no_commit_of_its_own_keeps_its_plan_file_on_close(self):
        tree = self.lab.lane("lane-a", commits=0)
        self.lab.open_lane("lane-a", tree, base_commit=self.lab.tip("feature/lane-a"))
        plan_file = self.add_plan_file(tree, "lane-a")

        kept = self.remove(tree, "--lane", "lane-a")

        self.assertEqual(kept.returncode, 1, kept.stdout)
        self.assertIn("uncommitted changes", kept.stderr)
        self.assertTrue(tree.exists())
        self.assertTrue(plan_file.exists())

    def test_a_pushed_unmerged_lane_keeps_its_ignored_plan_file_on_close(self):
        tree = self.pushed_lane("lane-a")
        (self.lab.main / ".git" / "info" / "exclude").write_text("/docs/plans/\n")
        plan_file = self.add_plan_file(tree, "lane-a")

        kept = self.remove(tree)

        self.assertEqual(kept.returncode, 1, kept.stdout)
        self.assertIn("uncommitted changes", kept.stderr)
        self.assertTrue(tree.exists())
        self.assertTrue(plan_file.exists())

    def test_a_merged_lane_keeps_an_ignored_plan_file_under_another_slug_on_close(self):
        tree = self.lab.merged_lane("lane-a")
        (self.lab.main / ".git" / "info" / "exclude").write_text("/docs/plans/\n")
        plan_file = self.add_plan_file(tree, "other-slug")

        kept = self.remove(tree)

        self.assertEqual(kept.returncode, 1, kept.stdout)
        self.assertTrue(tree.exists())
        self.assertTrue(plan_file.exists())

    def test_a_lane_that_only_fast_forwarded_keeps_its_plan_file_on_close(self):
        tree = self.lab.lane("lane-a", commits=0)
        base = self.lab.tip("feature/lane-a")
        self.lab.open_lane("lane-a", tree, base_commit=base)
        self.lab.commit(self.lab.main, "newer.txt")
        self.lab.git(self.lab.main, "push", "-q", "origin", self.lab.default)
        self.lab.git(tree, "merge", "-q", "--ff-only", f"origin/{self.lab.default}")
        plan_file = self.add_plan_file(tree, "lane-a")
        self.assertNotEqual(self.lab.tip("feature/lane-a"), base)

        kept = self.remove(tree, "--lane", "lane-a")

        self.assertEqual(kept.returncode, 1, kept.stdout)
        self.assertIn("uncommitted changes", kept.stderr)
        self.assertTrue(tree.exists())
        self.assertTrue(plan_file.exists())

    def test_a_lane_that_reset_its_only_commit_away_keeps_its_plan_file_on_close(self):
        tree = self.lab.lane("lane-a", commits=0)
        base = self.lab.tip("feature/lane-a")
        self.lab.open_lane("lane-a", tree, base_commit=base)
        plan_file = self.add_plan_file(tree, "lane-a")
        self.lab.git(tree, "add", "docs")
        self.lab.git(tree, "commit", "-q", "-m", "plan")
        self.lab.git(tree, "reset", "-q", "HEAD~1")
        self.lab.commit(self.lab.main, "newer.txt")
        self.lab.git(self.lab.main, "push", "-q", "origin", self.lab.default)
        self.lab.git(tree, "merge", "-q", "--ff-only", f"origin/{self.lab.default}")
        self.assertNotEqual(self.lab.tip("feature/lane-a"), base)

        kept = self.remove(tree, "--lane", "lane-a")

        self.assertEqual(kept.returncode, 1, kept.stdout)
        self.assertIn("uncommitted changes", kept.stderr)
        self.assertTrue(tree.exists())
        self.assertTrue(plan_file.exists())

    def test_a_merged_lane_with_commits_has_its_plan_file_deleted_on_close(self):
        tree = self.lab.merged_lane("lane-a")
        self.lab.open_lane("lane-a", tree, base_commit=self.lab.root_commit())
        plan_file = self.add_plan_file(tree, "lane-a")

        removed = self.remove(tree, "--lane", "lane-a")

        self.assertEqual(removed.returncode, 0, removed.stderr)
        self.assertFalse(plan_file.exists())
        self.assertFalse(tree.exists())

    def test_a_close_with_no_lane_entry_deletes_and_names_the_plan_file_of_a_merged_branch(self):
        tree = self.lab.merged_lane("lane-a")
        plan_file = self.add_plan_file(tree, "lane-a")

        removed = self.remove(tree)

        self.assertEqual(removed.returncode, 0, removed.stderr)
        self.assertFalse(plan_file.exists())
        self.assertIn("deleted plan files: docs/plans/lane-a/00-ticket.md", removed.stdout)

    def test_a_lane_entry_with_no_base_commit_keeps_the_plan_file_of_a_merged_branch(self):
        tree = self.lab.merged_lane("lane-a")
        self.lab.open_lane("lane-a", tree)
        plan_file = self.add_plan_file(tree, "lane-a")

        kept = self.remove(tree, "--lane", "lane-a")

        self.assertEqual(kept.returncode, 1, kept.stdout)
        self.assertIn("uncommitted changes", kept.stderr)
        self.assertTrue(plan_file.exists())


if __name__ == "__main__":
    unittest.main()
