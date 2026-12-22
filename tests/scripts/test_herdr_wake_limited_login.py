"""Login-expiry notification tests for scripts/.local/bin/herdr-wake-limited."""

import json
import shutil
import unittest

from herdr_wake_limited_fixture import LOGIN_EXPIRED_TAIL, RESET_PROMPT, HerdrWakeLimitedTestBase


class HerdrWakeLimitedLoginTest(HerdrWakeLimitedTestBase):
    def test_a_login_expired_tail_notifies_once_and_sends_no_keys(self):
        self.set_panes({"wS:p1": {"cwd": "/work/a", "text": LOGIN_EXPIRED_TAIL, "status": "done"}})

        finished = self.run_wake()

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(self.sent_keys(), [])
        notices = self.notifications()
        self.assertEqual(len(notices), 1)
        self.assertIn("herdr-wake-limited: login expired", notices[0])
        self.assertIn("wS:p1 in /work/a stopped on ● Login expired · Please run /login", notices[0])
        self.assertIn("--sound request", notices[0])
        self.assertEqual(finished.stdout, "login expired wS:p1 /work/a\n")
        log_lines = self.log_file.read_text().splitlines()
        self.assertEqual(len(log_lines), 1)
        self.assertTrue(log_lines[0].endswith(" wS:p1 /work/a login-expired"), log_lines[0])

    def test_a_corner_glyph_login_line_notifies_and_names_the_line(self):
        corner_line = "⎿ Not logged in · Please run /login"
        self.set_panes({"wS:p1": {"cwd": "/work/a", "text": corner_line, "status": "done"}})

        finished = self.run_wake()

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(self.sent_keys(), [])
        notices = self.notifications()
        self.assertEqual(len(notices), 1)
        self.assertIn(f"stopped on {corner_line}", notices[0])

    def test_the_second_run_does_not_notify_again(self):
        self.set_panes({"wS:p1": {"cwd": "/work/a", "text": LOGIN_EXPIRED_TAIL}})

        self.run_wake()
        second = self.run_wake()

        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertEqual(second.stdout, "")
        self.assertEqual(len(self.notifications()), 1)

    def test_an_unwritable_noticed_file_notifies_on_each_run(self):
        blocker = self.root / "not-a-dir"
        blocker.write_text("")
        self.set_panes({"wS:p1": {"cwd": "/work/a", "text": LOGIN_EXPIRED_TAIL}})

        first = self.run_wake(state_home=blocker)
        second = self.run_wake(state_home=blocker)

        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertEqual(len(self.notifications()), 2)

    def test_a_pane_that_clears_and_expires_again_notifies_again(self):
        self.set_panes({"wS:p1": {"cwd": "/work/a", "text": LOGIN_EXPIRED_TAIL}})
        self.run_wake()
        self.set_panes({"wS:p1": {"cwd": "/work/a", "text": "all done"}})
        self.run_wake()
        self.assertEqual(len(self.notifications()), 1)
        self.assertEqual(json.loads(self.noticed_file.read_text()), [])
        self.set_panes({"wS:p1": {"cwd": "/work/a", "text": "Not logged in · Please run /login"}})

        self.run_wake()

        self.assertEqual(len(self.notifications()), 2)

    def test_a_pane_that_leaves_idle_is_dropped_even_with_the_login_line_on_screen(self):
        self.set_panes({"wS:p1": {"cwd": "/work/a", "text": LOGIN_EXPIRED_TAIL}})
        self.run_wake()
        self.set_panes({"wS:p1": {"cwd": "/work/a", "text": LOGIN_EXPIRED_TAIL, "status": "working"}})

        self.run_wake()

        self.assertEqual(json.loads(self.noticed_file.read_text()), [])
        self.set_panes({"wS:p1": {"cwd": "/work/a", "text": LOGIN_EXPIRED_TAIL}})
        self.run_wake()
        self.assertEqual(len(self.notifications()), 2)

    def test_a_pane_that_disappears_is_dropped_from_the_noticed_list(self):
        self.set_panes({"wS:p1": {"cwd": "/work/a", "text": LOGIN_EXPIRED_TAIL}})
        self.run_wake()
        self.set_panes({"wS:p2": {"cwd": "/work/b", "text": "all done"}})

        self.run_wake()

        self.assertEqual(json.loads(self.noticed_file.read_text()), [])

    def test_a_normal_done_pane_does_not_notify(self):
        self.set_panes({"wS:p1": {"cwd": "/work/a", "text": "all done\n>", "status": "done"}})

        finished = self.run_wake()

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(self.notifications(), [])

    def test_a_quoted_login_phrase_does_not_notify(self):
        quoted = 'The pane said "Login expired · Please run /login" earlier\n> next'
        self.set_panes({"wS:p1": {"cwd": "/work/a", "text": quoted}})

        finished = self.run_wake()

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(self.notifications(), [])

    def test_a_login_expired_pane_under_tuios_is_not_notified(self):
        self.set_panes({"wS:p1": {"cwd": "/work/a", "text": LOGIN_EXPIRED_TAIL}})

        finished = self.run_wake(tuios=True)

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(self.notifications(), [])
        self.assertEqual(finished.stdout, "")
        self.assertFalse(self.noticed_file.exists())
        self.run_wake()
        self.assertEqual(len(self.notifications()), 1)

    def test_a_tuios_run_leaves_the_herdr_noticed_list_alone(self):
        self.set_panes({"wS:p1": {"cwd": "/work/a", "text": LOGIN_EXPIRED_TAIL}})
        self.run_wake()
        self.set_panes({"tuios:1": {"cwd": "/work/t", "text": "all done"}})

        self.run_wake(tuios=True)

        self.assertEqual(json.loads(self.noticed_file.read_text()), ["wS:p1"])

    def test_a_herdr_outage_keeps_the_noticed_list(self):
        self.set_panes({"wS:p1": {"cwd": "/work/a", "text": LOGIN_EXPIRED_TAIL}})
        self.run_wake()
        (self.state_dir / "no-answer").write_text("")

        outage = self.run_wake()

        self.assertEqual(outage.returncode, 0)
        self.assertEqual(json.loads(self.noticed_file.read_text()), ["wS:p1"])
        (self.state_dir / "no-answer").unlink()
        self.run_wake()
        self.assertEqual(len(self.notifications()), 1)

    def test_a_failed_read_of_an_announced_pane_does_not_renotify(self):
        self.set_panes({"wS:p1": {"cwd": "/work/a", "text": LOGIN_EXPIRED_TAIL}})
        self.run_wake()
        self.set_panes({"wS:p1": {"cwd": "/work/a", "text": LOGIN_EXPIRED_TAIL, "fail_read": True}})
        self.run_wake()
        self.set_panes({"wS:p1": {"cwd": "/work/a", "text": LOGIN_EXPIRED_TAIL}})

        self.run_wake()

        self.assertEqual(len(self.notifications()), 1)

    def test_a_failed_notification_is_named_and_retried_next_run(self):
        self.set_panes({"wS:p1": {"cwd": "/work/a", "text": LOGIN_EXPIRED_TAIL}})
        (self.state_dir / "no-notify").write_text("")

        failed = self.run_wake()

        self.assertEqual(failed.returncode, 0, failed.stderr)
        self.assertEqual(failed.stdout, "")
        self.assertFalse(self.log_file.exists())
        self.assertIn("wS:p1", failed.stderr)
        (self.state_dir / "no-notify").unlink()
        retried = self.run_wake()
        self.assertEqual(retried.stdout, "login expired wS:p1 /work/a\n")
        self.assertEqual(len(self.notifications()), 1)

    def test_a_cleared_pane_renotifies_while_a_still_stuck_pane_does_not(self):
        stuck = {"cwd": "/work/a", "text": LOGIN_EXPIRED_TAIL}
        self.set_panes({"wS:p1": stuck, "wS:p2": dict(stuck, cwd="/work/b")})
        self.run_wake()
        self.assertEqual(len(self.notifications()), 2)
        self.set_panes({"wS:p1": dict(stuck, text="all done"), "wS:p2": dict(stuck, cwd="/work/b")})
        self.run_wake()
        self.assertEqual(json.loads(self.noticed_file.read_text()), ["wS:p2"])
        self.assertEqual(len(self.notifications()), 2)
        self.set_panes({"wS:p1": stuck, "wS:p2": dict(stuck, cwd="/work/b")})

        self.run_wake()

        notices = self.notifications()
        self.assertEqual(len(notices), 3)
        self.assertIn("wS:p1", notices[2])

    def test_the_login_line_must_be_whole_and_within_the_bottom_ten_lines(self):
        def lines_below(count):
            return "\n".join(f"line {n}" for n in range(count))

        cases = [
            ("exactly tenth from the bottom", "Login expired · Please run /login\n" + lines_below(9), 1),
            ("eleventh from the bottom", "Login expired · Please run /login\n" + lines_below(10), 0),
            ("leading corner glyph", "⎿ Not logged in · Please run /login", 1),
            ("trailing text", "Login expired · Please run /login now", 0),
        ]
        for label, text, expected in cases:
            with self.subTest(label):
                shutil.rmtree(self.state_dir)
                self.state_dir.mkdir()
                self.noticed_file.unlink(missing_ok=True)
                self.set_panes({"wS:p1": {"cwd": "/work/a", "text": text}})

                self.run_wake()

                self.assertEqual(len(self.notifications()), expected, label)

    def test_a_corrupt_noticed_file_notifies_once_and_is_rewritten(self):
        self.noticed_file.parent.mkdir(parents=True)
        self.noticed_file.write_text("not json")
        self.set_panes({"wS:p1": {"cwd": "/work/a", "text": LOGIN_EXPIRED_TAIL}})

        finished = self.run_wake()

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(len(self.notifications()), 1)
        self.assertEqual(json.loads(self.noticed_file.read_text()), ["wS:p1"])

    def test_a_pane_with_both_a_login_line_and_the_reset_prompt_gets_no_keys(self):
        both = RESET_PROMPT + "\nLogin expired · Please run /login"
        self.set_panes({"wS:p1": {"cwd": "/work/a", "text": both}})

        finished = self.run_wake()

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(self.sent_keys(), [])
        self.assertEqual(len(self.notifications()), 1)

    def test_an_unwritable_noticed_file_is_named_and_the_pane_is_still_notified(self):
        blocker = self.root / "not-a-dir"
        blocker.write_text("")
        self.set_panes({"wS:p1": {"cwd": "/work/a", "text": LOGIN_EXPIRED_TAIL}})

        finished = self.run_wake(state_home=blocker)

        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(len(self.notifications()), 1)
        self.assertIn(str(blocker / "herdr-wake-limited.noticed"), finished.stderr)

    def test_a_login_expired_pane_with_a_server_error_is_noticed_and_not_prompted(self):
        self.write_transcript("s-1", self.api_error("e-1", "server_error"))
        self.set_panes(self.stopped_pane(text=LOGIN_EXPIRED_TAIL))

        self.run_wake()

        self.assertEqual(len(self.notifications()), 1)
        self.assertEqual(self.prompts(), [])

    def test_a_transcript_only_login_error_notifies_once_and_clears_after_a_good_turn(self):
        login_error = self.api_error("e-1", "authentication_failed")
        self.write_transcript("s-1", login_error)
        self.set_panes(self.stopped_pane())

        self.run_wake()
        self.run_wake()

        self.assertEqual(len(self.notifications()), 1)
        self.assertEqual(self.sent_keys(), [])
        self.assertEqual(self.prompts(), [])

        good_turn = {"type": "assistant", "uuid": "ok-1", "message": {"role": "assistant", "content": []}}
        self.write_transcript("s-1", login_error, trailing=(good_turn,))
        self.run_wake()
        self.assertEqual(len(self.notifications()), 1)

        self.write_transcript("s-1", login_error, trailing=(good_turn, self.api_error("e-2", "authentication_failed")))
        self.run_wake()
        self.assertEqual(len(self.notifications()), 2)


if __name__ == "__main__":
    unittest.main()
