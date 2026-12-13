"""Tests for lib/bash_opened_paths.py: the files the reader steps of a Bash command open."""

import sys
import unittest
import unittest.mock

from toolkit_paths import LIB_DIR

sys.path.insert(0, str(LIB_DIR))
import bash_opened_paths


class BashOpenedPathsTests(unittest.TestCase):
    def test_a_heredoc_body_with_an_apostrophe_still_shows_the_next_command(self):
        command = "cat <<'EOF' > /x\nit's\nEOF\ncat /q/z"
        opened = bash_opened_paths.bash_opened_paths(command, "/w")
        self.assertEqual(opened, ["/q/z"])

    def test_a_heredoc_body_opens_no_file(self):
        command = "cat <<'EOF' > /x/f\ncat /q/z\nEOF"
        opened = bash_opened_paths.bash_opened_paths(command, "/w")
        self.assertEqual(opened, [])

    def test_which_operands_a_reader_opens(self):
        cases = {
            "head -n 5 /f": ["/f"],
            "sed -i s/a/b/ /f": [],
            "cat /d/*.py": [],
            "cat rel.py": [],
            "sed -n 1,5p /f": ["/f"],
            "sed -Ei s/a/b/ /f": [],
            "sed -ri s/a/b/ /f": [],
            "sed -ni 5p /f": [],
            "sed -e5p /f": ["/f"],
            "sed --expression=5p /f": ["/f"],
            "head -qn 5 /f": ["/f"],
            "tail -fn 20 /f": ["/f"],
        }
        for command, expected in cases.items():
            with self.subTest(command=command):
                opened = bash_opened_paths.bash_opened_paths(command, None)
                self.assertEqual(opened, expected)

    def test_a_reader_behind_a_wrapper_opens_its_operands(self):
        cases = {"sudo cat /f": ["/f"], "env X=1 cat /f": ["/f"], "nice head /f": ["/f"]}
        for command, expected in cases.items():
            with self.subTest(command=command):
                opened = bash_opened_paths.bash_opened_paths(command, None)
                self.assertEqual(opened, expected)

    def test_a_path_operand_is_no_sed_script_option(self):
        cases = {
            "sed -n 5p /home/me/test.py": ["/home/me/test.py"],
            "sed 5p rel/file.py": ["/w/rel/file.py"],
            "sed -n 5p -- /e/f": ["/e/f"],
            "sed -e 5p /e/f /g/h": ["/e/f", "/g/h"],
            "sed -f s.sed /e/f": ["/e/f"],
            "sed -e 5p -- /f": ["/f"],
        }
        for command, expected in cases.items():
            with self.subTest(command=command):
                opened = bash_opened_paths.bash_opened_paths(command, "/w")
                self.assertEqual(opened, expected)

    def test_a_step_the_shell_reader_cannot_read_goes_to_the_caller_and_not_to_stderr(self):
        handed = []
        with unittest.mock.patch("sys.stderr") as stderr:
            opened = bash_opened_paths.bash_opened_paths("echo 'unterminated; cat /f", "/w", handed.append)
        self.assertEqual(opened, [])
        self.assertEqual(len(handed), 1)
        stderr.write.assert_not_called()

    def test_a_reader_step_with_glued_quotes_opens_its_operand(self):
        handed = []
        opened = bash_opened_paths.bash_opened_paths('cat --x="a " /f', "/w", handed.append)
        self.assertEqual(opened, ["/f"])
        self.assertEqual(handed, [])

    def test_a_step_that_is_no_reader_with_an_unclosable_quote_prints_nothing(self):
        command = "git log --grep=\"$(git log -1 --format=%s $h)\" --format='%h %s'"
        with unittest.mock.patch("sys.stderr") as stderr:
            opened = bash_opened_paths.bash_opened_paths(command, "/w")
        self.assertEqual(opened, [])
        stderr.write.assert_not_called()


if __name__ == "__main__":
    unittest.main()
