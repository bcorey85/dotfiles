"""Test how herdr-worktree selects a branch base."""

import os
import re
import shutil
import subprocess
import unittest

from herdr_worktree_fixture import (
    CLAUDE_PANE,
    IDENTITY,
    LANES_CLI,
    HerdrWorktreeFixture,
    git,
    git_output,
)
from stubs import write_stub


class HerdrWorktreeBaseTest(HerdrWorktreeFixture):
    def add_origin_with_default_master(self):
        """A bare origin whose default branch is master, fetched into the main checkout."""
        origin = self.root / "origin.git"
        git(self.root, "init", "-q", "--bare", str(origin))
        git(self.main_checkout, "remote", "add", "origin", str(origin))
        git(self.main_checkout, "push", "-q", "origin", "master")
        git(self.main_checkout, "fetch", "-q", "origin")
        git(self.main_checkout, "remote", "set-head", "origin", "master")

    def test_a_lane_branches_off_the_branch_checked_out_where_it_runs_not_origins_default(self):
        self.add_origin_with_default_master()
        for case_name, lane_flags in (("fork", ["--fork"]), ("fresh", [])):
            with self.subTest(case_name=case_name):
                self.herdr_args.unlink(missing_ok=True)
                git(
                    self.linked_worktree,
                    "-c",
                    "user.name=t",
                    "-c",
                    "user.email=t@t",
                    "commit",
                    "-q",
                    "--allow-empty",
                    "-m",
                    "unpushed lane work",
                )
                linked_head = subprocess.run(
                    ["git", "-C", str(self.linked_worktree), "rev-parse", "HEAD"],
                    check=True,
                    capture_output=True,
                    text=True,
                ).stdout.strip()
                self.stub_fork(CLAUDE_PANE)

                finished = self.run_herdr_worktree(
                    self.linked_worktree, *lane_flags, "--prompt", "Go on.", f"fix/new-thing-{case_name}"
                )

                self.assertEqual(finished.returncode, 0, finished.stderr)
                herdr_args = self.herdr_args.read_text().splitlines()
                self.assertEqual(herdr_args[herdr_args.index("--base") + 1], linked_head)

    def test_a_run_without_fork_still_branches_off_origins_default(self):
        self.add_origin_with_default_master()
        git(
            self.linked_worktree,
            "-c",
            "user.name=t",
            "-c",
            "user.email=t@t",
            "commit",
            "-q",
            "--allow-empty",
            "-m",
            "linked work",
        )

        finished = self.run_herdr_worktree(self.linked_worktree, "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        herdr_args = self.herdr_args.read_text().splitlines()
        master_head = subprocess.run(
            ["git", "-C", str(self.main_checkout), "rev-parse", "origin/master"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        self.assertEqual(herdr_args[herdr_args.index("--base") + 1], master_head)

    def test_a_local_tag_named_like_the_remote_default_branch_does_not_break_the_default_base(self):
        self.add_origin_with_default_master()
        git(self.main_checkout, "tag", "origin/master")
        new_tip = self.advance_origin("master", 2)
        for case_name, cwd, expected_base in (
            ("main", self.main_checkout, "refs/remotes/origin/master"),
            ("linked", self.linked_worktree, new_tip),
        ):
            with self.subTest(case_name=case_name):
                self.herdr_args.unlink(missing_ok=True)

                finished = self.run_herdr_worktree(cwd, f"fix/new-thing-{case_name}")

                self.assertEqual(finished.returncode, 0, finished.stderr)
                self.assertNotIn("fetch failed", finished.stderr)
                self.assertEqual(self.base_passed(), expected_base)
                resolved_base = git_output(
                    self.main_checkout, "rev-parse", "--verify", f"{self.base_passed()}^{{commit}}"
                )
                self.assertEqual(resolved_base, new_tip)

    def base_passed(self):
        herdr_args = self.herdr_args.read_text().splitlines()
        return herdr_args[herdr_args.index("--base") + 1]

    def commit_empty(self, cwd, count, message):
        for _ in range(count):
            git(cwd, *IDENTITY, "commit", "-q", "--allow-empty", "-m", message)

    def track_origin_master(self):
        """A bare origin holding master, which the main checkout's master tracks."""
        self.add_origin_with_default_master()
        git(self.main_checkout, "branch", "--set-upstream-to", "origin/master", "master")

    def advance_origin(self, branch, commits):
        """Push commits to origin's branch from a second clone; the main checkout does not see them yet."""
        other = self.root / "other"
        if not other.exists():
            git(self.root, "clone", "-q", "--no-checkout", str(self.root / "origin.git"), str(other))
        git(other, "fetch", "-q", "origin")
        git(other, "checkout", "-q", "-B", branch, f"origin/{branch}")
        self.commit_empty(other, commits, "upstream work")
        git(other, "push", "-q", "origin", branch)
        return git_output(other, "rev-parse", "HEAD")

    def break_origin(self):
        git(self.main_checkout, "remote", "set-url", "origin", str(self.root / "no-such-remote"))

    def run_lane(self, cwd, branch, *lane_flags):
        self.stub_fork(CLAUDE_PANE)
        return self.run_herdr_worktree(cwd, *lane_flags, "--prompt", "Go on.", branch)

    def test_a_lane_from_a_branch_behind_its_upstream_starts_from_the_upstream_tip(self):
        self.track_origin_master()
        upstream_tip = self.advance_origin("master", 2)
        for case_name, lane_flags in (("fork", ["--fork"]), ("fresh", [])):
            with self.subTest(case_name=case_name):
                self.herdr_args.unlink(missing_ok=True)

                finished = self.run_lane(self.main_checkout, f"fix/new-thing-{case_name}", *lane_flags)

                self.assertEqual(finished.returncode, 0, finished.stderr)
                self.assertEqual(self.base_passed(), upstream_tip)
                self.assertIn("2 commit(s) behind origin/master", finished.stderr)

    def test_a_branch_ahead_and_behind_refuses_before_any_change(self):
        self.track_origin_master()
        self.advance_origin("master", 2)
        self.commit_empty(self.main_checkout, 1, "unpushed work")
        sweep_calls = self.stub_recording_sweep()
        subprocess.run(
            [
                "python3",
                str(LANES_CLI),
                "add",
                "--name",
                "repo-new-thing",
                "--worktree",
                str(self.root / "gone"),
                "--main-checkout",
                str(self.main_checkout),
                "--branch",
                "old",
                "--reports-to",
                "someone",
            ],
            input="old",
            env=dict(os.environ, XDG_STATE_HOME=str(self.state_home)),
            capture_output=True,
            text=True,
            check=True,
        )

        finished = self.run_lane(self.main_checkout, "fix/new-thing")

        self.assertEqual(finished.returncode, 1, finished.stderr)
        self.assertIn("2 behind and 1 ahead of origin/master", finished.stderr)
        self.assertIn("--base refs/remotes/origin/master", finished.stderr)
        self.assertIn("--base HEAD", finished.stderr)
        self.assertFalse(sweep_calls.exists())
        self.assertFalse(self.herdr_args.exists())
        self.assertEqual(list((self.state_home / "branch-claims").glob("*.json")), [])
        self.assertEqual(self.lane_entry("repo-new-thing")["brief"], "old")
        self.assertFalse((self.root / "repo-new-thing").exists())

    def test_a_branch_only_ahead_or_equal_stays_silent(self):
        self.track_origin_master()
        for case_name in ("equal", "ahead"):
            with self.subTest(case_name=case_name):
                self.herdr_args.unlink(missing_ok=True)
                if case_name == "ahead":
                    self.commit_empty(self.main_checkout, 1, "unpushed work")

                finished = self.run_lane(self.main_checkout, f"fix/new-thing-{case_name}")

                self.assertEqual(finished.returncode, 0, finished.stderr)
                self.assertEqual(self.base_passed(), "HEAD")
                self.assertNotIn("behind", finished.stderr)
                self.assertNotIn("not checked", finished.stderr)

    def test_a_gone_upstream_prints_one_note(self):
        self.add_origin_with_default_master()
        git(self.main_checkout, "branch", "feat")
        git(self.main_checkout, "push", "-q", "-u", "origin", "feat")
        git(self.main_checkout, "push", "-q", "origin", "--delete", "feat")
        git(self.main_checkout, "fetch", "-q", "--prune", "origin")
        git(self.main_checkout, "switch", "-q", "feat")
        fetch_calls = self.root / "fetch-calls"
        write_stub(
            self.bin_dir / "git",
            f'case " $* " in *" fetch "*) echo fetch >> {fetch_calls};; esac\nexec {shutil.which("git")} "$@"',
        )

        finished = self.run_lane(self.main_checkout, "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(finished.stderr.count("is gone"), 1, finished.stderr)
        self.assertEqual(self.base_passed(), "HEAD")
        self.assertFalse(fetch_calls.exists())

    def test_no_upstream_detached_or_local_upstream_stays_silent(self):
        self.add_origin_with_default_master()
        self.commit_empty(self.main_checkout, 1, "master moves on")
        linked_head = git_output(self.linked_worktree, "rev-parse", "HEAD")
        for case_name in ("no-upstream", "local-upstream", "detached"):
            with self.subTest(case_name=case_name):
                self.herdr_args.unlink(missing_ok=True)
                if case_name == "local-upstream":
                    git(self.main_checkout, "branch", "--set-upstream-to", "master", "linked")
                if case_name == "detached":
                    git(self.linked_worktree, "checkout", "-q", "--detach")

                finished = self.run_lane(self.linked_worktree, f"fix/new-thing-{case_name}")

                self.assertEqual(finished.returncode, 0, finished.stderr)
                self.assertEqual(self.base_passed(), linked_head)
                self.assertNotIn("behind", finished.stderr)
                self.assertNotIn("gone", finished.stderr)
                self.assertNotIn("not checked", finished.stderr)

    def test_a_failed_upstream_fetch_warns_and_compares_with_the_last_known_ref(self):
        self.track_origin_master()
        upstream_tip = self.advance_origin("master", 2)
        git(self.main_checkout, "fetch", "-q", "origin")
        self.break_origin()

        finished = self.run_lane(self.main_checkout, "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertIn("fetch failed; comparing with the last known origin/master", finished.stderr)
        self.assertEqual(self.base_passed(), upstream_tip)

    def test_a_lane_behind_an_upstream_on_another_remote_starts_from_that_remotes_tip(self):
        self.add_origin_with_default_master()
        fork = self.root / "fork.git"
        git(self.root, "init", "-q", "--bare", "-b", "master", str(fork))
        git(self.main_checkout, "remote", "add", "fork", str(fork))
        git(self.main_checkout, "push", "-q", "-u", "fork", "master")
        other = self.root / "fork-other"
        git(self.root, "clone", "-q", str(fork), str(other))
        self.commit_empty(other, 1, "fork work")
        git(other, "push", "-q", "origin", "master")
        fork_tip = git_output(other, "rev-parse", "HEAD")

        finished = self.run_lane(self.main_checkout, "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(self.base_passed(), fork_tip)

    def test_a_missing_compared_ref_after_a_successful_fetch_prints_a_note_and_goes_on(self):
        self.add_origin_with_default_master()
        git(self.main_checkout, "update-ref", "-d", "refs/remotes/origin/master")
        write_stub(self.bin_dir / "git", f'case " $* " in *" fetch "*) exit 0;; esac\nexec {shutil.which("git")} "$@"')

        finished = self.run_herdr_worktree(self.main_checkout, "--base", "HEAD", "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertIn("not checked: origin/master is absent", finished.stderr)
        self.assertNotIn("fetch failed", finished.stderr)

    def test_the_comparison_fetch_never_prunes(self):
        self.add_origin_with_default_master()
        git(self.main_checkout, "update-ref", "refs/remotes/origin/old", "HEAD")
        real_git = shutil.which("git")
        write_stub(self.bin_dir / "git", f'case " $* " in *" --prune "*) exit 1;; esac\nexec {real_git} "$@"')

        finished = self.run_herdr_worktree(self.main_checkout, "--base", "HEAD", "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertNotIn("fetch failed", finished.stderr)
        git(self.main_checkout, "rev-parse", "--verify", "refs/remotes/origin/old")

    def test_the_advised_base_of_a_refused_lane_starts_from_the_upstream_tip_despite_a_same_named_tag(self):
        self.track_origin_master()
        git(self.main_checkout, "tag", "origin/master")
        upstream_tip = self.advance_origin("master", 2)
        self.commit_empty(self.main_checkout, 1, "unpushed work")
        refused = self.run_lane(self.main_checkout, "fix/new-thing")
        self.assertEqual(refused.returncode, 1, refused.stderr)
        advised = re.search(r"pass --base (\S+) to start", refused.stderr)
        self.assertIsNotNone(advised, refused.stderr)

        finished = self.run_lane(self.main_checkout, "fix/new-thing", "--base", advised.group(1))

        self.assertEqual(finished.returncode, 0, finished.stderr)
        passed_base = git_output(self.main_checkout, "rev-parse", "--verify", f"{self.base_passed()}^{{commit}}")
        self.assertEqual(passed_base, upstream_tip)

    def test_a_linked_worktree_caller_uses_its_own_upstream(self):
        self.add_origin_with_default_master()
        git(self.linked_worktree, "push", "-q", "-u", "origin", "linked")
        linked_tip = self.advance_origin("linked", 1)

        finished = self.run_lane(self.linked_worktree, "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(self.base_passed(), linked_tip)

    def test_without_origin_head_a_non_lane_run_behind_its_upstream_starts_from_the_tip(self):
        self.track_origin_master()
        upstream_tip = self.advance_origin("master", 1)
        git(self.main_checkout, "remote", "set-head", "origin", "--delete")

        finished = self.run_herdr_worktree(self.main_checkout, "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(self.base_passed(), upstream_tip)
        self.assertIn("origin/HEAD unset; using the branch checked out here", finished.stderr)
        self.assertNotIn("branching off HEAD", finished.stderr)

    def advance_origin_leaving_tag_named_master(self, commits):
        """Advance origin's master, then add a remote tag named master on the old tip."""
        old_tip = git_output(self.main_checkout, "rev-parse", "HEAD")
        new_tip = self.advance_origin("master", commits)
        git(self.main_checkout, "push", "-q", "origin", f"{old_tip}:refs/tags/master")
        return new_tip

    def test_a_remote_tag_named_like_the_branch_does_not_hide_new_upstream_commits(self):
        self.track_origin_master()
        upstream_tip = self.advance_origin_leaving_tag_named_master(2)

        finished = self.run_lane(self.main_checkout, "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertIn("2 commit(s) behind origin/master", finished.stderr)
        self.assertEqual(self.base_passed(), upstream_tip)

    def test_a_local_tag_named_like_the_branch_does_not_hide_new_upstream_commits(self):
        self.track_origin_master()
        git(self.main_checkout, "tag", "master")
        upstream_tip = self.advance_origin("master", 2)

        finished = self.run_lane(self.main_checkout, "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertIn("2 commit(s) behind origin/master", finished.stderr)
        self.assertEqual(self.base_passed(), upstream_tip)

    def test_a_local_tag_named_like_the_remote_default_branch_does_not_hide_new_commits(self):
        self.add_origin_with_default_master()
        git(self.main_checkout, "tag", "origin/master")
        self.advance_origin("master", 2)

        finished = self.run_herdr_worktree(self.main_checkout, "--base", "master", "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertIn("base master lacks 2 commit(s) of origin/master", finished.stderr)

    def test_a_remote_tag_named_like_the_default_branch_does_not_hide_new_commits(self):
        self.add_origin_with_default_master()
        self.advance_origin_leaving_tag_named_master(2)

        finished = self.run_herdr_worktree(self.main_checkout, "--base", "master", "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertIn("base master lacks 2 commit(s) of origin/master", finished.stderr)

    def test_base_lacking_default_branch_commits_prints_count_and_base_and_creates(self):
        self.add_origin_with_default_master()
        self.advance_origin("master", 3)

        finished = self.run_herdr_worktree(self.main_checkout, "--base", "master", "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertIn("base master lacks 3 commit(s) of origin/master", finished.stderr)
        self.assertTrue((self.root / "repo-new-thing").is_dir())
        self.assertEqual(self.base_passed(), "master")

    def test_base_holding_every_default_branch_commit_prints_nothing(self):
        self.add_origin_with_default_master()
        for case_name in ("equal", "ahead"):
            with self.subTest(case_name=case_name):
                if case_name == "ahead":
                    self.commit_empty(self.main_checkout, 1, "unpushed work")

                finished = self.run_herdr_worktree(self.main_checkout, "--base", "HEAD", f"fix/new-thing-{case_name}")

                self.assertEqual(finished.returncode, 0, finished.stderr)
                self.assertNotIn("lacks", finished.stderr)
                self.assertNotIn("not checked", finished.stderr)

    def test_a_failed_default_branch_fetch_warns_and_still_counts(self):
        self.add_origin_with_default_master()
        self.advance_origin("master", 3)
        git(self.main_checkout, "fetch", "-q", "origin")
        self.break_origin()

        finished = self.run_herdr_worktree(self.main_checkout, "--base", "master", "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertIn("fetch failed; comparing with the last known origin/master", finished.stderr)
        self.assertIn("base master lacks 3 commit(s) of origin/master", finished.stderr)

    def test_a_failed_fetch_with_no_last_known_ref_prints_one_not_checked_note_and_creates(self):
        git(self.main_checkout, "remote", "add", "origin", str(self.root / "no-such-remote"))
        git(self.main_checkout, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/master")

        finished = self.run_herdr_worktree(self.main_checkout, "--base", "HEAD", "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(finished.stderr.count("not checked"), 1, finished.stderr)
        self.assertEqual(finished.stderr.count("fetch failed"), 1, finished.stderr)
        self.assertIn("not checked: origin/master is absent (fetch failed)", finished.stderr)
        self.assertTrue((self.root / "repo-new-thing").is_dir())

    def test_explicit_base_head_on_an_ahead_and_behind_branch_is_neither_moved_nor_refused(self):
        self.track_origin_master()
        self.advance_origin("master", 2)
        self.commit_empty(self.main_checkout, 1, "unpushed work")

        finished = self.run_herdr_worktree(self.main_checkout, "--base", "HEAD", "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(self.base_passed(), "HEAD")
        self.assertNotIn("behind and", finished.stderr)

    def test_a_named_base_that_is_behind_origin_keeps_its_tip_and_is_not_refused(self):
        self.track_origin_master()
        self.advance_origin("master", 2)
        tip_before = git_output(self.main_checkout, "rev-parse", "refs/heads/master")

        finished = self.run_herdr_worktree(self.main_checkout, "--base", "master", "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(self.base_passed(), "master")
        self.assertEqual(git_output(self.main_checkout, "rev-parse", "refs/heads/master"), tip_before)
        self.assertEqual(git_output(self.main_checkout, "rev-parse", "HEAD"), tip_before)

    def test_base_without_origin_head_prints_one_not_checked_note(self):
        self.add_origin_with_default_master()
        git(self.main_checkout, "remote", "set-head", "origin", "--delete")

        finished = self.run_herdr_worktree(self.main_checkout, "--base", "HEAD", "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(finished.stderr.count("not checked"), 1, finished.stderr)

    def test_base_without_origin_prints_nothing(self):
        finished = self.run_herdr_worktree(self.main_checkout, "--base", "HEAD", "fix/new-thing")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertNotIn("not checked", finished.stderr)
        self.assertNotIn("lacks", finished.stderr)

    def test_an_unresolvable_base_fails_before_the_sweep(self):
        sweep_calls = self.stub_recording_sweep()

        finished = self.run_herdr_worktree(self.main_checkout, "--base", "no-such-ref", "fix/new-thing")

        self.assertEqual(finished.returncode, 1, finished.stderr)
        self.assertIn("cannot resolve base no-such-ref", finished.stderr)
        self.assertFalse(sweep_calls.exists())
        self.assertFalse(self.herdr_args.exists())


if __name__ == "__main__":
    unittest.main()
