"""Safety check tests (kept trees, lanes, processes, herdr, start-up) for herdr-worktree-prune."""

import json
import os
import types
import unittest
from unittest import mock

from herdr_worktree_prune_fixture import (
    STUB_LSOF,
    PruneTestCase,
    line_of,
    load_lib_module,
)
from stubs import write_stub

prune_eval = load_lib_module("worktree_prune_eval")
worktree_git = load_lib_module("worktree_git")


class KeptTreeTest(PruneTestCase):
    def test_a_keep_on_the_default_branch_checkout_names_only_the_compare_ref(self):
        tree = self.lab.lane("lane-a", commits=1)

        applied = self.lab.prune("--apply")

        self.assertIn("commits not on origin/main", line_of(applied, tree))
        self.assertNotIn("nor on", line_of(applied, tree))

    def test_a_squash_merged_branch_is_kept_with_its_commit_count(self):
        tree = self.lab.lane("lane-a", commits=1)
        self.lab.git(self.lab.main, "merge", "-q", "--squash", "feature/lane-a")
        self.lab.git(self.lab.main, "commit", "-q", "-m", "squash")
        self.lab.git(self.lab.main, "push", "-q", "origin", "main")

        applied = self.lab.prune("--apply")

        self.assert_kept_and_untouched(tree, "feature/lane-a", applied, "1 commits not on origin/main")
        self.assertIn("squash or rebase merge looks the same", line_of(applied, tree))

    def test_a_rebase_merged_branch_is_kept_with_its_commit_count(self):
        tree = self.lab.lane("lane-a", commits=2)
        # Main moves on first: a cherry-pick onto the commits' own parent would reuse their hashes.
        self.lab.commit(self.lab.main, "other.txt")
        self.lab.git(self.lab.main, "cherry-pick", "main..feature/lane-a")
        self.lab.git(self.lab.main, "push", "-q", "origin", "main")

        applied = self.lab.prune("--apply")

        self.assert_kept_and_untouched(tree, "feature/lane-a", applied, "2 commits not on origin/main")

    def test_a_merged_branch_with_one_new_commit_is_kept(self):
        tree = self.lab.merged_lane("lane-a")
        self.lab.commit(tree, "later.txt")

        applied = self.lab.prune("--apply")

        self.assert_kept_and_untouched(tree, "feature/lane-a", applied, "1 commits not on origin/main")

    def test_an_untracked_file_keeps_the_tree(self):
        tree = self.lab.merged_lane("lane-a")
        (tree / "scratch.txt").write_text("new\n")

        applied = self.lab.prune("--apply")

        self.assert_kept_and_untouched(tree, "feature/lane-a", applied, "uncommitted changes")
        self.assertTrue((tree / "scratch.txt").exists())

    def test_a_staged_change_keeps_the_tree(self):
        tree = self.lab.merged_lane("lane-a")
        (tree / "staged.txt").write_text("new\n")
        self.lab.git(tree, "add", "staged.txt")

        applied = self.lab.prune("--apply")

        self.assert_kept_and_untouched(tree, "feature/lane-a", applied, "uncommitted changes")

    def test_a_modified_tracked_file_keeps_the_tree(self):
        tree = self.lab.merged_lane("lane-a")
        (tree / "lane-a-0.txt").write_text("changed\n")

        applied = self.lab.prune("--apply")

        self.assert_kept_and_untouched(tree, "feature/lane-a", applied, "uncommitted changes")

    def _add_merged_submodule_lane(self, lane_name="lane-a", sub_name="subm"):
        sub = self.root / f"sub-{lane_name}"
        self.lab.git(self.root, "init", "-q", "-b", "main", str(sub))
        self.lab.commit(sub, "s.txt")
        tree = self.lab.lane(lane_name)
        self.lab.git(tree, "-c", "protocol.file.allow=always", "submodule", "add", "-q", str(sub), sub_name)
        self.lab.git(tree, "commit", "-q", "-m", f"add {sub_name}")
        self.lab.merge(f"feature/{lane_name}")
        return tree

    def test_a_submodule_keeps_the_tree_and_plain_worktree_remove_would_refuse_it(self):
        tree = self._add_merged_submodule_lane()
        (tree / "subm" / "dirty.txt").write_text("uncommitted\n")

        applied = self.lab.prune("--apply")

        self.assert_kept_and_untouched(tree, "feature/lane-a", applied, "holds a dirty submodule: subm")
        plain = self.lab.git(self.lab.main, "worktree", "remove", str(tree), check=False)
        self.assertNotEqual(plain.returncode, 0, "plain git worktree remove accepted a tree with a submodule")
        self.assertTrue(tree.exists())

    def test_an_initialized_clean_pinned_submodule_is_removable(self):
        tree = self._add_merged_submodule_lane()

        plain = self.lab.git(self.lab.main, "worktree", "remove", str(tree), check=False)
        self.assertNotEqual(plain.returncode, 0, "plain git worktree remove accepted a tree with a submodule")
        checked = json.loads(self.lab.prune("--check", str(tree)).stdout)
        self.assertEqual(checked["verdict"], "remove", checked)

        applied = self.lab.prune("--apply")
        self.assertEqual(applied.returncode, 0, applied.stdout + applied.stderr)
        self.assertFalse(tree.exists())
        self.assertNotIn("feature/lane-a", self.lab.branches())

    def test_a_shifted_or_stashed_submodule_keeps_the_tree(self):
        shifted = self._add_merged_submodule_lane("lane-shifted", "subm-shifted")
        self.lab.commit(shifted / "subm-shifted", "ahead.txt")
        stashed = self._add_merged_submodule_lane("lane-stashed", "subm-stashed")
        (stashed / "subm-stashed" / "s.txt").write_text("stashed\n")
        self.lab.git(stashed / "subm-stashed", "stash")

        applied = self.lab.prune("--apply")

        self.assert_kept_and_untouched(
            shifted, "feature/lane-shifted", applied, "holds a submodule not at pinned commit: subm-shifted"
        )
        self.assert_kept_and_untouched(
            stashed, "feature/lane-stashed", applied, "holds a submodule with stash entries: subm-stashed"
        )

    def test_empty_gitlinks_without_modules_dir_are_removable(self):
        commit_sha = self.lab.tip("main")
        self.lab.git(self.lab.main, "update-index", "--add", "--cacheinfo", f"160000,{commit_sha},empty-link")
        self.lab.git(self.lab.main, "commit", "-q", "-m", "track empty gitlink")
        self.lab.git(self.lab.main, "push", "-q", "origin", "main")
        tree = self.lab.merged_lane("lane-a")

        checked = json.loads(self.lab.prune("--check", str(tree)).stdout)
        self.assertEqual(checked["verdict"], "remove", checked)

        applied = self.lab.prune("--apply")
        self.assertEqual(applied.returncode, 0, applied.stdout + applied.stderr)
        self.assertFalse(tree.exists())
        self.assertNotIn("feature/lane-a", self.lab.branches())

    def test_an_untracked_nested_repo_keeps_the_tree(self):
        tree = self.lab.merged_lane("lane-a")
        self.lab.git(self.root, "init", "-q", str(tree / "nested"))

        applied = self.lab.prune("--apply")

        self.assert_kept_and_untouched(tree, "feature/lane-a", applied, "uncommitted changes")

    def test_an_ignored_nested_repo_keeps_the_tree(self):
        tree = self.lab.lane("lane-a")
        self.lab.commit(tree, ".gitignore", "vendor/\n")
        self.lab.merge("feature/lane-a")
        self.lab.git(self.root, "init", "-q", str(tree / "vendor"))

        applied = self.lab.prune("--apply")

        self.assert_kept_and_untouched(tree, "feature/lane-a", applied, "holds an ignored nested repository: vendor/")

    def test_a_repo_deeper_inside_an_ignored_folder_keeps_the_tree_and_names_its_folder(self):
        tree = self.lab.lane("lane-a")
        self.lab.commit(tree, ".gitignore", "vendor/\n")
        self.lab.merge("feature/lane-a")
        (tree / "vendor").mkdir()
        self.lab.git(self.root, "init", "-q", str(tree / "vendor" / "inner"))

        applied = self.lab.prune("--apply")

        self.assert_kept_and_untouched(
            tree, "feature/lane-a", applied, "holds an ignored nested repository: vendor/inner/"
        )
        self.assertTrue((tree / "vendor" / "inner" / ".git").exists())

    def test_an_ignored_folder_with_no_repo_and_an_ignored_file_do_not_keep_the_tree(self):
        tree = self.lab.lane("lane-a")
        self.lab.commit(tree, ".gitignore", "vendor/\nnotes.log\n")
        self.lab.merge("feature/lane-a")
        (tree / "vendor" / "deep" / "er").mkdir(parents=True)
        (tree / "vendor" / "deep" / "er" / "x.txt").write_text("ignored\n")
        (tree / "notes.log").write_text("ignored\n")

        listed = self.lab.prune()

        self.assertTrue(line_of(listed, tree).startswith("remove  "), listed.stdout)

    def test_a_locked_tree_is_kept_with_its_lock_reason(self):
        tree = self.lab.merged_lane("lane-a")
        self.lab.git(self.lab.main, "worktree", "lock", "--reason", "on a usb stick", str(tree))

        applied = self.lab.prune("--apply")

        self.assert_kept_and_untouched(tree, "feature/lane-a", applied, "locked: on a usb stick")

    def test_a_detached_tree_is_kept(self):
        tree = self.lab.merged_lane("lane-a")
        self.lab.git(tree, "checkout", "-q", "--detach")

        applied = self.lab.prune("--apply")

        self.assertTrue(tree.exists())
        self.assertIn("detached HEAD", line_of(applied, tree))
        self.assertIn("feature/lane-a", self.lab.branches())

    def test_a_worktree_on_the_default_branch_is_kept(self):
        self.lab.git(self.lab.main, "checkout", "-q", "-b", "scratch")
        tree = self.root / "on-default"
        self.lab.git(self.lab.main, "worktree", "add", "-q", str(tree), "main")

        applied = self.lab.prune("--apply")

        self.assertTrue(tree.exists())
        self.assertIn("checked out on the default branch main", line_of(applied, tree))
        self.assertIn("main", self.lab.branches())

    def test_a_stash_made_on_the_branch_keeps_the_tree_in_both_subject_forms(self):
        wip = self.lab.merged_lane("lane-a")
        (wip / "lane-a-0.txt").write_text("changed\n")
        self.lab.git(wip, "stash")
        named = self.lab.merged_lane("lane-b")
        (named / "lane-b-0.txt").write_text("changed\n")
        self.lab.git(named, "stash", "push", "-m", "my message")
        subjects = self.lab.git(self.lab.main, "stash", "list", "--format=%gs").stdout
        self.assertIn("WIP on feature/lane-a:", subjects)
        self.assertIn("On feature/lane-b: my message", subjects)

        applied = self.lab.prune("--apply")

        self.assert_kept_and_untouched(wip, "feature/lane-a", applied, "a stash entry was made on branch")
        self.assert_kept_and_untouched(named, "feature/lane-b", applied, "a stash entry was made on branch")

    def test_a_bare_subject_stash_keeps_only_the_tree_whose_tip_is_its_parent_and_a_note_counts_them(self):
        parented = self.lab.merged_lane("lane-a")
        (parented / "lane-a-0.txt").write_text("changed\n")
        parented_stash = self.lab.git(parented, "stash", "create").stdout.strip()
        self.lab.git(parented, "checkout", "-q", "--", ".")
        self.lab.git(parented, "stash", "store", "-m", "autostash", parented_stash)
        unrelated = self.lab.merged_lane("lane-b")
        (self.lab.main / "base.txt").write_text("changed\n")
        main_stash = self.lab.git(self.lab.main, "stash", "create").stdout.strip()
        self.lab.git(self.lab.main, "checkout", "-q", "--", ".")
        self.lab.git(self.lab.main, "stash", "store", "-m", "autostash while switching to 'x'", main_stash)

        applied = self.lab.prune("--apply")

        self.assert_kept_and_untouched(parented, "feature/lane-a", applied, "a stash entry sits on this branch's tip")
        self.assertFalse(unrelated.exists())
        self.assertIn("note: 2 stash entries name no branch", applied.stdout)

    def test_a_tree_that_turns_dirty_after_the_list_is_kept_and_the_others_go(self):
        first = self.lab.merged_lane("lane-a")
        second = self.lab.merged_lane("lane-b")
        third = self.lab.merged_lane("lane-c")
        # The list makes calls 1 and 2; call 3 is the first re-check, which runs before the second tree's.
        (self.lab.state_dir / "dirty-on-call").write_text("3")
        (self.lab.state_dir / "dirty-target").write_text(str(second))

        applied = self.lab.prune("--apply")

        self.assertEqual(applied.returncode, 0, applied.stderr)
        self.assertFalse(first.exists())
        self.assertTrue(second.exists())
        self.assertFalse(third.exists())
        self.assertIn("changed since the list: ", applied.stdout)
        self.assertIn("removed 2, freed ", applied.stdout)
        self.assertIn("kept 2, failed 0", applied.stdout)


class LaneTest(PruneTestCase):
    def test_a_tree_with_an_open_lane_entry_is_kept_and_goes_once_the_entry_is_removed(self):
        tree = self.lab.merged_lane("lane-a")
        self.lab.open_lane("lane-a", tree)

        kept = self.lab.prune("--apply")

        self.assert_kept_and_untouched(tree, "feature/lane-a", kept, "lane lane-a is open")
        self.assertIn("1 open lane", kept.stdout)
        self.assertIn("herdr-lane-resume --close lane-a", line_of(kept, tree))

        self.lab.lanes("remove", "lane-a")
        removed = self.lab.prune("--apply")

        self.assertEqual(removed.returncode, 0, removed.stderr)
        self.assertFalse(tree.exists())

    def test_a_folder_inside_an_open_lane_worktree_is_kept(self):
        world = types.SimpleNamespace(lanes=prune_eval.LaneRead([("lane-a", "/x/lane-a")]), closing_lane=None)

        inside_keep = prune_eval.check_lane_open(None, world, worktree_git.Worktree(path="/x/lane-a/sub"))
        apart_keep = prune_eval.check_lane_open(None, world, worktree_git.Worktree(path="/x/lane-ab"))

        self.assertEqual(inside_keep.code, prune_eval.LANE_OPEN)
        self.assertIsNone(apart_keep)

    def test_a_closing_lane_names_the_other_entry_only_when_it_names_the_same_worktree(self):
        lanes = prune_eval.LaneRead([("lane-a", "/x/lane-a/sub"), ("lane-b", "/x/lane-a/sub"), ("lane-c", "/y/lane-c")])
        world = types.SimpleNamespace(lanes=lanes, closing_lane="lane-a")

        same_keep = prune_eval.check_lane_open(None, world, worktree_git.Worktree(path="/x/lane-a/sub"))
        inside_keep = prune_eval.check_lane_open(None, world, worktree_git.Worktree(path="/y/lane-c/sub"))

        self.assertIn(
            "lane lane-b also names this worktree; remove its entry (lanes.py remove lane-b) first", same_keep.text
        )
        self.assertEqual(inside_keep.code, prune_eval.LANE_OPEN)
        self.assertIn("it lies inside open lane lane-c's worktree; close lane-c first", inside_keep.text)
        self.assertNotIn("also names", inside_keep.text)

    def test_a_lane_list_that_cannot_be_read_keeps_every_tree_and_removes_nothing(self):
        tree = self.lab.merged_lane("lane-a")
        self.lab.env["HERDR_LANES_CLI"] = str(self.root / "missing-lanes.py")

        applied = self.lab.prune("--apply")

        self.assert_kept_and_untouched(tree, "feature/lane-a", applied, "the lane list could not be read")
        self.assertIn("cannot check", applied.stdout)
        self.assertIn("removed 0, freed 0 bytes", applied.stdout)

    def test_a_lane_list_with_an_unexpected_answer_keeps_every_tree_and_removes_nothing(self):
        answers = {"wrong shape": '{"lanes": [{"name": "x"}]}', "not json": "garbage"}
        for label, printed in answers.items():
            with self.subTest(label):
                tree = self.lab.merged_lane(f"lane-{label.split()[0]}")
                stub = self.root / f"stub-{label.split()[0]}.py"
                stub.write_text(f"print({printed!r})\n")
                self.lab.env["HERDR_LANES_CLI"] = str(stub)

                applied = self.lab.prune("--apply")

                self.assert_kept_and_untouched(
                    tree,
                    f"feature/lane-{label.split()[0]}",
                    applied,
                    "the lane list could not be read: lanes list has an unexpected answer",
                )
                self.assertIn("removed 0, freed 0 bytes", applied.stdout)

    def test_a_lane_opened_after_the_listing_keeps_its_tree_at_apply_time(self):
        tree = self.lab.merged_lane("lane-a")
        counter = self.root / "lanes-calls"
        stub = self.root / "stub-late-lane.py"
        stub.write_text(
            "import json, pathlib\n"
            f"counter = pathlib.Path({str(counter)!r})\n"
            "calls = int(counter.read_text()) if counter.exists() else 0\n"
            "counter.write_text(str(calls + 1))\n"
            f"lanes = [] if calls == 0 else [{{'name': 'lane-a', 'worktree': {str(tree)!r}}}]\n"
            "print(json.dumps({'lanes': lanes}))\n"
        )
        self.lab.env["HERDR_LANES_CLI"] = str(stub)

        applied = self.lab.prune("--apply")

        self.assertEqual(applied.returncode, 0, applied.stderr)
        self.assertTrue(tree.exists())
        self.assertIn("removed 0, freed 0 bytes", applied.stdout)
        self.assertGreaterEqual(int(counter.read_text()), 2)


class RunningFromTest(PruneTestCase):
    def test_the_tree_the_command_runs_from_is_kept_and_the_others_go(self):
        here = self.lab.merged_lane("lane-a")
        other = self.lab.merged_lane("lane-b")

        applied = self.lab.prune("--apply", cwd=here)

        self.assertEqual(applied.returncode, 0, applied.stderr)
        self.assertTrue(here.exists())
        self.assertFalse(other.exists())
        self.assertIn("the command runs from this worktree", line_of(applied, here))

    def test_a_tree_holding_the_working_directory_in_a_subfolder_is_kept(self):
        here = self.lab.merged_lane("lane-a")
        other = self.lab.merged_lane("lane-b")
        (here / "deep").mkdir()

        applied = self.lab.prune("--apply", cwd=here / "deep")

        self.assertTrue(here.exists())
        self.assertFalse(other.exists())
        self.assertIn("the command runs from this worktree", line_of(applied, here))


class StartUpTest(PruneTestCase):
    def assert_stopped(self, tree, finished, message):
        self.assertNotEqual(finished.returncode, 0)
        self.assertIn(message, finished.stderr)
        self.assertTrue(tree.exists())
        self.assertIn("feature/lane-a", self.lab.branches())

    def test_no_origin_stops_and_removes_nothing(self):
        tree = self.lab.merged_lane("lane-a")
        self.lab.git(self.lab.main, "remote", "remove", "origin")

        applied = self.lab.prune("--apply")

        self.assert_stopped(tree, applied, "no origin: nothing to compare against")

    def test_an_unreachable_origin_stops_and_removes_nothing(self):
        tree = self.lab.merged_lane("lane-a")
        self.lab.git(self.lab.main, "remote", "set-url", "origin", str(self.root / "missing.git"))

        applied = self.lab.prune("--apply")

        self.assert_stopped(tree, applied, "git fetch origin main failed")

    def test_an_unset_origin_head_stops_and_names_the_fix(self):
        tree = self.lab.merged_lane("lane-a")
        self.lab.git(self.lab.main, "remote", "set-head", "origin", "--delete")

        applied = self.lab.prune("--apply")

        self.assert_stopped(tree, applied, "git remote set-head origin --auto")

    def test_a_folder_that_is_no_git_repo_stops(self):
        plain = self.root / "plain"
        plain.mkdir()

        finished = self.lab.prune(cwd=plain)

        self.assertNotEqual(finished.returncode, 0)
        self.assertIn("not in a git repository", finished.stderr)

    def test_the_branches_mode_also_stops_without_origin(self):
        self.lab.git(self.lab.main, "remote", "remove", "origin")

        finished = self.lab.prune("--branches", "--apply")

        self.assertNotEqual(finished.returncode, 0)
        self.assertIn("no origin", finished.stderr)


class ProcessTest(PruneTestCase):
    def test_two_trees_sharing_a_name_prefix_are_judged_apart(self):
        short = self.lab.merged_lane("repo-a")
        long = self.lab.merged_lane("repo-ab")
        self.hold_cwd(short)

        applied = self.lab.prune("--apply")

        self.assertTrue(short.exists())
        self.assertFalse(long.exists())
        self.assertIn("has its working directory inside", line_of(applied, short))

    def test_a_live_process_inside_the_tree_keeps_it_and_the_line_names_the_pid(self):
        tree = self.lab.merged_lane("lane-a")
        (tree / "deep").mkdir()
        holder = self.hold_cwd(tree / "deep")

        applied = self.lab.prune("--apply")

        self.assertTrue(tree.exists())
        self.assertIn(f"process {holder.pid} (sleep)", line_of(applied, tree))
        self.assertIn("kept 2: 1 process running, 1 main checkout", applied.stdout)

    def test_proc_less_hosts_read_working_directories_from_lsof(self):
        processes = load_lib_module("worktree_processes")
        stub_dir = self.root / "lsof-bin"
        stub_dir.mkdir()
        write_stub(stub_dir / "lsof", STUB_LSOF)
        env = {"PATH": str(stub_dir), "LSOF_CWD": str(self.root)}

        with mock.patch.object(processes, "PROC_ROOT", str(self.root / "no-proc")), mock.patch.dict(os.environ, env):
            found = processes.read_processes()

        self.assertEqual(found, [processes.Process(4242, "sleep", str(self.root))])

    def test_without_proc_and_lsof_every_tree_is_kept_as_unchecked(self):
        processes = load_lib_module("worktree_processes")
        empty_dir = self.root / "empty-bin"
        empty_dir.mkdir()

        with (
            mock.patch.object(processes, "PROC_ROOT", str(self.root / "no-proc")),
            mock.patch.dict(os.environ, {"PATH": str(empty_dir)}),
        ):
            found = processes.read_processes()

        self.assertIsNone(found)
        world = types.SimpleNamespace(processes=None)
        tree = worktree_git.Worktree(path=str(self.root))
        keep = prune_eval.check_process(None, world, tree)
        self.assertEqual((keep.code, keep.text), (prune_eval.CANNOT_CHECK, "cannot check running processes"))


class HerdrTest(PruneTestCase):
    def test_a_workspace_on_the_tree_keeps_it(self):
        tree = self.lab.merged_lane("lane-a")
        self.lab.set_workspaces([{"label": "elsewhere", "worktree": {"checkout_path": str(tree)}}])

        listed = self.lab.prune()

        self.assertIn("herdr workspace 'elsewhere' is on this tree", line_of(listed, tree))

    def test_a_workspace_with_the_folder_name_and_no_checkout_path_keeps_it(self):
        tree = self.lab.merged_lane("lane-a")
        other = self.lab.merged_lane("lane-b")
        self.lab.set_workspaces(
            [
                {"label": "lane-a", "worktree": None},
                {"label": "lane-b", "worktree": {"checkout_path": "/somewhere/else"}},
            ]
        )

        listed = self.lab.prune()

        self.assertIn("carries this folder's name", line_of(listed, tree))
        self.assertTrue(line_of(listed, other).startswith("remove  "))

    def test_a_tree_in_a_bare_layout_also_answers_to_the_label_with_the_repo_name(self):
        evaluation = load_lib_module("worktree_prune_eval")
        layout = self.root / "shop"
        (layout / ".bare").mkdir(parents=True)

        in_layout = evaluation.folder_labels(types.SimpleNamespace(path=str(layout / "main")))
        beside = evaluation.folder_labels(types.SimpleNamespace(path=str(self.root / "shop-main")))

        self.assertEqual(in_layout, {"main", "shop-main"})
        self.assertEqual(beside, {"shop-main"})

    def test_an_agent_working_inside_the_tree_keeps_it(self):
        tree = self.lab.merged_lane("lane-a")
        self.lab.set_agents([{"cwd": str(tree / "sub")}])

        listed = self.lab.prune()

        self.assertIn(f"a herdr agent works inside it ({tree / 'sub'})", line_of(listed, tree))

    def test_a_herdr_that_does_not_answer_prints_one_note_and_the_other_checks_still_run(self):
        clean = self.lab.merged_lane("lane-a")
        dirty = self.lab.merged_lane("lane-b")
        (dirty / "new.txt").write_text("new\n")
        broken = {
            "absent": lambda: (self.lab.bin_dir / "herdr-api").unlink(),
            "failing": lambda: (self.lab.state_dir / "fail").write_text(""),
            "garbage": lambda: (self.lab.state_dir / "garbage").write_text(""),
        }
        for how, break_herdr in broken.items():
            with self.subTest(how):
                break_herdr()

                listed = self.lab.prune()

                self.assertEqual(listed.returncode, 0, listed.stderr)
                notes = [line for line in listed.stdout.splitlines() if "were not checked" in line]
                self.assertEqual(len(notes), 1, listed.stdout)
                self.assertIn("herdr workspaces and agents were not checked", notes[0])
                self.assertNotIn("process check", notes[0])
                self.assertTrue(line_of(listed, clean).startswith("remove  "))
                self.assertIn("uncommitted changes", line_of(listed, dirty))

    def test_the_note_names_only_the_list_that_failed(self):
        self.lab.merged_lane("lane-a")
        cases = {"workspace": "herdr workspaces were not checked", "agent": "herdr agents were not checked"}
        for kind, expected in cases.items():
            with self.subTest(kind):
                (self.lab.state_dir / f"fail-{kind}").write_text("")

                listed = self.lab.prune()

                notes = [line for line in listed.stdout.splitlines() if "were not checked" in line]
                self.assertEqual(len(notes), 1, listed.stdout)
                self.assertTrue(notes[0].startswith(f"note: {expected} ("), notes[0])
                (self.lab.state_dir / f"fail-{kind}").unlink()

    def test_a_herdr_that_fails_during_apply_prints_its_note_once_and_is_not_called_again(self):
        trees = [self.lab.merged_lane(name) for name in ("lane-a", "lane-b", "lane-c")]
        # The list makes calls 1 and 2 and they work; the first re-check starts at call 3 and fails from there.
        (self.lab.state_dir / "fail-from-call").write_text("3")

        applied = self.lab.prune("--apply")

        self.assertEqual(applied.returncode, 0, applied.stderr)
        notes = [line for line in applied.stdout.splitlines() if "were not checked" in line]
        self.assertEqual(len(notes), 1, applied.stdout)
        self.assertEqual(self.lab.herdr_calls(), 4, "herdr was called again after its first failed answer")
        for tree in trees:
            self.assertFalse(tree.exists())

    def test_a_herdr_that_fails_in_the_list_is_not_called_again_during_apply(self):
        self.lab.merged_lane("lane-a")
        self.lab.merged_lane("lane-b")
        (self.lab.state_dir / "fail").write_text("")

        applied = self.lab.prune("--apply")

        notes = [line for line in applied.stdout.splitlines() if "were not checked" in line]
        self.assertEqual(len(notes), 1, applied.stdout)
        self.assertEqual(self.lab.herdr_calls(), 2, "herdr was called again after its first failed answer")

    def test_a_list_that_answered_is_asked_fresh_on_each_recheck_while_the_failed_list_is_asked_once(self):
        tree = self.lab.merged_lane("lane-a")
        (self.lab.state_dir / "fail-agent").write_text("")
        late = [{"label": "opened-late", "worktree": {"checkout_path": str(tree)}}]
        self.lab.write_state("workspaces-late.json", {"result": {"workspaces": late}})
        # The list makes calls 1 (workspaces) and 2 (agents, fails); the first re-check starts at call 3.
        (self.lab.state_dir / "workspaces-on-call").write_text("3")

        applied = self.lab.prune("--apply")

        self.assertEqual(applied.returncode, 0, applied.stderr)
        self.assertTrue(tree.exists(), "a workspace opened before the re-check was missed")
        self.assertIn("feature/lane-a", self.lab.branches())
        self.assertIn("changed since the list: herdr workspace 'opened-late' is on this tree", applied.stdout)
        notes = [line for line in applied.stdout.splitlines() if "were not checked" in line]
        self.assertEqual(len(notes), 1, applied.stdout)
        self.assertEqual(self.lab.herdr_calls("agent"), 1, "the failed agent list was asked again")
        self.assertEqual(self.lab.herdr_calls("workspace"), 2)


if __name__ == "__main__":
    unittest.main()
