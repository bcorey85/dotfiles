"""Reset-prompt and runner tests for scripts/.local/bin/herdr-wake-limited.

Behavior-specific suites live alongside this file:
- test_herdr_wake_limited_login.py (login-expiry notifications)
- test_herdr_wake_limited_resume.py (continue prompts after API errors)
- test_herdr_wake_limited_sweep.py (periodic lane sweep)
"""

import fcntl
import os
import time
import unittest
from unittest import mock

from herdr_wake_limited_fixture import (
    NORMAL_WAIT,
    RESET_PROMPT,
    HerdrWakeLimitedTestBase,
    load_wake_module,
)
from stubs import write_stub


class HerdrWakeLimitedTest(HerdrWakeLimitedTestBase):
    def test_a_pane_at_the_reset_prompt_gets_one_enter_and_one_log_line(self):
        self.set_panes(
            {"wS:p1": {"cwd": "/work/a", "text": RESET_PROMPT}, "wS:p2": {"cwd": "/work/b", "text": "all done"}}
        )

        finished = self.run_wake()

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(self.sent_keys(), ["wS:p1 enter"])
        self.assertIn("wS:p1", finished.stdout)
        self.assertIn("/work/a", finished.stdout)
        log_lines = self.log_file.read_text().splitlines()
        self.assertEqual(len(log_lines), 1)
        self.assertTrue(log_lines[0].endswith(" wS:p1 /work/a"), log_lines[0])

    def test_panes_without_both_phrases_get_no_keys(self):
        self.set_panes(
            {
                "wS:p1": {"cwd": "/work/a", "text": NORMAL_WAIT},
                "wS:p2": {"cwd": "/work/b", "text": "idle prompt\n>"},
                "wS:p3": {"cwd": "/work/c", "text": "Your usage limit has reset"},
                "wS:p4": {"cwd": "/work/d", "text": "Press enter to continue"},
            }
        )

        finished = self.run_wake()

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(self.sent_keys(), [])
        self.assertFalse(self.log_file.exists())

    def test_a_pane_quoting_the_phrases_above_its_bottom_lines_gets_no_keys(self):
        quoted = RESET_PROMPT + "\n" + "\n".join(f"later line {n}" for n in range(8))
        self.set_pane(quoted)

        finished = self.run_wake()

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(self.sent_keys(), [])

    def test_a_phrase_wrapped_by_a_narrow_pane_still_gets_enter(self):
        self.set_pane("Your usage limit has\nreset\nPress enter to\ncontinue")

        finished = self.run_wake()

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(self.sent_keys(), ["wS:p1 enter"])

    def test_working_and_blocked_panes_get_no_keys_even_at_the_reset_prompt(self):
        self.set_panes(
            {
                "wS:p1": {"cwd": "/work/a", "text": RESET_PROMPT, "status": "working"},
                "wS:p2": {"cwd": "/work/b", "text": RESET_PROMPT, "status": "blocked"},
            }
        )

        finished = self.run_wake()

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(self.sent_keys(), [])
        self.assertFalse(self.log_file.exists())

    def test_a_done_pane_at_the_reset_prompt_gets_enter(self):
        self.set_pane(RESET_PROMPT, status="done")

        finished = self.run_wake()

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(self.sent_keys(), ["wS:p1 enter"])

    def test_a_non_claude_pane_at_the_reset_prompt_gets_no_keys(self):
        self.set_pane(RESET_PROMPT, kind="shell")

        finished = self.run_wake()

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(self.sent_keys(), [])
        self.assertFalse(self.log_file.exists())

    def test_a_failed_send_keys_is_named_and_the_next_pane_still_gets_enter(self):
        self.set_panes(
            {
                "wS:p1": {"cwd": "/work/a", "text": RESET_PROMPT, "fail_keys": True},
                "wS:p2": {"cwd": "/work/b", "text": RESET_PROMPT},
            }
        )

        finished = self.run_wake()

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertIn("wS:p1", finished.stderr)
        self.assertEqual(self.sent_keys(), ["wS:p2 enter"])
        self.assertEqual(finished.stdout, "woke wS:p2 /work/b\n")
        log_lines = self.log_file.read_text().splitlines()
        self.assertEqual(len(log_lines), 1)
        self.assertTrue(log_lines[0].endswith(" wS:p2 /work/b"), log_lines[0])

    def test_an_unwritable_log_is_named_and_the_pane_still_gets_enter(self):
        blocker = self.make_blocker()
        self.set_pane(RESET_PROMPT)

        finished = self.run_wake(state_home=blocker)

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(self.sent_keys(), ["wS:p1 enter"])
        self.assertIn(str(blocker / "herdr-wake-limited.log"), finished.stderr)
        self.assertEqual(finished.stdout, "woke wS:p1 /work/a\n")

    def test_without_xdg_state_home_the_log_lands_under_home(self):
        self.set_pane(RESET_PROMPT)

        finished = self.run_wake(state_home=None)

        self.assertEqual(finished.returncode, 0, finished.stderr)
        log_lines = (self.root / ".local" / "state" / "herdr-wake-limited.log").read_text().splitlines()
        self.assertEqual(len(log_lines), 1)
        self.assertTrue(log_lines[0].endswith(" wS:p1 /work/a"), log_lines[0])

    def test_no_herdr_answer_exits_quietly_with_no_keys(self):
        (self.state_dir / "no-answer").write_text("")

        finished = self.run_wake()

        self.assertEqual(finished.returncode, 0)
        self.assertEqual(finished.stdout, "")
        self.assertEqual(self.sent_keys(), [])

    def test_herdr_api_is_found_in_home_local_bin_when_path_lacks_it(self):
        home_bin = self.root / ".local" / "bin"
        home_bin.mkdir(parents=True)
        (self.bin_dir / "herdr-api").rename(home_bin / "herdr-api")
        self.set_pane(RESET_PROMPT)

        finished = self.run_wake(stub_on_path=False)

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(self.sent_keys(), ["wS:p1 enter"])

    def test_a_herdr_api_call_that_hangs_gives_no_answer_after_the_timeout(self):
        hanging_dir = self.root / "hanging-bin"
        hanging_dir.mkdir()
        write_stub(hanging_dir / "herdr-api", "exec sleep 30")
        module = load_wake_module()
        patched_path = f"{hanging_dir}{os.pathsep}{os.environ['PATH']}"

        with (
            mock.patch.object(module.herdr_agents, "HERDR_CALL_TIMEOUT_SECONDS", 0.5),
            mock.patch.dict(os.environ, {"PATH": patched_path}),
        ):
            started = time.monotonic()
            answer = module.herdr_api("agent", "list")
            elapsed = time.monotonic() - started

        self.assertIsNone(answer)
        self.assertLess(elapsed, 10)

    def test_a_held_lock_skips_prompting(self):
        self.stage_error()
        state_home = self.root / "xdg-state"
        state_home.mkdir(parents=True, exist_ok=True)
        with open(state_home / "herdr-wake-limited.lock", "a", encoding="utf-8") as lock_file:
            fcntl.flock(lock_file, fcntl.LOCK_EX)
            with mock.patch.dict(os.environ, {"HERDR_WAKE_LIMITED_LOCK_TIMEOUT": "0"}):
                finished = self.run_wake()

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(self.prompts(), [])
        self.assertIn("herdr-wake-limited.lock", finished.stderr)

    def test_help_prints_usage_and_sends_nothing(self):
        self.set_pane(RESET_PROMPT)

        finished = self.run_wake("--help")

        self.assertEqual(finished.returncode, 0)
        self.assertIn("Usage: herdr-wake-limited", finished.stdout)
        self.assertEqual(self.sent_keys(), [])
        self.assertFalse(self.log_file.exists())


if __name__ == "__main__":
    unittest.main()
