"""Checks for command_words.py: option shapes, cd targets and path words, pipefail settings and shell quoting."""
import os
import sys
import unittest
import unittest.mock

import toolkit_paths

sys.path.insert(0, str(toolkit_paths.LIB_DIR))

import bash_ast
from command_words import (
    cd_folder,
    command_options,
    contains_word_run,
    flags_before_value,
    is_long_prefix,
    is_short_cluster,
    option_values,
    options_before_separator,
    path_word,
    pipefail_option,
    pipefail_setting,
    pipefail_states,
    pipefail_value,
    redirection_writes_file,
    shell_word,
    without_assignments,
    without_flag_values,
    without_quote_characters,
)


class CommandOptionsTest(unittest.TestCase):
    VALUE_OPTIONS = frozenset({"-p", "--slice"})

    def test_value_options_in_both_forms_and_a_quoted_value_are_read_and_the_program_follows(self):
        words = ["systemd-run", "--user", "--slice", "x", "--slice=y", "-p", "X=$(cmd)", "python3", "-m", "unittest"]
        options, index = command_options(words, self.VALUE_OPTIONS)
        self.assertEqual(options, [("--user", None), ("--slice", "x"), ("--slice=y", None), ("-p", "X=$(cmd)")],
                         "each option pairs with its value; --slice=y keeps its value inside the word")
        self.assertEqual(words[index:], ["python3", "-m", "unittest"], "the program starts after the options")
        self.assertEqual(list(option_values(options, "--slice")), ["x", "y"])

    def test_a_value_option_with_no_word_after_it_has_no_value(self):
        options, index = command_options(["systemd-run", "--slice"], self.VALUE_OPTIONS)
        self.assertEqual(options, [("--slice", None)])
        self.assertEqual(index, 2)


class OptionShapeTest(unittest.TestCase):
    def test_a_short_cluster_is_one_dash_and_a_letter(self):
        cases = {"-S": True, "-SW": True, "-3": True, "-": False, "--": False, "--staged": False, "f": False, "": False}
        for argument, expected in cases.items():
            with self.subTest(argument=argument):
                self.assertEqual(expected, is_short_cluster(argument))

    def test_a_long_prefix_must_reach_the_shortest_accepted_length(self):
        cases = {"--staged": True, "--st": True, "--stag": True, "--s": False, "--stagedx": False, "--other": False}
        for argument, expected in cases.items():
            with self.subTest(argument=argument):
                self.assertEqual(expected, is_long_prefix(argument, "--staged", "--st"))

    def test_flags_stop_at_the_first_value_letter(self):
        cases = {"-sSTABLE": "", "-SW": "SW", "-vC3": "v", "-Rp3": "R", "-3": "3"}
        for argument, expected in cases.items():
            with self.subTest(argument=argument):
                self.assertEqual(expected, flags_before_value(argument, "sUpC"))

    def test_value_words_drop_after_value_flags_or_a_takes_value_check(self):
        by_check = without_flag_values(["a", "-U", "3", "b"], takes_value=lambda word: word == "-U")
        self.assertEqual(["a", "-U", "b"], by_check)
        by_flags = without_flag_values(["a", "-U", "3", "b"], value_flags=("-U",))
        self.assertEqual(["a", "-U", "b"], by_flags)

    def test_options_end_at_a_bare_separator(self):
        cases = {("a", "--", "b"): ["a"], ("a", "b"): ["a", "b"], ("--", "b"): [], (): []}
        for arguments, expected in cases.items():
            with self.subTest(arguments=arguments):
                self.assertEqual(expected, list(options_before_separator(list(arguments))))


class ContainsWordRunTest(unittest.TestCase):
    def test_the_run_must_stand_next_to_each_other_in_order(self):
        words = ["python3", "-m", "unittest", "tests.test_a"]
        cases = [(["-m", "unittest"], True), (["python3", "-m"], True), (["unittest", "-m"], False),
                 (["-m", "tests.test_a"], False), (["tests.test_a", "x"], False)]
        for run, expected in cases:
            with self.subTest(run=run):
                self.assertEqual(expected, contains_word_run(words, run))

    def test_words_shorter_than_the_run_hold_none(self):
        self.assertFalse(contains_word_run(["-m"], ["-m", "unittest"]))


class WithoutAssignmentsTest(unittest.TestCase):
    def test_leading_assignments_are_dropped_and_later_ones_and_flags_stay(self):
        cases = {
            "A=1 B=2 pytest C=3": ["pytest", "C=3"],
            "pytest": ["pytest"],
            "A=1": [],
            "--env=x pytest": ["--env=x", "pytest"],
        }
        for command, expected in cases.items():
            with self.subTest(command=command):
                self.assertEqual(expected, without_assignments(command.split()))


class RedirectionWritesFileTest(unittest.TestCase):
    def test_an_output_redirection_to_a_file_writes(self):
        for operator in (">", ">>", "&>", "&>>", ">&", "<>"):
            self.assertTrue(redirection_writes_file(operator, ".husky/pre-commit"), operator)
        self.assertTrue(redirection_writes_file(">", ""))

    def test_dev_null_and_file_descriptor_copies_do_not_write(self):
        self.assertFalse(redirection_writes_file(">", "/dev/null"))
        self.assertFalse(redirection_writes_file("&>", "/dev/null"))
        for target in ("1", "2", "12", "-", "2-"):
            self.assertFalse(redirection_writes_file(">&", target), target)
        self.assertTrue(redirection_writes_file(">", "1"))

    def test_an_input_redirection_never_writes(self):
        for operator, target in (("<", ".git/index"), ("<<", "EOF"), ("<&", "0"), ("<<<", "text")):
            self.assertFalse(redirection_writes_file(operator, target), operator)


class CdFolderTest(unittest.TestCase):
    def test_a_literal_folder_is_returned_and_a_bare_cd_goes_home(self):
        for words, folder in ((["cd", "sub"], "sub"), (["cd", "-P", "--", "sub"], "sub"), (["pushd", "sub"], "sub"),
                              (["cd"], "~"), (["cd", "~/sub"], "~/sub")):
            with self.subTest(words):
                self.assertEqual(folder, cd_folder(words))

    def test_a_folder_the_shell_resolves_gives_none(self):
        for words in (["popd"], ["pushd"], ["cd", "-"], ["cd", "a", "b"], ["cd", "$D"], ["cd", "sub*"],
                      ["cd", "~someone"], ["pushd", "+1"], ["pushd", "-1"], ["cd", "-1"], ["cd", "+2"]):
            with self.subTest(words):
                self.assertIsNone(cd_folder(words))


class PathWordTest(unittest.TestCase):
    def test_quotes_at_the_ends_are_dropped_and_a_tilde_expands(self):
        with unittest.mock.patch.dict(os.environ, {"HOME": "/home/someone"}):
            self.assertEqual("/home/someone/f", path_word('"~/f"'))
            self.assertEqual("a.txt", path_word("'a.txt'"))


class PipefailValueTest(unittest.TestCase):
    def test_a_name_reads_in_lower_case_without_underscores(self):
        for word, expected in (("pipefail", True), ("PIPE_FAIL", True), ("pipe_fail", True),
                               ("nopipefail", False), ("NO_PIPE_FAIL", False), ("errexit", None), ("", None)):
            with self.subTest(word=word):
                self.assertEqual(pipefail_value(word), expected)


class PipefailOptionTest(unittest.TestCase):
    def test_each_spelling_of_an_option_flag(self):
        for words, expected in ((["-o", "pipefail"], True), (["-eo", "pipefail"], True), (["-euo", "pipefail"], True),
                                (["-e", "-o", "pipefail"], True), (["-o", "errexit", "-o", "pipefail"], True),
                                (["+o", "pipefail"], False), (["-o", "nopipefail"], False),
                                (["+o", "NO_PIPE_FAIL"], True), (["-o", "errexit"], None), (["pipefail"], None),
                                (["-o"], None), ([], None)):
            with self.subTest(words=words):
                self.assertEqual(pipefail_option(words), expected)

    def test_the_last_option_wins(self):
        self.assertIs(pipefail_option(["-o", "pipefail", "+o", "pipefail"]), False)
        self.assertIs(pipefail_option(["+o", "pipefail", "-o", "pipefail"]), True)


class PipefailSettingTest(unittest.TestCase):
    def test_the_state_each_simple_command_sets(self):
        cases = (
            (["set", "-o", "pipefail"], True), (["set", "+o", "pipefail"], False), (["set", "-eu"], None),
            (["emulate", "-R", "zsh", "-o", "pipefail"], True),
            (["setopt", "pipefail"], True), (["setopt", "NO_PIPE_FAIL"], False), (["setopt", "errexit"], None),
            (["setopt", "pipefail", "nopipefail"], False),
            (["unsetopt", "pipefail"], False), (["unsetopt", "NO_PIPE_FAIL"], True),
            (["shopt", "-so", "pipefail"], True), (["shopt", "-uo", "pipefail"], False),
            (["shopt", "-os", "pipefail"], True), (["shopt", "-s", "-o", "pipefail"], True),
            (["shopt", "-o", "-s", "pipefail"], True),
            (["shopt", "-s", "pipefail"], None), (["shopt", "-o", "pipefail"], None),
            (["echo", "pipefail"], None), ([], None),
        )
        for words, expected in cases:
            with self.subTest(words=words):
                self.assertEqual(pipefail_setting(words), expected)


class PipefailStatesTest(unittest.TestCase):
    def setUp(self):
        if bash_ast.parse_bash("echo x") is None:
            self.skipTest("no tree-sitter-bash grammar")

    def states_of(self, command, start=False):
        return pipefail_states(bash_ast.read_command(command), start)

    def test_a_setting_holds_from_the_next_step_on(self):
        self.assertEqual(self.states_of("set -o pipefail; a && b"), [False, True, True])

    def test_a_subshell_restores_the_state_when_it_closes(self):
        self.assertEqual(self.states_of("(set -o pipefail; b); a"), [False, True, False])
        self.assertEqual(self.states_of("(set -o pipefail; (b)); a"), [False, True, False])
        self.assertEqual(self.states_of("(setopt pipefail); a"), [False, False])

    def test_a_brace_group_keeps_the_state(self):
        self.assertEqual(self.states_of("{ set -o pipefail; b; }; a"), [False, True, True])

    def test_a_start_of_true_holds_until_it_is_turned_off(self):
        self.assertEqual(self.states_of("a; set +o pipefail; b", start=True), [True, True, False])


class ShellWordTest(unittest.TestCase):
    def test_plain_text_is_double_quoted_and_text_double_quotes_cannot_hold_is_single_quoted(self):
        cases = {
            "/w/a b.ts": '"/w/a b.ts"',
            "/w/it's": '"/w/it\'s"',
            "/w/a $(x)": "'/w/a $(x)'",
            "/w/a`x`": "'/w/a`x`'",
            "/w/a\\x": "'/w/a\\x'",
            "/w/a!x": "'/w/a!x'",
            '/w/a"b': "'/w/a\"b'",
            "/w/a\nx": "'/w/a\nx'",
            "/w/it's $x": "'/w/it'\"'\"'s $x'",
        }
        for text, expected in cases.items():
            with self.subTest(text):
                self.assertEqual(shell_word(text), expected)


class WithoutQuoteCharactersTest(unittest.TestCase):
    def test_quotes_and_backslashes_are_dropped_and_other_text_stays(self):
        cases = {
            "t\"\"ee": "tee",
            "t\\ee": "tee",
            "git 'commit' -m \"a b\"": "git commit -m a b",
            "plain text": "plain text",
        }
        for text, expected in cases.items():
            with self.subTest(text):
                self.assertEqual(without_quote_characters(text), expected)


if __name__ == "__main__":
    unittest.main()
