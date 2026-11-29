"""lib/claude_pane_screen.py: what the visible screen of a Claude pane shows, and the read of it."""
import os
import pathlib
import sys
import tempfile
import unittest
import unittest.mock

import toolkit_paths
from stubs import write_stub

sys.path.insert(0, str(toolkit_paths.LIB_DIR))
import claude_pane_screen

RESET_PROMPT = "Your usage limit has reset\nPress enter to continue\n"


class ReadVisibleTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = pathlib.Path(temp.name).resolve()
        path_env = unittest.mock.patch.dict(os.environ, {"PATH": f"{self.root}:{os.environ['PATH']}"})
        path_env.start()
        self.addCleanup(path_env.stop)

    def test_it_asks_herdr_for_the_visible_screen_of_the_pane(self):
        write_stub(self.root / "herdr-api", 'echo "$@" > "$0.args"; echo screen text')

        screen = claude_pane_screen.read_visible("w1:p2")

        self.assertEqual("screen text\n", screen)
        self.assertEqual("agent read w1:p2 --source visible --lines 15\n", (self.root / "herdr-api.args").read_text())

    def test_no_answer_from_herdr_gives_none(self):
        write_stub(self.root / "herdr-api", "exit 1")

        self.assertIsNone(claude_pane_screen.read_visible("w1:p2"))


class HoldsLimitResetPromptTest(unittest.TestCase):
    def test_the_phrases_at_the_bottom_match_even_when_wrapped(self):
        wrapped = "output\nYour usage limit\nhas reset\nPress enter to\ncontinue\n"

        self.assertTrue(claude_pane_screen.holds_limit_reset_prompt(RESET_PROMPT))
        self.assertTrue(claude_pane_screen.holds_limit_reset_prompt(wrapped))

    def test_phrases_quoted_higher_up_or_only_one_phrase_do_not_match(self):
        quoted = RESET_PROMPT + "\n".join(f"line {number}" for number in range(8)) + "\n"

        self.assertFalse(claude_pane_screen.holds_limit_reset_prompt(quoted))
        self.assertFalse(claude_pane_screen.holds_limit_reset_prompt("Press enter to continue\n"))


class LoginExpiredLineTest(unittest.TestCase):
    def test_a_whole_login_line_among_the_bottom_lines_is_returned(self):
        screen = "output\n● Login expired · Please run /login\n> \n"

        self.assertEqual("● Login expired · Please run /login", claude_pane_screen.login_expired_line(screen))

    def test_a_line_that_quotes_it_or_sits_too_high_gives_none(self):
        quoted = 'He said "Login expired · Please run /login" again\n'
        too_high = "Not logged in · Please run /login\n" + "\n".join(f"line {number}" for number in range(10)) + "\n"

        self.assertIsNone(claude_pane_screen.login_expired_line(quoted))
        self.assertIsNone(claude_pane_screen.login_expired_line(too_high))


class InputMayHoldTextTest(unittest.TestCase):
    def test_each_input_line_shape(self):
        cases = {
            "an empty input line": ("output\n> \n", False),
            "an empty boxed line": ("output\n│ > │\n", False),
            "the placeholder hint": ('output\n> Try "fix the bug"\n', False),
            "typed text": ("output\n> half a draft\n", True),
            "typed text in a box": ("output\n│ \u276f half a draft │\n", True),
            "no input line": ("output only\n", True),
            "the last marker line decides": ("> old draft\noutput\n> \n", False),
        }
        for label, (screen, expected) in cases.items():
            with self.subTest(label):
                self.assertEqual(expected, claude_pane_screen.input_may_hold_text(screen), label)


if __name__ == "__main__":
    unittest.main()
