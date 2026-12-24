"""Continue-prompt tests for scripts/.local/bin/herdr-wake-limited.

Checks continue prompts sent to a pane whose transcript ends on a cleared usage-limit or server
error: eligibility, wait margins, age cap, input-line detection, retry cap, and resumed-file state.
"""

import datetime
import json
import os
import unittest

from herdr_wake_limited_fixture import (
    PROMPT_MARKER,
    RESET_AN_HOUR_AGO,
    RESET_PROMPT,
    HerdrWakeLimitedTestBase,
    assistant_turn,
)


class HerdrWakeLimitedResumeTest(HerdrWakeLimitedTestBase):
    def test_a_pane_past_its_usage_limit_reset_gets_one_continue_prompt(self):
        self.stage_error("rate_limit", apiErrorStatus=429, quotaLimits={"resetsAt": RESET_AN_HOUR_AGO})

        first = self.run_wake()
        second = self.run_wake()

        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertEqual(len(self.prompts()), 1)
        self.assertRegex(self.prompts()[0], r"^wS:p1 Your last turn stopped on an API error .*Go on with the task")
        self.assertIn("resumed wS:p1 /work/a", first.stdout)
        self.assertEqual(self.sent_keys(), [])

    def test_a_reset_in_rate_limit_info_is_read(self):
        self.stage_error("rate_limit", apiErrorParams={"rate_limit_info": {"resetsAt": RESET_AN_HOUR_AGO}})

        self.run_wake()

        self.assertEqual(len(self.prompts()), 1)

    def test_an_overloaded_pane_gets_a_resume_prompt(self):
        self.stage_error("server_error", apiErrorStatus=529)

        self.run_wake()

        self.assertEqual(len(self.prompts()), 1)

    def test_a_usage_limit_that_has_not_reset_gets_nothing(self):
        self.stage_error("rate_limit", quotaLimits={"resetsAt": 4000000000})

        self.run_wake()

        self.assertEqual(self.prompts(), [])

    def test_a_pane_whose_turn_ended_normally_gets_nothing(self):
        self.write_transcript("s-1", assistant_turn())
        self.set_panes(self.stopped_pane())

        finished = self.run_wake()

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(self.prompts(), [])

    def test_a_login_or_billing_error_gets_no_resume_prompt(self):
        for error in ("authentication_failed", "billing_error"):
            with self.subTest(error=error):
                self.stage_error(error, uuid=f"e-{error}")

                self.run_wake()

                self.assertEqual(self.prompts(), [])

    def test_a_working_pane_gets_no_resume_prompt(self):
        self.write_transcript("s-1", self.api_error("e-1", "server_error"))
        self.set_panes(self.stopped_pane(status="working"))

        self.run_wake()

        self.assertEqual(self.prompts(), [])

    def test_a_pane_at_the_reset_prompt_gets_enter_and_no_resume_prompt(self):
        self.stage_error("rate_limit", text=RESET_PROMPT, quotaLimits={"resetsAt": RESET_AN_HOUR_AGO})

        self.run_wake()

        self.assertEqual(self.sent_keys(), ["wS:p1 enter"])
        self.assertEqual(self.prompts(), [])

    def test_under_tuios_no_resume_prompt_goes_out(self):
        self.stage_error()

        self.run_wake(tuios=True)

        self.assertEqual(self.prompts(), [])

    def test_a_failed_prompt_is_named_and_retried_next_run(self):
        self.stage_error()
        (self.state_dir / "no-prompt").touch()

        failed = self.run_wake()
        (self.state_dir / "no-prompt").unlink()
        self.run_wake()

        self.assertIn("wS:p1", failed.stderr)
        self.assertEqual(len(self.prompts()), 1)

    def test_an_error_record_with_no_string_uuid_gets_no_prompt(self):
        for label, change in (("missing", None), ("integer", 7)):
            with self.subTest(label):
                record = self.api_error("e-1", "server_error")
                del record["uuid"]
                if change is not None:
                    record["uuid"] = change
                self.write_transcript("s-1", record)
                self.set_panes(self.stopped_pane())

                result = self.run_wake()

                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(self.prompts(), [])
                self.assertEqual(self.resumed_uuids(), [])

    def test_a_pane_with_no_session_or_no_transcript_gets_no_prompt(self):
        no_session = {"wS:p1": {"cwd": "/work/a", "text": "> "}}
        for label, panes in (("no session", no_session), ("no transcript", self.stopped_pane(session="s-missing"))):
            with self.subTest(label):
                self.set_panes(panes)

                result = self.run_wake()

                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(self.prompts(), [])
                self.assertEqual(self.resumed_uuids(), [])

    @unittest.skipIf(os.geteuid() == 0, "root ignores chmod 0")
    def test_a_failed_transcript_read_keeps_the_answered_uuid_so_the_pane_is_not_prompted_twice(self):
        self.stage_error()
        self.run_wake()

        with self.unreadable_transcript():
            unreadable = self.run_wake()
        self.run_wake()

        self.assertEqual(unreadable.returncode, 0, unreadable.stderr)
        self.assertIn("could not read", unreadable.stderr)
        self.assertEqual(len(self.prompts()), 1)
        self.assertEqual(self.resumed_uuids(), ["e-1"])

    def test_a_working_pane_keeps_its_answered_uuid_so_it_is_not_prompted_again_when_idle(self):
        self.stage_error()
        self.run_wake()

        self.set_panes(self.stopped_pane(status="working"))
        self.run_wake()
        self.set_panes(self.stopped_pane(status="idle"))
        self.run_wake()

        self.assertEqual(len(self.prompts()), 1)
        self.assertEqual(self.resumed_uuids(), ["e-1"])

    def test_a_new_error_after_a_resume_gets_its_own_prompt(self):
        self.stage_error()
        self.run_wake()

        self.write_transcript("s-1", self.api_error("e-2", "server_error"))
        self.run_wake()

        self.assertEqual(len(self.prompts()), 2)
        self.assertEqual(self.resumed_uuids(), ["e-2"])

    def test_a_pane_whose_every_resume_hits_a_new_server_error_gets_at_most_3_prompts(self):
        self.stage_error()
        runs = []
        error_number = 1
        for _ in range(8):
            prompts_before = len(self.prompts())
            runs.append(self.run_wake())
            if len(self.prompts()) > prompts_before:
                # The resumed turn hits the outage again and writes a new error record.
                error_number += 1
                self.write_transcript("s-1", self.api_error(f"e-{error_number}", "server_error"))

        gave_up = [run.stdout for run in runs if "gave up wS:p1 /work/a" in run.stdout]
        self.assertEqual(len(self.prompts()), 3)
        self.assertEqual(len(gave_up), 1)
        self.assertEqual(self.resumed_counts(), {"s-1": 3})

    def test_the_count_resets_after_a_turn_that_ends_normally(self):
        self.set_panes(self.stopped_pane())
        for number in (1, 2):
            self.write_transcript("s-1", self.api_error(f"e-{number}", "server_error"))
            self.run_wake()
        self.write_transcript("s-1", assistant_turn())
        self.run_wake()
        self.assertEqual(json.loads(self.resumed_file().read_text()), {})

        for number in (3, 4, 5, 6):
            self.write_transcript("s-1", self.api_error(f"e-{number}", "server_error"))
            self.run_wake()

        self.assertEqual(len(self.prompts()), 5)
        self.assertEqual(self.resumed_counts(), {"s-1": 3})

    def test_a_resumed_file_in_the_old_uuid_list_format_is_read_as_one_resume(self):
        self.write_resumed('["e-1"]')
        self.stage_error()

        first = self.run_wake()
        self.write_transcript("s-1", self.api_error("e-2", "server_error"))
        second = self.run_wake()

        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertEqual(len(self.prompts()), 1)
        self.assertEqual(self.resumed_counts(), {"s-1": 2})

    def test_records_written_after_the_error_do_not_hide_it(self):
        # The tail Claude Code writes after a usage-limit error: a turn duration, a last prompt, a cost state.
        trailing = [
            {"type": "system", "subtype": "turn_duration", "durationMs": 10},
            {"type": "last-prompt", "lastPrompt": "go"},
            {"type": "cost-state", "cost": 0.1},
        ]
        self.stage_error("rate_limit", trailing=trailing, quotaLimits={"resetsAt": RESET_AN_HOUR_AGO})

        self.run_wake()

        self.assertEqual(len(self.prompts()), 1)

    def test_a_login_text_under_a_server_error_gets_no_resume_prompt(self):
        login_message = {"role": "assistant", "content": [{"type": "text", "text": "Please run /login"}]}
        self.stage_error("server_error", message=login_message)

        self.run_wake()

        self.assertEqual(self.prompts(), [])

    def test_a_usage_limit_waits_a_minute_past_its_reset(self):
        now = int(datetime.datetime.now(datetime.timezone.utc).timestamp())
        cases = {"reset 30 seconds ago": (now - 30, 0), "reset 2 minutes ago": (now - 120, 1)}
        for name, (resets_at, expected) in cases.items():
            with self.subTest(name):
                self.reset_prompts_and_resumed()
                self.stage_error("rate_limit", quotaLimits={"resetsAt": resets_at})

                self.run_wake()

                self.assertEqual(len(self.prompts()), expected)

    def test_a_server_error_waits_five_minutes(self):
        now = datetime.datetime.now(datetime.timezone.utc)
        cases = {"just now": (now, 0), "six minutes ago": (now - datetime.timedelta(minutes=6), 1)}
        for name, (stamp, expected) in cases.items():
            with self.subTest(name):
                self.reset_prompts_and_resumed()
                self.stage_error("server_error", timestamp=stamp.isoformat())

                self.run_wake()

                self.assertEqual(len(self.prompts()), expected)

    def test_a_usage_limit_with_no_reset_time_gets_nothing(self):
        self.stage_error("rate_limit")

        self.run_wake()

        self.assertEqual(self.prompts(), [])

    def test_a_pane_that_shows_a_reset_prompt_after_its_resume_is_not_prompted_again(self):
        self.stage_error()
        self.run_wake()
        self.set_panes(self.stopped_pane(text=RESET_PROMPT))
        self.run_wake()
        self.set_panes(self.stopped_pane())

        self.run_wake()

        self.assertEqual(len(self.prompts()), 1)
        self.assertEqual(self.resumed_uuids(), ["e-1"])

    def test_under_tuios_the_resumed_file_is_neither_read_nor_written(self):
        self.stage_error()

        self.run_wake(tuios=True)
        self.assertFalse(self.resumed_file().exists())

        self.write_resumed('["old"]')
        self.run_wake(tuios=True)
        self.assertEqual(self.resumed_file().read_text(), '["old"]')

    def test_an_error_id_is_dropped_once_its_pane_no_longer_ends_on_it(self):
        self.stage_error()
        self.run_wake()
        self.assertEqual(self.resumed_uuids(), ["e-1"])
        self.write_transcript("s-1", self.api_error("e-1", "server_error"), trailing=[assistant_turn()])

        self.run_wake()
        self.assertEqual(self.resumed_uuids(), [])

    def test_a_corrupt_resumed_file_is_rewritten_after_one_prompt(self):
        self.write_resumed("not json")
        self.stage_error()

        first = self.run_wake()
        second = self.run_wake()

        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertEqual(len(self.prompts()), 1)
        self.assertEqual(self.resumed_uuids(), ["e-1"])

    def test_an_unwritable_resumed_file_is_named_and_the_pane_is_still_prompted(self):
        blocker = self.make_blocker()
        self.stage_error()

        finished = self.run_wake(state_home=blocker)

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(len(self.prompts()), 1)
        self.assertIn(str(blocker / "herdr-wake-limited.resumed"), finished.stderr)

    def test_an_error_id_is_dropped_once_its_pane_is_gone(self):
        self.stage_error()
        self.run_wake()
        self.assertEqual(self.resumed_uuids(), ["e-1"])

        self.set_panes({})
        self.run_wake()
        self.assertEqual(self.resumed_uuids(), [])

    def test_a_pane_whose_screen_read_fails_gets_no_resume_prompt_that_run(self):
        self.write_transcript("s-1", self.api_error("e-1", "server_error"))
        self.set_panes(self.stopped_pane(fail_read=True))

        failed = self.run_wake()

        self.assertEqual(failed.returncode, 0, failed.stderr)
        self.assertEqual(self.prompts(), [])
        self.set_panes(self.stopped_pane())
        self.run_wake()
        self.assertEqual(len(self.prompts()), 1)

    def test_a_pane_with_a_half_typed_reply_gets_no_resume_prompt(self):
        self.write_transcript("s-1", self.api_error("e-1", "server_error"))
        boxed = "● API Error\n╭──────────────╮\n│ > half a rep │\n╰──────────────╯\n  ? for shortcuts"
        bare = f"● API Error\n────────\n{PROMPT_MARKER} half a reply\n────────"
        for screen in (boxed, bare):
            self.set_panes(self.stopped_pane(text=screen))
            self.run_wake()
            self.assertEqual(self.prompts(), [], screen)

    def test_a_multi_row_draft_above_the_real_footer_gets_no_resume_prompt(self):
        self.write_transcript("s-1", self.api_error("e-1", "server_error"))
        rule = "─" * 20
        footer = f"{rule}\n➜ [Opus 5.5] repo git:(main)\n[███ 112k]\n⏵⏵ auto mode on"
        drafts = {
            "three rows": f"{PROMPT_MARKER} first row\nsecond row\nthird row",
            "two rows": f"{PROMPT_MARKER} first row\nsecond row",
            "four rows": f"{PROMPT_MARKER} first row\nsecond row\nthird row\nfourth row",
        }
        for name, draft in drafts.items():
            with self.subTest(name):
                self.set_panes(self.stopped_pane(text=f"● API Error\n{rule}\n{draft}\n{footer}"))
                self.run_wake()
                self.assertEqual(self.prompts(), [], name)

    def test_an_empty_input_line_above_a_tall_footer_gets_the_resume_prompt(self):
        footer = "\n".join(f"status row {number}" for number in range(8))
        self.stage_error(text=f"● API Error\n────\n{PROMPT_MARKER} \n────\n{footer}")

        self.run_wake()

        self.assertEqual(len(self.prompts()), 1)

    def test_a_screen_with_no_input_line_gets_no_resume_prompt(self):
        self.stage_error(text="● API Error\nsome output")

        self.run_wake()

        self.assertEqual(self.prompts(), [])

    @unittest.skipIf(os.geteuid() == 0, "root ignores chmod 0")
    def test_a_run_with_an_unreadable_transcript_keeps_every_answered_uuid(self):
        self.write_transcript("s-1", self.api_error("e-1", "server_error"))
        self.write_transcript("s-2", self.api_error("e-2", "server_error"))
        self.set_panes(
            {
                "wS:p1": {"cwd": "/work/a", "text": "> ", "session": "s-1"},
                "wS:p2": {"cwd": "/work/a", "text": "> ", "session": "s-2"},
            }
        )
        self.run_wake()

        with self.unreadable_transcript():
            self.run_wake()

        self.assertEqual(len(self.prompts()), 2)
        self.assertEqual(sorted(self.resumed_uuids()), ["e-1", "e-2"])

    def test_the_last_marker_line_decides_whether_the_input_holds_text(self):
        self.write_transcript("s-1", self.api_error("e-1", "server_error"))
        screens = {
            "quoted marker above an empty input": (
                f"{PROMPT_MARKER} an old quoted line\n● API Error\n────\n{PROMPT_MARKER} \n────",
                1,
            ),
            "empty marker above a typed input": (
                f"{PROMPT_MARKER} \n● API Error\n────\n{PROMPT_MARKER} half a reply\n────",
                0,
            ),
        }
        for name, (screen, expected_prompts) in screens.items():
            with self.subTest(name):
                self.reset_prompts_and_resumed()
                self.set_panes(self.stopped_pane(text=screen))
                self.run_wake()
                self.assertEqual(len(self.prompts()), expected_prompts, name)

    def test_an_empty_or_placeholder_input_line_still_gets_the_resume_prompt(self):
        self.write_transcript("s-1", self.api_error("e-1", "server_error"))
        empty = "● API Error\n╭──────────────╮\n│ >            │\n╰──────────────╯"
        placeholder = f'● API Error\n────────\n{PROMPT_MARKER} Try "fix lint errors"\n────────'
        for screen in (empty, placeholder):
            self.reset_prompts_and_resumed()
            self.set_panes(self.stopped_pane(text=screen))
            self.run_wake()
            self.assertEqual(len(self.prompts()), 1, screen)

    def test_an_error_whose_resume_time_passed_over_a_day_ago_gets_no_prompt(self):
        week_ago = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=7)
        cases = {
            "server error": self.api_error("e-1", "server_error", timestamp=week_ago.isoformat()),
            "usage limit": self.api_error(
                "e-2", "rate_limit", quotaLimits={"resetsAt": int(week_ago.timestamp())}, timestamp=week_ago.isoformat()
            ),
        }
        for name, record in cases.items():
            with self.subTest(name):
                self.write_transcript("s-1", record)
                self.set_panes(self.stopped_pane())

                finished = self.run_wake()

                self.assertEqual(finished.returncode, 0, finished.stderr)
                self.assertEqual(self.prompts(), [])


if __name__ == "__main__":
    unittest.main()
