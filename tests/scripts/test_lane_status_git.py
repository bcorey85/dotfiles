"""Runs lane_status.py --git against stub herdr-api, df and du commands, a temp lane folder and a temp scratch root."""

import json
import pathlib
import shutil
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from lane_status_test_support import (
    LaneStatusFixture,
    lane_entries,
    process_table,
    write_stub,
)


class LaneStatusGitTest(LaneStatusFixture):
    def test_git_prints_each_lanes_branch_state(self):
        self.git_fixture()
        self.git_lane("merged", "boss")
        ahead_tree = self.git_lane("ahead", "")
        self.commit_file(ahead_tree, "a1")
        self.commit_file(ahead_tree, "a2")
        (ahead_tree / "scratch.txt").write_text("dirty")
        lane_entries.add_entry("gone", str(self.root / "vanished"), str(self.main), "branch-gone", "brief", "boss")
        self.commit_file(self.main, "newer")
        self.git(self.main, "push", "origin", "master")
        self.git(self.main, "fetch", "origin")

        finished = self.run_status("--git")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(
            finished.stdout.splitlines(),
            [
                "ahead: branch-ahead, 2 ahead / 1 behind, 1 dirty, reports_to -",
                "gone: branch-gone, worktree gone, reports_to boss",
                "merged: branch-merged, merged, 0 dirty, reports_to boss",
            ],
        )

    def test_git_prints_no_commits_for_a_lane_whose_branch_tip_is_older_than_its_start(self):
        self.git_fixture()
        zero_tree = self.git_lane("zero", "boss")
        self.stub_agents([self.agent("idle", zero_tree)])
        lane_file = lane_entries.lane_file("zero")
        lane = json.loads(lane_file.read_text())
        lane["started_at"] = "2099-06-01T00:00:00+00:00"
        lane_file.write_text(json.dumps(lane))
        table = self.fake_table([])

        finished = self.run_status("--git", **table)

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(["zero: branch-zero, no commits, 0 dirty, reports_to boss"], finished.stdout.splitlines())

    def test_git_marks_a_merged_lane_with_an_idle_agent_as_finished_idle_with_its_claude_rss(self):
        self.git_fixture()
        worktree = self.git_lane("done", "boss")
        self.stub_agents([self.agent("idle", worktree)])
        table = self.fake_table(
            [
                {"pid": 1, "rss_kb": 1024, "command": "claude", "cwd": str(worktree)},
                {"pid": 2, "rss_kb": 2048, "command": "claude", "cwd": str(worktree / "sub")},
                {"pid": 3, "rss_kb": 4096, "command": "claude", "cwd": str(self.root / "elsewhere")},
                {"pid": 4, "rss_kb": 8192, "command": "node", "cwd": str(worktree)},
            ]
        )

        finished = self.run_status("--git", **table)

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(
            ["done: branch-done, merged, 0 dirty, finished idle (Claude RSS 3.0 MB), reports_to boss"],
            finished.stdout.splitlines(),
        )

    def test_git_does_not_mark_a_working_agent_or_an_unmerged_lane_finished_idle(self):
        self.git_fixture()
        working_tree = self.git_lane("working", "")
        ahead_tree = self.git_lane("ahead", "")
        self.commit_file(ahead_tree, "a1")
        self.stub_agents([self.agent("working", working_tree), self.agent("idle", ahead_tree)])
        table = self.fake_table([])

        finished = self.run_status("--git", **table)

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(
            [
                "ahead: branch-ahead, 1 ahead / 0 behind, 0 dirty, reports_to -",
                "working: branch-working, merged, 0 dirty, reports_to -",
            ],
            finished.stdout.splitlines(),
        )

    def test_git_does_not_mark_a_merged_lane_with_no_agent_or_a_working_and_an_idle_agent(self):
        self.git_fixture()
        self.git_lane("empty", "")
        mixed_tree = self.git_lane("mixed", "")
        self.stub_agents([self.agent("idle", mixed_tree), self.agent("working", mixed_tree)])

        finished = self.run_status("--git", **self.fake_table([]))

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(
            [
                "empty: branch-empty, merged, 0 dirty, reports_to -",
                "mixed: branch-mixed, merged, 0 dirty, reports_to -",
            ],
            finished.stdout.splitlines(),
        )

    def test_git_prints_lines_without_a_mark_and_the_reason_when_herdr_api_fails(self):
        self.git_fixture()
        self.git_lane("done", "")
        write_stub(self.bin_dir / "herdr-api", "exit 3")

        finished = self.run_status("--git", **self.fake_table([]))

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(["done: branch-done, merged, 0 dirty, reports_to -"], finished.stdout.splitlines())
        self.assertIn("no finished-idle marks", finished.stderr)
        self.assertIn("exit 3", finished.stderr)

    def test_git_says_unknown_when_the_process_table_holds_no_working_folders(self):
        self.git_fixture()
        worktree = self.git_lane("done", "")
        self.stub_agents([self.agent("idle", worktree)])
        table = self.fake_table([{"pid": 1, "rss_kb": 1024, "command": "claude", "cwd": None}])

        finished = self.run_status("--git", **table)

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(
            ["done: branch-done, merged, 0 dirty, finished idle (Claude RSS unknown), reports_to -"],
            finished.stdout.splitlines(),
        )

    def test_git_prints_an_unreadable_table_reason_once_for_several_finished_lanes(self):
        self.git_fixture()
        first = self.git_lane("first", "")
        second = self.git_lane("second", "")
        self.stub_agents([self.agent("idle", first), self.agent("idle", second)])
        broken = self.root / "broken-table.json"
        broken.write_text("{not json")

        finished = self.run_status("--git", **{process_table.TABLE_FILE_VARIABLE: str(broken)})

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(2, finished.stdout.count("Claude RSS unreadable"))
        self.assertEqual(1, finished.stderr.count(str(broken)))

    def test_git_prints_the_reason_when_the_process_table_cannot_be_read(self):
        self.git_fixture()
        worktree = self.git_lane("done", "")
        self.stub_agents([self.agent("done", worktree)])
        broken = self.root / "broken-table.json"
        broken.write_text("{not json")

        finished = self.run_status("--git", **{process_table.TABLE_FILE_VARIABLE: str(broken)})

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(
            ["done: branch-done, merged, 0 dirty, finished idle (Claude RSS unreadable), reports_to -"],
            finished.stdout.splitlines(),
        )
        self.assertIn(str(broken), finished.stderr)

    def test_git_prints_the_reason_when_no_default_branch_exists(self):
        self.git_fixture()
        worktree = self.git_lane("odd", "")
        shutil.rmtree(self.main / ".git" / "refs" / "remotes")
        (self.main / ".git" / "packed-refs").write_text("")

        finished = self.run_status("--git")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(
            finished.stdout,
            "odd: branch-odd, git failed (no origin/HEAD, origin/master or origin/main), reports_to -\n",
        )
        self.assertTrue(worktree.is_dir())

    def test_git_prints_git_own_reason_when_the_main_checkout_is_gone(self):
        self.git_fixture()
        self.git_lane("odd", "")
        shutil.rmtree(self.main)

        finished = self.run_status("--git")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertRegex(finished.stdout, r"^odd: branch-odd, git failed \(.+\), reports_to -\n$")
        self.assertNotIn("no origin/HEAD", finished.stdout)

    def test_git_failure_of_an_orchestrating_session_lane_ends_with_orchestrating_session_gone(self):
        self.git_fixture()
        self.git_lane("od", "boss", orchestrator="sid-a")
        self.register_session("alpha", "sid-a", pid=10**30)
        shutil.rmtree(self.main)

        finished = self.run_status("--git")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertRegex(finished.stdout, r"^od: branch-od, git failed \(.+\), orchestrating session gone \(sid-a\)\n$")

    def test_git_prints_the_reason_when_the_branch_is_missing(self):
        self.git_fixture()
        self.git_lane("odd", "")
        self.git(self.main, "update-ref", "-d", "refs/heads/branch-odd")

        finished = self.run_status("--git")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertRegex(finished.stdout, r"^odd: branch-odd, git failed \(.*branch-odd.*\), reports_to -\n$")
        self.assertEqual(finished.stdout.count("\n"), 1, "a multi-line git message must stay on one line")

    def test_git_measures_against_origin_head_when_it_is_set(self):
        self.git_fixture()
        lane_tree = self.git_lane("odd", "")
        self.commit_file(lane_tree, "a1")
        self.git(self.main, "push", "origin", "master:trunk")
        self.commit_file(self.main, "newer")
        self.git(self.main, "push", "origin", "master")
        self.git(self.main, "fetch", "origin")
        self.git(self.main, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/trunk")

        finished = self.run_status("--git")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(finished.stdout, "odd: branch-odd, 1 ahead / 0 behind, 0 dirty, reports_to -\n")

    def test_git_falls_back_to_origin_main_when_origin_master_is_missing(self):
        self.git_fixture()
        self.git_lane("odd", "")
        self.git(self.main, "push", "origin", "master:main")
        self.git(self.main, "fetch", "origin")
        self.git(self.main, "update-ref", "-d", "refs/remotes/origin/master")
        # A fetch sets origin/HEAD in recent git; this test needs it unset.
        self.git(self.main, "update-ref", "-d", "--no-deref", "refs/remotes/origin/HEAD")

        finished = self.run_status("--git")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(finished.stdout, "odd: branch-odd, merged, 0 dirty, reports_to -\n")

    def test_git_prefers_origin_master_over_origin_main_when_both_exist(self):
        self.git_fixture()
        lane_tree = self.git_lane("odd", "")
        self.commit_file(lane_tree, "a1")
        self.commit_file(self.main, "newer")
        self.git(self.main, "push", "origin", "master:main")
        self.git(self.main, "fetch", "origin")
        self.git(self.main, "update-ref", "-d", "--no-deref", "refs/remotes/origin/HEAD")

        finished = self.run_status("--git")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(finished.stdout, "odd: branch-odd, 1 ahead / 0 behind, 0 dirty, reports_to -\n")

    def test_git_with_another_flag_exits_2_with_usage_on_stderr(self):
        for arguments in (("--git", "--changes"), ("--git", "extra")):
            with self.subTest(arguments=arguments):
                finished = self.run_status(*arguments)

                self.assertEqual(finished.returncode, 2)
                self.assertEqual(finished.stdout, "")
                self.assertIn("--git", finished.stderr)

    def test_git_with_no_open_lanes_prints_nothing_and_exits_0(self):
        finished = self.run_status("--git")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(finished.stdout, "")

    def test_git_prints_the_reason_when_status_fails_in_an_existing_worktree(self):
        self.git_fixture()
        worktree = self.git_lane("odd", "")
        (worktree / ".git").write_text("gitdir: /nonexistent/worktree\n")

        finished = self.run_status("--git")

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertRegex(finished.stdout, r"^odd: branch-odd, git failed \(.*status.* failed: .*\), reports_to -\n$")

    def test_git_with_a_bad_lane_file_exits_2_with_the_message_on_stderr(self):
        lanes = self.state_home / "herdr-lanes"
        lanes.mkdir(parents=True)
        (lanes / "broken.json").write_text("{not json")

        finished = self.run_status("--git")

        self.assertEqual(finished.returncode, 2)
        self.assertEqual(finished.stdout, "")
        self.assertIn(f"lane_status: {lanes / 'broken.json'}", finished.stderr)

    def test_a_live_owner_is_printed_by_name(self):
        self.git_fixture()
        self.git_lane("one", "stale-name", orchestrator="sid-a")
        self.register_session("alpha", "sid-a")

        self.assertEqual("one: branch-one, merged, 0 dirty, owner alpha (live)", self.git_line_of("one"))

    def test_a_gone_owner_is_printed_as_orchestrating_session_gone(self):
        self.git_fixture()
        self.git_lane("on", "alpha", orchestrator="sid-a")
        self.register_session("alpha", "sid-a", pid=10**30)

        self.assertEqual("on: branch-on, merged, 0 dirty, orchestrating session gone (sid-a)", self.git_line_of("on"))

    def test_a_live_owner_with_no_name_is_printed_by_id(self):
        self.git_fixture()
        self.git_lane("one", "alpha", orchestrator="sid-a")
        self.register_session("", "sid-a")

        self.assertEqual("one: branch-one, merged, 0 dirty, owner sid-a (live)", self.git_line_of("one"))

    def test_the_owner_of_a_lane_whose_worktree_is_gone_is_printed_too(self):
        self.git_fixture()
        lane_entries.add_entry(
            "gn", str(self.root / "vanished"), str(self.main), "branch-gn", "brief", "boss", orchestrator="sid-a"
        )

        self.assertEqual("gn: branch-gn, worktree gone, orchestrating session gone (sid-a)", self.git_line_of("gn"))

    def test_a_live_named_owner_is_printed_on_the_worktree_gone_line(self):
        self.git_fixture()
        lane_entries.add_entry(
            "gone", str(self.root / "vanished"), str(self.main), "branch-gone", "brief", "boss", orchestrator="sid-a"
        )
        self.register_session("alpha", "sid-a")

        self.assertEqual("gone: branch-gone, worktree gone, owner alpha (live)", self.git_line_of("gone"))

    def test_the_printed_owner_follows_the_session_id_through_a_rename(self):
        self.git_fixture()
        self.git_lane("one", "alpha", orchestrator="sid-a")
        self.register_session("alpha", "sid-a")
        self.assertTrue(self.git_line_of("one").endswith("owner alpha (live)"))

        self.register_session("alpha-renamed", "sid-a")
        self.register_session("alpha", "sid-x")

        self.assertEqual("one: branch-one, merged, 0 dirty, owner alpha-renamed (live)", self.git_line_of("one"))


if __name__ == "__main__":
    unittest.main()
