"""Checks for rg_arguments.py, the option table and the word walk of an `rg` call.

Set RG_ARGUMENTS_SCRIPT to run against another copy, such as a staged one."""
import os
import pathlib
import sys
import unittest

import toolkit_paths

SCRIPT = pathlib.Path(os.environ.get("RG_ARGUMENTS_SCRIPT") or toolkit_paths.LIB_DIR / "rg_arguments.py")
sys.path.insert(0, str(SCRIPT.parent))
import rg_arguments  # noqa: E402


class WalkTest(unittest.TestCase):
    def test_a_cluster_is_split_into_single_letters(self):
        walked = rg_arguments.read_rg_words(["-qn", "pat", "src"])

        self.assertEqual([("-q", None), ("-n", None)], walked.options)
        self.assertEqual(["-qn"], walked.option_words)
        self.assertEqual(["pat", "src"], walked.positionals)
        self.assertFalse(walked.dangling)

    def test_the_first_value_letter_takes_the_rest_of_the_word_or_the_next_word(self):
        cases = [
            (["-ie", "pat"], [("-i", None), ("-e", "pat")], ["-ie"]),
            (["-A3", "x"], [("-A", "3")], ["-A3"]),
            (["-gfoo"], [("-g", "foo")], ["-gfoo"]),
            (["-g", "*.py", "x"], [("-g", "*.py")], ["-g"]),
        ]
        for arguments, options, words in cases:
            with self.subTest(arguments=arguments):
                walked = rg_arguments.read_rg_words(arguments)

                self.assertEqual(options, walked.options)
                self.assertEqual(words, walked.option_words)

    def test_one_equals_sign_is_cut_from_an_attached_short_value(self):
        cases = [("-g=!docs", "!docs"), ("-g==x", "=x"), ("-g=", "")]
        for word, value in cases:
            with self.subTest(word=word):
                walked = rg_arguments.read_rg_words([word, "pat"])

                self.assertEqual([("-g", value)], walked.options)
                self.assertEqual(["pat"], walked.positionals)
                self.assertFalse(walked.dangling)

    def test_a_long_option_takes_its_value_after_an_equals_sign_or_as_the_next_word(self):
        walked = rg_arguments.read_rg_words(["--glob=*.py", "--type", "py", "--hidden", "pat"])

        self.assertEqual([("--glob", "*.py"), ("--type", "py"), ("--hidden", None)], walked.options)
        self.assertEqual(["--glob=*.py", "--type", "--hidden"], walked.option_words)
        self.assertEqual(["pat"], walked.positionals)

    def test_every_word_after_a_double_dash_is_positional(self):
        walked = rg_arguments.read_rg_words(["-i", "--", "-foo", "--bar"])

        self.assertEqual([("-i", None)], walked.options)
        self.assertEqual(["-foo", "--bar"], walked.positionals)

    def test_a_lone_dash_is_positional(self):
        self.assertEqual(["pat", "-"], rg_arguments.read_rg_words(["pat", "-"]).positionals)

    def test_an_option_with_no_value_left_is_dangling(self):
        for arguments in (["pat", "-g"], ["-e"], ["pat", "--glob"], ["-ie"]):
            with self.subTest(arguments=arguments):
                self.assertTrue(rg_arguments.read_rg_words(arguments).dangling)

    def test_a_value_taken_by_an_earlier_option_does_not_hide_a_later_dangling_one(self):
        self.assertTrue(rg_arguments.read_rg_words(["-g", "x", "-t"]).dangling)


class PositionalCountAndFlagsTest(unittest.TestCase):
    def test_the_gate_answers_for_each_shape(self):
        cases = [
            (["foo"], (["foo"], False, False)),
            (["-e", "a", "-e", "b", "src"], (["src"], True, False)),
            (["--regexp=a"], ([], True, False)),
            (["--files", "-g", "*.py"], ([], False, True)),
            (["--version"], ([], False, True)),
            (["-A3", "foo", "src"], (["foo", "src"], False, False)),
            (["-ie", "pat"], ([], True, False)),
            (["--", "--files"], (["--files"], False, False)),
        ]
        for arguments, expected in cases:
            with self.subTest(arguments=arguments):
                self.assertEqual(expected, rg_arguments.positional_count_and_flags(arguments))

    def test_a_program_name_ending_in_rg_is_rg(self):
        self.assertTrue(rg_arguments.is_rg("/usr/bin/rg"))
        self.assertFalse(rg_arguments.is_rg("org"))


class OptionTableTest(unittest.TestCase):
    def test_takes_value_and_gives_pattern_answer_for_short_and_long_names(self):
        takes = {"-g": True, "-n": False, "--type": True, "--hidden": False, "-e": True}
        gives = {"-e": True, "-f": True, "--regexp": True, "--file": True, "-g": False, "--glob": False}
        for name, expected in takes.items():
            with self.subTest(takes_value=name):
                self.assertEqual(expected, rg_arguments.takes_value(name))
        for name, expected in gives.items():
            with self.subTest(gives_pattern=name):
                self.assertEqual(expected, rg_arguments.gives_pattern(name))

    def test_option_arguments_render_a_long_value_joined_and_a_short_value_as_two_words(self):
        options = [("-n", None), ("--type", "ts"), ("-g", "*.py"), ("--hidden", None)]

        self.assertEqual(["-n", "--type=ts", "-g", "*.py", "--hidden"], rg_arguments.option_arguments(options))


if __name__ == "__main__":
    unittest.main()
