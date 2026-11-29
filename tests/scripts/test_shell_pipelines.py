"""Checks for shell_pipelines.py: the steps of a command with group closers joined, a pipeline's last stage and the
pipefail state at each step."""
import os
import sys
import unittest

import toolkit_paths

LIB_DIR = os.environ.get("SHELL_PIPELINES_LIB_DIR") or toolkit_paths.LIB_DIR
sys.path.insert(0, str(LIB_DIR))

import shell_pipelines


class ClosersJoinedTest(unittest.TestCase):
    def test_a_semicolon_closer_joins_the_step_before_it(self):
        steps = [("", "{ a"), (";", " } "), ("&&", " b")]
        self.assertEqual(shell_pipelines.with_closers_joined(steps), [("", "{ a  } "), ("&&", " b")])

    def test_a_closer_with_a_redirection_joins_too(self):
        steps = [("", "( a"), (";", " ) 2>&1 ")]
        self.assertEqual(shell_pipelines.with_closers_joined(steps), [("", "( a  ) 2>&1 ")])

    def test_blank_steps_before_the_closer_are_dropped(self):
        steps = [("", "{ a"), (";", ""), (";", "  "), (";", "\n}")]
        self.assertEqual(shell_pipelines.with_closers_joined(steps), [("", "{ a \n}")])

    def test_the_first_step_is_never_dropped_as_blank(self):
        steps = [(";", ""), (";", " ) ")]
        self.assertEqual(shell_pipelines.with_closers_joined(steps), [(";", "  ) ")])

    def test_a_closer_behind_an_ampersand_or_with_no_step_before_it_stays(self):
        behind_ampersand = [("", "{ a"), ("&", " } ")]
        self.assertEqual(shell_pipelines.with_closers_joined(behind_ampersand), behind_ampersand)
        first = [("", " } "), ("&&", " b")]
        self.assertEqual(shell_pipelines.with_closers_joined(first), first)
        alone = [(";", " } ")]
        self.assertEqual(shell_pipelines.with_closers_joined(alone), alone)

    def test_command_steps_reads_a_brace_group_as_one_pipeline(self):
        steps = shell_pipelines.command_steps("{ a | tail; } && b")
        self.assertEqual([operator for operator, _text in steps], ["", "|", "&&"])
        self.assertTrue(steps[1][1].strip().endswith("}"))

    def test_command_steps_leaves_a_substitution_out(self):
        steps = shell_pipelines.command_steps("f=$(ls | head -1) && git add")
        self.assertEqual([operator for operator, _text in steps], ["", "&&"])


    def test_command_steps_leaves_a_process_substitution_out(self):
        steps = shell_pipelines.command_steps("diff <(a | head) b && git add")
        self.assertEqual(steps, [("", "diff x b "),("&&", " git add")])


class CompoundCommandsTest(unittest.TestCase):
    def test_a_for_loop_is_a_group_whose_end_joins_the_step_before_it(self):
        steps = [("", "for f in x"), (";", " do y"), (";", " done"), ("&&", " b")]
        grouped = shell_pipelines.compound_commands_as_groups(steps)
        self.assertEqual(grouped, [("", "{  f in x"), (";", " y }"), ("&&", " b")])
        self.assertEqual(shell_pipelines.with_closers_joined(grouped), grouped)

    def test_each_loop_and_if_keyword_opens_a_group(self):
        for keyword, end_word in (("for", "done"), ("while", "done"), ("until", "done"), ("if", "fi")):
            with self.subTest(keyword=keyword):
                grouped = shell_pipelines.compound_commands_as_groups([("", keyword + " x"), (";", " " + end_word)])
                self.assertEqual(grouped, [("", "{  x }")])

    def test_then_else_and_elif_are_cut_at_a_step_start(self):
        steps = [("", "if x"), (";", " then a"), (";", " elif y"), (";", " then b"), (";", " else c"), (";", " fi")]
        texts = [text for _operator, text in shell_pipelines.compound_commands_as_groups(steps)]
        self.assertEqual(texts, ["{  x", " a", " y", " b", " c }"])

    def test_an_end_word_keeps_the_text_after_it_before_its_brace(self):
        steps = [("", "( for f in x"), (";", " do y"), (";", " done)")]
        grouped = shell_pipelines.compound_commands_as_groups(steps)
        self.assertEqual(grouped[-1], (";", " y ) }"))

    def test_an_end_word_behind_an_ampersand_stays_a_step_of_its_own(self):
        steps = [("", "for f in x"), (";", " do y"), ("&", " done"), (";", " wait")]
        grouped = shell_pipelines.compound_commands_as_groups(steps)
        self.assertEqual(shell_pipelines.with_closers_joined(grouped)[-2:], [("&", "}"), (";", " wait")])

    def test_nested_compound_commands_balance(self):
        steps = [("", "for f in x"), (";", " do for g in y"), (";", " do z"), (";", " done"), (";", " done")]
        grouped = shell_pipelines.compound_commands_as_groups(steps)
        self.assertEqual(sum(text.count("{") for _operator, text in grouped), 2)
        self.assertEqual(sum(text.count("}") for _operator, text in grouped), 2)

    def test_a_case_command_and_a_keyword_that_starts_no_step_are_left_alone(self):
        steps = [("", "case x in y) z;; esac"), ("&&", " echo for"), ("&&", " ls done")]
        self.assertEqual(shell_pipelines.compound_commands_as_groups(steps), steps)

    def test_command_steps_reads_a_loop_as_a_group_with_its_end_on_the_last_pipe_stage(self):
        steps = shell_pipelines.command_steps("for f in x; do a | tail; done && b")
        self.assertEqual([operator for operator, _text in steps], ["", ";", "|", "&&"])
        self.assertTrue(steps[2][1].strip().endswith("}"))


class LastStageTest(unittest.TestCase):
    def test_the_last_stage_of_a_pipeline_gives_its_words(self):
        steps = [("", "a "), ("|", " b "), ("|", " tail -2")]
        self.assertIsNone(shell_pipelines.last_stage_words(steps, 0))
        self.assertIsNone(shell_pipelines.last_stage_words(steps, 1))
        self.assertEqual(shell_pipelines.last_stage_words(steps, 2), ["tail", "-2"])

    def test_a_pipe_both_step_gives_its_last_part(self):
        self.assertEqual(shell_pipelines.last_stage_words([("", "a |& tail")], 0), ["tail"])

    def test_a_step_with_no_pipe_is_no_pipeline(self):
        self.assertIsNone(shell_pipelines.last_stage_words([("", "tail log"), ("&&", " b")], 0))

    def test_wrappers_are_peeled_from_the_last_stage(self):
        self.assertEqual(shell_pipelines.last_stage_words([("", "a "), ("|", " timeout 5 tail")], 1), ["tail"])


class PipefailValueTest(unittest.TestCase):
    def test_a_name_reads_in_lower_case_without_underscores(self):
        for word, expected in (("pipefail", True), ("PIPE_FAIL", True), ("pipe_fail", True),
                               ("nopipefail", False), ("NO_PIPE_FAIL", False), ("errexit", None), ("", None)):
            with self.subTest(word=word):
                self.assertEqual(shell_pipelines.pipefail_value(word), expected)


class PipefailOptionTest(unittest.TestCase):
    def test_each_spelling_of_an_option_flag(self):
        for words, expected in ((["-o", "pipefail"], True), (["-eo", "pipefail"], True), (["-euo", "pipefail"], True),
                                (["-e", "-o", "pipefail"], True), (["-o", "errexit", "-o", "pipefail"], True),
                                (["+o", "pipefail"], False), (["-o", "nopipefail"], False),
                                (["+o", "NO_PIPE_FAIL"], True), (["-o", "errexit"], None), (["pipefail"], None),
                                (["-o"], None), ([], None)):
            with self.subTest(words=words):
                self.assertEqual(shell_pipelines.pipefail_option(words), expected)

    def test_the_last_option_wins(self):
        self.assertIs(shell_pipelines.pipefail_option(["-o", "pipefail", "+o", "pipefail"]), False)
        self.assertIs(shell_pipelines.pipefail_option(["+o", "pipefail", "-o", "pipefail"]), True)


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
                self.assertEqual(shell_pipelines.pipefail_setting(words), expected)


class PipefailStatesTest(unittest.TestCase):
    def states_of(self, command, start=False):
        return shell_pipelines.pipefail_states(shell_pipelines.command_steps(command), start)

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

    def test_a_step_in_a_pipeline_sets_nothing(self):
        self.assertEqual(self.states_of("set -o pipefail | cat; a"), [False, False, False])
        self.assertEqual(self.states_of("x |& set -o pipefail; a"), [False, False])


if __name__ == "__main__":
    unittest.main()
