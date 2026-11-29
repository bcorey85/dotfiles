"""Checks for launched_command.py: the options of a launcher and the command it runs."""
import sys
import unittest

import toolkit_paths

sys.path.insert(0, str(toolkit_paths.LIB_DIR))

import shell_command
from launched_command import (
    LAUNCHER_OPTIONS,
    LaunchedCommand,
    launched_commands,
    option_takes_next_word,
    read_launcher_options,
)

XARGS = LAUNCHER_OPTIONS["xargs"]
WATCH = LAUNCHER_OPTIONS["watch"]
FLOCK = LAUNCHER_OPTIONS["flock"]


def words_of(line):
    """The blank-separated words of a command line, standing for the words a shell would give."""
    return line.split()


def read_flags(line, options):
    return read_launcher_options(words_of(line), options).flags


class LauncherOptionsTest(unittest.TestCase):
    def test_the_table_has_the_launcher_programs_and_no_other(self):
        self.assertEqual(set(LAUNCHER_OPTIONS), set(shell_command.LAUNCHER_PROGRAMS))


class OptionTakesNextWordTest(unittest.TestCase):
    def test_each_option_shape(self):
        cases = (("-n", True), ("-n1", False), ("-0n", True), ("-in", False), ("-i", False), ("-dn", False),
                 ("-nE", False), ("--max-args", True), ("--max-args=1", False), ("--max-lines", False),
                 ("-en", False), ("-ln", False), ("-e", False), ("-l", False), ("--eof", False),
                 ("--replace", False))
        for word, expected in cases:
            with self.subTest(word=word):
                taken = option_takes_next_word(word, XARGS.value_options, XARGS.attached_value_letters)
                self.assertEqual(taken, expected)

    def test_watch_attached_only_options_take_no_next_word(self):
        for word in ("-dn", "-d", "--differences"):
            with self.subTest(word=word):
                self.assertFalse(option_takes_next_word(word, WATCH.value_options, WATCH.attached_value_letters))

    def test_parallel_attached_only_options_take_no_next_word(self):
        parallel = LAUNCHER_OPTIONS["parallel"]
        for word in ("-in", "-en", "-ln"):
            with self.subTest(word=word):
                self.assertFalse(option_takes_next_word(word, parallel.value_options, parallel.attached_value_letters))


class ReadLauncherOptionsTest(unittest.TestCase):
    def test_exec_flags_are_read(self):
        for line in ("watch -x", "watch --exec", "watch -tx", "watch -xn 1"):
            with self.subTest(line=line):
                self.assertTrue(read_flags(line, WATCH) & WATCH.exec_options)

    def test_a_flag_inside_a_value_is_not_read(self):
        for line in ("watch -nx", "watch -dx", "watch -n -x"):
            with self.subTest(line=line):
                self.assertFalse(read_flags(line, WATCH) & WATCH.exec_options)

    def test_start_follows_the_options_and_a_double_dash(self):
        numbered = words_of("xargs -n 1 X")
        dashed = words_of("xargs -- -n")
        self.assertEqual(read_launcher_options(numbered, XARGS).start, 3)
        self.assertEqual(read_launcher_options(dashed, XARGS).start, 2)

    def test_flock_reads_a_bare_dash_as_the_lock_word(self):
        locked = words_of("flock -n - X")
        self.assertEqual(read_launcher_options(locked, FLOCK).start, 2)

    def test_start_never_passes_the_end(self):
        for line in ("xargs", "xargs -n", "xargs --"):
            with self.subTest(line=line):
                words = words_of(line)
                launcher_read = read_launcher_options(words, XARGS)
                self.assertLessEqual(launcher_read.start, len(words))


class LaunchedCommandsTest(unittest.TestCase):
    def test_xargs_and_watch_exec_give_words_and_no_text(self):
        xargs_words = words_of("xargs -n 1 rg x")
        watch_words = words_of("watch -x rg x")
        self.assertEqual(launched_commands(xargs_words), [LaunchedCommand(["rg", "x"], None)])
        self.assertEqual(launched_commands(watch_words), [LaunchedCommand(["rg", "x"], None)])

    def test_plain_watch_and_parallel_give_words_and_text(self):
        parallel_words = words_of("parallel rg x ::: a")
        self.assertEqual(launched_commands(["watch", "-n", "1", "rg x"]), [LaunchedCommand(["rg x"], "rg x")])
        self.assertEqual(launched_commands(parallel_words), [LaunchedCommand(["rg", "x"], "rg x")])

    def test_flock_skips_the_lock_word_and_reads_c_as_text(self):
        locked_words = words_of("flock -n /tmp/l rg x")
        self.assertEqual(launched_commands(locked_words), [LaunchedCommand(["rg", "x"], None)])
        self.assertEqual(launched_commands(["flock", "/tmp/l", "-c", "rg x"]), [LaunchedCommand([], "rg x")])
        self.assertEqual(launched_commands(["flock", "/tmp/l", "--command", "rg x"]), [LaunchedCommand([], "rg x")])

    def test_parallel_stops_at_each_argument_source_word(self):
        for source in (":::", ":::+", "::::", "::::+"):
            with self.subTest(source=source):
                self.assertEqual(launched_commands(["parallel", "-q", "rg", source, "a"]),
                                 [LaunchedCommand(["rg"], None)])

    def test_find_gives_one_entry_per_exec_clause(self):
        found = launched_commands(words_of("find . -exec rg x {} ; -execdir wc {} +"))
        self.assertEqual(len(found), 2)
        self.assertIsNone(found[0].text)
        self.assertEqual(found[0].words, ["rg", "x", "{}", ";", "-execdir", "wc", "{}", "+"])
        self.assertEqual(found[1], LaunchedCommand(["wc", "{}", "+"], None))

    def test_a_flock_with_no_command_gives_no_words(self):
        self.assertEqual(launched_commands(["flock", "f", "-c"]), [LaunchedCommand([], "")])
        self.assertEqual(launched_commands(["flock"]), [LaunchedCommand([], None)])
        self.assertEqual(launched_commands(["flock", "9"]), [LaunchedCommand([], None)])

    def test_cut_off_input_raises_nothing(self):
        lines = ("xargs", "xargs -n", "xargs --", "flock", "flock f", "flock f -c", "flock 9", "watch", "watch -n",
                 "watch -x", "watch -xn", "watch -x --", "parallel", "parallel -q", "parallel -q :::",
                 "find . -exec", "")
        for line in lines:
            with self.subTest(line=line):
                words = words_of(line)
                self.assertIsInstance(launched_commands(words), list)


if __name__ == "__main__":
    unittest.main()
