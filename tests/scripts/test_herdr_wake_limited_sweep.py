"""Lane-sweep tests for scripts/.local/bin/herdr-wake-limited."""

import os
import sys
import time
import unittest
from unittest import mock

import toolkit_paths
from herdr_wake_limited_fixture import (
    RESET_AN_HOUR_AGO,
    RESET_PROMPT,
    HerdrWakeLimitedTestBase,
    load_wake_module,
)
from stubs import write_stub

sys.path.insert(0, str(toolkit_paths.LIB_DIR))
import process_group


class HerdrWakeLimitedSweepTest(HerdrWakeLimitedTestBase):
    def stub_sweep(self, body="exit 0"):
        """A herdr-lane-sweep beside the script that appends a line to the returned file on each call."""
        sweep_calls = self.root / "sweep-calls"
        write_stub(self.bin_dir / "herdr-lane-sweep", f"echo called >> {sweep_calls}\n{body}")
        return sweep_calls

    def sweep_log(self):
        return (self.root / "xdg-state" / "herdr-lane-sweep.log").read_text()

    def sweep_calls(self, sweep_calls):
        return sweep_calls.read_text().splitlines() if sweep_calls.exists() else []

    def test_the_lane_sweep_runs_on_the_first_call_not_within_ten_minutes_and_again_once_the_stamp_is_old(self):
        sweep_calls = self.stub_sweep("echo swept")
        stamp = self.root / "xdg-state" / "herdr-lane-sweep.stamp"
        self.set_panes({})

        first = self.run_wake()
        second = self.run_wake()

        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertEqual(len(self.sweep_calls(sweep_calls)), 1)
        self.assertEqual(first.stdout, "")
        self.assertEqual(self.sweep_log(), "swept\n")

        recent = time.time() - 9 * 60
        os.utime(stamp, (recent, recent))
        self.run_wake()
        self.assertEqual(len(self.sweep_calls(sweep_calls)), 1)

        old = time.time() - 11 * 60
        os.utime(stamp, (old, old))
        self.run_wake()
        self.assertEqual(len(self.sweep_calls(sweep_calls)), 2)

    def test_the_wake_run_waits_for_the_lane_sweep_to_finish(self):
        self.stub_sweep("sleep 1; echo finished >> " + str(self.root / "sweep-done"))
        self.set_panes({})

        finished = self.run_wake()

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertTrue((self.root / "sweep-done").exists(), "the wake run returned before the sweep finished")

    def test_a_hung_lane_sweep_and_its_children_are_killed_at_the_cap_and_the_kill_is_logged(self):
        child_pid_file = self.root / "child-pid"
        self.stub_sweep(f"sleep 60 &\necho $! > {child_pid_file}\nsleep 60")
        wake = load_wake_module(self.bin_dir / "herdr-wake-limited")
        wake.SWEEP_TIMEOUT_SECONDS = 1

        started = time.monotonic()
        with mock.patch.dict(os.environ, {"XDG_STATE_HOME": str(self.root / "xdg-state")}):
            wake.run_lane_sweep()
        elapsed = time.monotonic() - started

        self.assertLess(elapsed, 10, "the wake run did not return after the cap")
        self.assertIn("killed after 1s", self.sweep_log())
        child_pid = int(child_pid_file.read_text())
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and process_group.pid_is_alive(child_pid):
            time.sleep(0.1)
        self.assertFalse(process_group.pid_is_alive(child_pid), "the sweep's child survived the kill")

    def test_an_unwritable_sweep_stamp_is_named_and_the_wake_run_is_unchanged(self):
        sweep_calls = self.stub_sweep()
        self.set_pane(RESET_PROMPT)
        stamp = self.root / "xdg-state" / "herdr-lane-sweep.stamp"
        stamp.parent.mkdir(parents=True)
        # A dangling link: touching it tries to create a file in a folder that does not exist.
        stamp.symlink_to(self.root / "no-such-dir" / "x")

        finished = self.run_wake()

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(finished.stdout, "woke wS:p1 /work/a\n")
        self.assertIn("could not write", finished.stderr)
        self.assertEqual(self.sweep_calls(sweep_calls), [])

    def test_an_unwritable_sweep_log_is_named_and_the_wake_run_is_unchanged(self):
        sweep_calls = self.stub_sweep()
        self.set_pane(RESET_PROMPT)
        (self.root / "xdg-state" / "herdr-lane-sweep.log").mkdir(parents=True)

        finished = self.run_wake()

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(finished.stdout, "woke wS:p1 /work/a\n")
        self.assertIn("herdr-lane-sweep.log", finished.stderr)
        self.assertEqual(self.sweep_calls(sweep_calls), [])

    def test_a_failing_lane_sweep_leaves_the_wake_run_and_its_exit_code_as_before(self):
        sweep_calls = self.stub_sweep("echo sweep-broke >&2; exit 3")
        self.set_pane(RESET_PROMPT)

        finished = self.run_wake()

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(self.sent_keys(), ["wS:p1 enter"])
        self.assertEqual(finished.stdout, "woke wS:p1 /work/a\n")
        self.assertEqual(finished.stderr, "")
        self.assertEqual(len(self.sweep_calls(sweep_calls)), 1)
        self.assertIn("sweep-broke", self.sweep_log())

        self.run_wake()
        self.assertEqual(
            len(self.sweep_calls(sweep_calls)), 1, "a failed sweep is stamped, so it waits for the interval"
        )

    def test_a_missing_lane_sweep_is_logged_and_the_wake_run_is_unchanged(self):
        self.set_pane(RESET_PROMPT)

        finished = self.run_wake()

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(self.sent_keys(), ["wS:p1 enter"])
        self.assertEqual(finished.stderr, "")
        self.assertEqual(finished.stdout, "woke wS:p1 /work/a\n")
        self.assertIn("could not run", self.sweep_log())

    def test_no_lane_sweep_runs_under_tuios(self):
        sweep_calls = self.stub_sweep()
        self.set_panes({})

        finished = self.run_wake(tuios=True)

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(self.sweep_calls(sweep_calls), [])
        self.assertFalse((self.root / "xdg-state" / "herdr-lane-sweep.stamp").exists())

    def test_no_lane_sweep_runs_when_herdr_gives_no_agent_list(self):
        sweep_calls = self.stub_sweep()
        (self.state_dir / "no-answer").write_text("")

        finished = self.run_wake()

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(self.sweep_calls(sweep_calls), [])
        self.assertFalse((self.root / "xdg-state" / "herdr-lane-sweep.stamp").exists())

    def test_one_run_sends_the_resume_prompt_and_also_starts_the_lane_sweep(self):
        sweep_calls = self.stub_sweep()
        self.stage_error("rate_limit", apiErrorStatus=429, quotaLimits={"resetsAt": RESET_AN_HOUR_AGO})

        finished = self.run_wake()

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(len(self.prompts()), 1)
        self.assertEqual(len(self.sweep_calls(sweep_calls)), 1)


if __name__ == "__main__":
    unittest.main()
