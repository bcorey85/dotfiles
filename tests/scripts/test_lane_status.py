"""Runs lane_status.py against stub herdr-api, df and du commands, a temp lane folder and a temp scratch root."""

import importlib.util
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import unittest
from unittest import mock

import toolkit_paths

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from lane_status_test_support import (
    BACKGROUND_RUN,
    CLOSING_TEXT,
    LANE_STATUS,
    ROOMY_DF,
    SHELL_NOTIFICATION,
    TIGHT_DF,
    TINY_CAP,
    VIEWER_CAP,
    LaneStatusFixture,
    lane_entries,
    write_stub,
)

sys.path.insert(0, str(toolkit_paths.LIB_DIR))
import process_group
import system_resources


class LaneStatusTest(LaneStatusFixture):
    def test_an_idle_agent_with_an_unreported_background_shell_is_waiting(self):
        self.add_lane()
        self.stub_agents([self.agent_with_transcript("idle", [*BACKGROUND_RUN, CLOSING_TEXT])])

        finished = self.run_status()

        self.assertEqual(finished.stdout, "one: waiting on 1 background job(s)\n", finished.stderr)

    def test_an_idle_agent_whose_background_shell_reported_is_idle(self):
        self.add_lane()
        self.stub_agents([self.agent_with_transcript("idle", [*BACKGROUND_RUN, SHELL_NOTIFICATION, CLOSING_TEXT])])

        finished = self.run_status()

        self.assertEqual(finished.stdout, "one: idle\n", finished.stderr)

    def test_an_agent_whose_transcript_ends_on_an_api_error_is_dead(self):
        self.add_lane()
        cases = [("Please run /login. API Error: 401", "login expired"), ("API Error: 500 overloaded", "api error")]
        for error_text, reason in cases:
            with self.subTest(reason=reason):
                error_record = {
                    "type": "assistant",
                    "isApiErrorMessage": True,
                    "message": {"content": [{"type": "text", "text": error_text}]},
                }
                self.stub_agents([self.agent_with_transcript("idle", [*BACKGROUND_RUN, error_record])])

                finished = self.run_status()

                self.assertEqual(finished.stdout, f"one: dead ({reason})\n", finished.stderr)

    def test_an_api_error_followed_by_bookkeeping_records_still_reads_as_dead(self):
        self.add_lane()
        error_record = {
            "type": "assistant",
            "isApiErrorMessage": True,
            "message": {"content": [{"type": "text", "text": "API Error: 500 overloaded"}]},
        }
        trailing = [{"type": "system", "subtype": "turn_duration"}, {"type": "last-prompt", "lastPrompt": "go"}]
        self.stub_agents([self.agent_with_transcript("idle", [*BACKGROUND_RUN, error_record, *trailing])])

        finished = self.run_status()

        self.assertEqual(finished.stdout, "one: dead (api error)\n", finished.stderr)

    def test_changes_prints_a_state_once_and_working_when_the_lane_recovers(self):
        self.add_lane()
        self.stub_agents([self.agent("idle")])
        first = self.run_status("--changes")
        again = self.run_status("--changes")
        self.stub_agents([self.agent("working")])
        recovered = self.run_status("--changes")
        quiet = self.run_status("--changes")

        outputs = [(run.returncode, run.stdout) for run in (first, again, recovered, quiet)]
        self.assertEqual(outputs, [(1, "one: idle\n"), (0, ""), (1, "one: working\n"), (0, "")])

    def test_changes_prints_scratch_working_when_low_scratch_clears(self):
        self.stub_df(TIGHT_DF)
        low = self.run_status("--changes")
        self.stub_df(ROOMY_DF)
        cleared = self.run_status("--changes")

        self.assertEqual(low.returncode, 1, low.stderr)
        self.assertEqual((cleared.returncode, cleared.stdout), (1, "scratch: working\n"), cleared.stderr)

    def test_working_agent_and_healthy_machine_print_nothing(self):
        self.add_lane()
        self.stub_agents([self.agent("working")])

        finished = self.run_status()

        self.assertEqual((finished.returncode, finished.stdout), (0, ""), finished.stderr)

    def test_idle_agent_is_named_with_its_status(self):
        self.add_lane()
        self.stub_agents([self.agent("idle", self.worktree / "sub")])

        finished = self.run_status()

        self.assertEqual(finished.returncode, 1, finished.stderr)
        self.assertEqual(finished.stdout, "one: idle\n")

    def test_a_lane_with_no_agent_is_reported(self):
        self.add_lane()
        self.stub_agents([self.agent("working", self.root / "elsewhere")])

        finished = self.run_status()

        self.assertEqual(finished.returncode, 1, finished.stderr)
        self.assertEqual(finished.stdout, "one: dead (no agent)\n")

    def test_a_lane_with_one_working_agent_among_several_is_silent(self):
        self.add_lane()
        self.stub_agents([self.agent("idle"), self.agent("working")])

        finished = self.run_status()

        self.assertEqual((finished.returncode, finished.stdout), (0, ""), finished.stderr)

    def test_a_lane_with_no_working_agent_reports_the_first_status(self):
        self.add_lane()
        self.stub_agents([self.agent("idle"), self.agent("blocked")])

        finished = self.run_status()

        self.assertEqual((finished.returncode, finished.stdout), (1, "one: idle\n"), finished.stderr)

    def test_an_agent_without_a_status_is_reported_as_unknown(self):
        self.add_lane()
        agent = self.agent("idle")
        del agent["agent_status"]
        self.stub_agents([agent])

        finished = self.run_status()

        self.assertEqual(finished.stdout, "one: unknown\n")

    def test_an_agent_in_a_sibling_folder_with_the_same_prefix_does_not_count(self):
        self.add_lane()
        self.stub_agents([self.agent("working", self.root / "wt-one-extra")])

        finished = self.run_status()

        self.assertEqual(finished.stdout, "one: dead (no agent)\n")

    def test_an_agent_whose_cwd_is_a_symlink_to_the_worktree_counts(self):
        self.add_lane()
        link = self.root / "link-to-wt"
        link.symlink_to(self.worktree)
        self.stub_agents([self.agent("working", link)])

        finished = self.run_status()

        self.assertEqual((finished.returncode, finished.stdout), (0, ""), finished.stderr)

    def test_a_non_claude_agent_in_the_worktree_does_not_count(self):
        self.add_lane()
        other = self.agent("working")
        other["agent"] = "codex"
        self.stub_agents([other])

        finished = self.run_status()

        self.assertEqual(finished.stdout, "one: dead (no agent)\n")

    def test_no_lanes_skips_the_herdr_call(self):
        write_stub(self.bin_dir / "herdr-api", "exit 1")

        finished = self.run_status()

        self.assertEqual((finished.returncode, finished.stdout), (0, ""), finished.stderr)

    def test_a_lane_whose_worktree_is_gone_is_reported(self):
        self.add_lane(worktree=self.root / "vanished")

        finished = self.run_status()

        self.assertEqual(finished.returncode, 1, finished.stderr)
        self.assertEqual(finished.stdout, "one: dead (worktree gone)\n")

    def test_a_closed_lane_is_absent(self):
        self.add_lane()
        lane_entries.remove_entry("one")

        finished = self.run_status()

        self.assertEqual((finished.returncode, finished.stdout), (0, ""), finished.stderr)

    def test_low_scratch_space_prints_the_free_line(self):
        self.stub_df(TIGHT_DF)

        finished = self.run_status()

        scratch_root = self.temp_base / f"claude-{os.getuid()}"
        self.assertEqual(finished.returncode, 1, finished.stderr)
        self.assertRegex(finished.stdout, rf"^scratch: 0\.0 GB free on {re.escape(str(self.temp_base))}, under 1 GB\n$")
        self.assertNotIn(str(scratch_root), finished.stdout)

    def test_scratch_root_over_the_cap_prints_the_holds_line(self):
        scratch_root = self.temp_base / f"claude-{os.getuid()}"
        scratch_root.mkdir()
        self.stub_du("10485760")

        finished = self.run_status()

        self.assertEqual(finished.returncode, 1, finished.stderr)
        self.assertEqual(finished.stdout, f"scratch: {scratch_root} holds 10.0 GB, over 4 GB\n")

    def test_a_missing_scratch_root_skips_the_du_call(self):
        write_stub(self.bin_dir / "du", "exit 9")

        finished = self.run_status()

        self.assertEqual((finished.returncode, finished.stdout), (0, ""), finished.stderr)

    def test_a_failed_du_exits_2(self):
        (self.temp_base / f"claude-{os.getuid()}").mkdir()
        write_stub(self.bin_dir / "du", "exit 9")

        finished = self.run_status()

        self.assertEqual(finished.returncode, 2)
        self.assertIn("du", finished.stderr)

    def test_failed_herdr_api_exits_2(self):
        self.add_lane()
        write_stub(self.bin_dir / "herdr-api", "exit 1")

        finished = self.run_status()

        self.assertEqual(finished.returncode, 2)
        self.assertIn("herdr-api agent list", finished.stderr)

    def test_failed_df_exits_2(self):
        write_stub(self.bin_dir / "df", "exit 1")

        finished = self.run_status()

        self.assertEqual(finished.returncode, 2)
        self.assertIn("df", finished.stderr)

    def test_bad_lane_file_exits_2_naming_the_file(self):
        lanes = self.state_home / "herdr-lanes"
        lanes.mkdir(parents=True)
        (lanes / "broken.json").write_text("{not json")

        finished = self.run_status()

        self.assertEqual(finished.returncode, 2)
        self.assertIn(f"{lanes / 'broken.json'}: field (file): expected valid JSON", finished.stderr)

    def test_a_viewer_over_the_cap_is_named_with_its_lane(self):
        self.add_lane()
        self.stub_agents([self.agent("working")])
        pid = self.live_hunk()
        self.stub_viewer_rows([self.viewer_row("w1_p2", self.worktree / "sub", pid)], TINY_CAP)

        finished = self.run_status()

        self.assertEqual(finished.returncode, 1, finished.stderr)
        size_label = system_resources.size_text(process_group.resident_bytes(pid))
        self.assertEqual(finished.stdout, f"viewer one: {size_label}, over 0 KB cap (pane w1_p2, pid {pid})\n")

    def test_a_viewer_under_the_cap_prints_nothing(self):
        pid = self.live_hunk()
        self.stub_viewer_rows([self.viewer_row("w1_p2", self.root, pid)], VIEWER_CAP)

        finished = self.run_status()

        self.assertEqual((finished.returncode, finished.stdout), (0, ""), finished.stderr)

    def test_a_viewer_outside_any_lane_is_named_by_its_root(self):
        pid = self.live_hunk()
        folder = self.root / "no-lane"
        self.stub_viewer_rows([self.viewer_row("w1_p2", folder, pid)], TINY_CAP)

        finished = self.run_status()

        self.assertEqual(finished.returncode, 1, finished.stderr)
        self.assertRegex(finished.stdout, rf"^viewer {re.escape(str(folder))}: .* \(pane w1_p2, pid {pid}\)\n$")

    def test_a_stale_pid_file_is_not_a_viewer(self):
        gone = subprocess.Popen(["true"])
        gone.wait()
        self.stub_viewer_rows([self.viewer_row("w1_p2", self.root, gone.pid)], TINY_CAP)

        finished = self.run_status()

        self.assertEqual((finished.returncode, finished.stdout), (0, ""), finished.stderr)

    def test_a_pid_held_by_another_program_is_not_a_viewer(self):
        pid = self.live_hunk(program="other")
        self.stub_viewer_rows([self.viewer_row("w1_p2", self.root, pid)], TINY_CAP)

        finished = self.run_status()

        self.assertEqual((finished.returncode, finished.stdout), (0, ""), finished.stderr)

    def test_a_failed_viewers_call_prints_cannot_read(self):
        self.stub_df(TIGHT_DF)
        self.stub_viewers("", exit_code=3)

        finished = self.run_status()

        lines = finished.stdout.splitlines()
        self.assertEqual(finished.returncode, 1, finished.stderr)
        self.assertEqual(len(lines), 2, finished.stdout)
        self.assertTrue(lines[0].startswith("scratch: "), finished.stdout)
        self.assertRegex(lines[1], r"^viewers: cannot read \(.*hunk-review-pane.*\)$")

    def test_viewer_json_with_a_bad_shape_prints_cannot_read(self):
        bad_shapes = [
            "not json",
            json.dumps({"viewers": []}),
            json.dumps({"cap_bytes": VIEWER_CAP, "viewers": {}}),
            json.dumps({"cap_bytes": VIEWER_CAP, "viewers": [{"pane": "p", "root": "r", "pid": "7"}]}),
            json.dumps({"cap_bytes": VIEWER_CAP, "viewers": ["row"]}),
            json.dumps({"cap_bytes": True, "viewers": []}),
            json.dumps({"cap_bytes": VIEWER_CAP, "viewers": [{"pane": "p", "root": "r", "pid": True}]}),
            json.dumps({"cap_bytes": VIEWER_CAP, "viewers": [{"pane": 5, "root": "r", "pid": 7}]}),
            json.dumps({"cap_bytes": VIEWER_CAP, "viewers": [{"pane": "p", "root": None, "pid": 7}]}),
        ]
        for text in bad_shapes:
            with self.subTest(text=text):
                self.stub_viewers(text)

                finished = self.run_status()

                self.assertEqual(finished.returncode, 1, finished.stderr)
                self.assertRegex(finished.stdout, r"^viewers: cannot read \(.+\)\n$")

    def test_a_viewer_with_no_root_is_named_by_its_pane(self):
        pid = self.live_hunk()
        self.stub_viewer_rows([{"pane": "w1_p2", "root": "", "pid": pid}], TINY_CAP)

        finished = self.run_status()

        self.assertEqual(finished.returncode, 1, finished.stderr)
        self.assertRegex(finished.stdout, rf"^viewer w1_p2: .* \(pane w1_p2, pid {pid}\)\n$")

    def test_a_bad_lane_file_exits_2_when_a_viewer_is_named(self):
        lane_entries.lanes_dir().mkdir(parents=True)
        (lane_entries.lanes_dir() / "bad.json").write_text("not json")
        pid = self.live_hunk()
        self.stub_viewer_rows([self.viewer_row("w1_p2", self.root, pid)], TINY_CAP)

        finished = self.run_status()

        self.assertEqual((finished.returncode, finished.stdout), (2, ""), finished.stderr)
        self.assertIn("bad.json", finished.stderr)

    def test_a_failing_ps_prints_cannot_read(self):
        pid = self.live_hunk()
        self.stub_viewer_rows([self.viewer_row("w1_p2", self.root, pid)], TINY_CAP)
        write_stub(self.bin_dir / "ps", "echo broken >&2\nexit 2")

        finished = self.run_status()

        self.assertEqual(finished.returncode, 1, finished.stderr)
        self.assertRegex(finished.stdout, r"^viewers: cannot read \(.*ps.*\)\n$")

    def test_a_launcher_missing_from_path_prints_cannot_read(self):
        spec = importlib.util.spec_from_file_location("lane_status_no_launcher", LANE_STATUS)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with mock.patch.object(module.shutil, "which", return_value=None):
            report = module.viewer_report()

        self.assertEqual(report, {module.VIEWERS_KEY: "viewers: cannot read (hunk-review-pane is not on PATH)"})

    def test_a_lane_named_like_a_report_key_keeps_its_working_line_under_changes(self):
        for name in ("viewers", "viewer-x", "memory", "scratch"):
            with self.subTest(name=name):
                lane_entries.add_entry(name, str(self.worktree), str(self.root), f"branch-{name}", "brief", "")
                self.addCleanup(self.remove_lane_if_present, name)
                self.stub_agents([self.agent("idle")])
                self.run_status("--changes")
                self.stub_agents([self.agent("working")])

                again = self.run_status("--changes")

                self.assertEqual(again.stdout, f"{name}: working\n", again.stderr)
                lane_entries.remove_entry(name)

    def test_no_lanes_still_reports_an_oversized_viewer(self):
        write_stub(self.bin_dir / "herdr-api", "exit 1")
        pid = self.live_hunk()
        self.stub_viewer_rows([self.viewer_row("w1_p2", self.root, pid)], TINY_CAP)

        finished = self.run_status()

        self.assertEqual(finished.returncode, 1, finished.stderr)
        self.assertRegex(finished.stdout, rf"^viewer {re.escape(str(self.root))}: .* \(pane w1_p2, pid {pid}\)\n$")

    def test_changes_prints_a_viewer_line_once(self):
        pid = self.live_hunk()
        self.stub_viewer_rows([self.viewer_row("w1_p2", self.root, pid)], TINY_CAP)

        first = self.run_status("--changes")
        again = self.run_status("--changes")

        self.assertEqual((first.returncode, again.returncode, again.stdout), (1, 0, ""), first.stderr)
        self.assertIn(f"pid {pid})", first.stdout)

    def test_changes_prints_a_growing_viewer_once(self):
        pid = self.live_hunk()
        self.stub_viewer_rows([self.viewer_row("w1_p2", self.root, pid)], TINY_CAP)
        rss_file = self.root / "rss"
        real_ps = shutil.which("ps")
        write_stub(
            self.bin_dir / "ps", f'case "$*" in\n  *rss=*) cat "{rss_file}" ;;\n  *) exec {real_ps} "$@" ;;\nesac'
        )
        rss_file.write_text("2048\n")

        first = self.run_status("--changes")
        rss_file.write_text("4096\n")
        grown = self.run_status("--changes")
        plain = self.run_status()

        self.assertEqual(first.returncode, 1, first.stderr)
        self.assertIn(system_resources.size_text(2048 * 1024), first.stdout)
        self.assertEqual((grown.returncode, grown.stdout), (0, ""), grown.stderr)
        self.assertIn(system_resources.size_text(4096 * 1024), plain.stdout)

    def test_changes_prints_a_viewer_only_when_it_is_over_the_cap(self):
        pid = self.live_hunk()
        cap_kilobytes = 1024
        self.stub_viewer_rows([self.viewer_row("w1_p2", self.root, pid)], cap_kilobytes * 1024)
        rss_file = self.root / "rss"
        real_ps = shutil.which("ps")
        write_stub(
            self.bin_dir / "ps", f'case "$*" in\n  *rss=*) cat "{rss_file}" ;;\n  *) exec {real_ps} "$@" ;;\nesac'
        )
        rss_file.write_text(f"{cap_kilobytes}\n")

        at_cap = self.run_status("--changes")
        rss_file.write_text(f"{cap_kilobytes + 1}\n")
        over_cap = self.run_status("--changes")

        self.assertEqual((at_cap.returncode, at_cap.stdout), (0, ""), at_cap.stderr)
        self.assertEqual(over_cap.returncode, 1, over_cap.stderr)
        self.assertIn(system_resources.size_text((cap_kilobytes + 1) * 1024), over_cap.stdout)

    def test_two_viewers_under_one_root_print_one_line_each(self):
        first_pid = self.live_hunk()
        second_pid = self.live_hunk()
        rows = [self.viewer_row("w1_p1", self.root, first_pid), self.viewer_row("w1_p2", self.root, second_pid)]
        self.stub_viewer_rows(rows, TINY_CAP)

        finished = self.run_status()

        lines = finished.stdout.splitlines()
        self.assertEqual(len(lines), 2, finished.stdout)
        self.assertIn(f"pane w1_p1, pid {first_pid})", lines[0])
        self.assertIn(f"pane w1_p2, pid {second_pid})", lines[1])

    def test_a_ps_failure_on_one_viewer_keeps_the_other_viewers_lines(self):
        bad_pid = self.live_hunk()
        good_pid = self.live_hunk()
        rows = [self.viewer_row("w1_p1", self.root, bad_pid), self.viewer_row("w1_p2", self.root, good_pid)]
        self.stub_viewer_rows(rows, TINY_CAP)
        real_ps = shutil.which("ps")
        write_stub(
            self.bin_dir / "ps",
            f'case "$*" in\n  *"-p {bad_pid}") echo broken >&2; exit 2 ;;\n  *) exec {real_ps} "$@" ;;\nesac',
        )

        finished = self.run_status()

        self.assertEqual(finished.returncode, 1, finished.stderr)
        self.assertRegex(finished.stdout, r"viewers: cannot read \(.*ps.*\)\n")
        self.assertIn(f"pane w1_p2, pid {good_pid})", finished.stdout)

    def test_changes_prints_only_the_viewer_whose_line_changed(self):
        first_pid = self.live_hunk()
        second_pid = self.live_hunk()
        replacement_pid = self.live_hunk()
        rows = [self.viewer_row("w1_p1", self.root, first_pid), self.viewer_row("w1_p2", self.root, second_pid)]
        self.stub_viewer_rows(rows, TINY_CAP)
        self.run_status("--changes")
        rows[1] = self.viewer_row("w1_p2", self.root, replacement_pid)
        self.stub_viewer_rows(rows, TINY_CAP)

        changed = self.run_status("--changes")

        self.assertEqual(changed.returncode, 1, changed.stderr)
        self.assertEqual(len(changed.stdout.splitlines()), 1, changed.stdout)
        self.assertIn(f"pane w1_p2, pid {replacement_pid})", changed.stdout)

    def test_changes_prints_no_working_line_when_a_viewer_drops(self):
        pid = self.live_hunk()
        self.stub_viewer_rows([self.viewer_row("w1_p2", self.root, pid)], TINY_CAP)
        self.run_status("--changes")
        self.stub_viewer_rows([], TINY_CAP)

        dropped = self.run_status("--changes")

        self.assertEqual((dropped.returncode, dropped.stdout), (0, ""), dropped.stderr)

    def test_a_small_cap_prints_the_cap_in_kb(self):
        pid = self.live_hunk()
        self.stub_viewer_rows([self.viewer_row("w1_p2", self.root, pid)], 1024)

        finished = self.run_status()

        self.assertRegex(finished.stdout, r"over 1 KB cap \(pane")

    def test_memory_under_the_threshold_prints_the_memory_line(self):
        finished = self.run_status(LANE_STATUS_MIN_MEMORY_GB="100000")

        self.assertEqual(finished.returncode, 1, finished.stderr)
        self.assertRegex(finished.stdout, r"^memory: \d+\.\d GB available, under 100000 GB\n$")

    def test_unreadable_memory_prints_the_cannot_read_line(self):
        finished = self.run_status_on_unknown_platform("1")

        self.assertEqual((finished.returncode, finished.stdout), (1, "memory: cannot read\n"), finished.stderr)

    def test_a_bad_memory_threshold_exits_2_even_when_memory_is_unreadable(self):
        finished = self.run_status_on_unknown_platform("bad")

        self.assertEqual(finished.returncode, 2)
        self.assertIn("LANE_STATUS_MIN_MEMORY_GB", finished.stderr)

    def test_thresholds_are_checked_even_when_their_path_is_not_taken(self):
        for variable in ("LANE_STATUS_SCRATCH_CAP_GB", "LANE_STATUS_MIN_MEMORY_GB"):
            with self.subTest(variable=variable):
                finished = self.run_status(**{variable: "bad"})

                self.assertEqual(finished.returncode, 2)
                self.assertIn(variable, finished.stderr)

    def test_a_threshold_that_is_nan_inf_or_not_a_number_exits_2_naming_the_variable(self):
        for value in ("nan", "inf", "lots"):
            with self.subTest(value=value):
                finished = self.run_status(LANE_STATUS_MIN_SCRATCH_GB=value)

                self.assertEqual(finished.returncode, 2)
                self.assertIn("LANE_STATUS_MIN_SCRATCH_GB", finished.stderr)

    def test_the_memory_threshold_is_8_gb_when_the_variable_is_unset(self):
        spec = importlib.util.spec_from_file_location("lane_status_under_test", LANE_STATUS)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with mock.patch.dict(os.environ):
            os.environ.pop("LANE_STATUS_MIN_MEMORY_GB", None)
            threshold = module.threshold_gb("LANE_STATUS_MIN_MEMORY_GB")
        self.assertEqual(8, threshold)

        with mock.patch.object(module.system_resources, "memory_available_gb", return_value=7.9):
            under = module.memory_lines(threshold)
        with mock.patch.object(module.system_resources, "memory_available_gb", return_value=8.0):
            at = module.memory_lines(threshold)
        self.assertEqual(["memory: 7.9 GB available, under 8 GB"], under)
        self.assertEqual([], at)


if __name__ == "__main__":
    unittest.main()
