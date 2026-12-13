#!/usr/bin/env python3
"""Tests for lib/bash_ast.py and the 6 shell-parser git-gate bypass fixes."""

import importlib.util
import sys
import unittest
from pathlib import Path
from unittest import mock

TESTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS_DIR))
import toolkit_paths  # noqa: E402

sys.path.insert(0, str(toolkit_paths.LIB_DIR))

import bash_ast  # noqa: E402
import bash_ast_parse  # noqa: E402
import git_calls  # noqa: E402
import git_destructive_calls  # noqa: E402
import land_lane_calls  # noqa: E402
import tree_sitter_xml  # noqa: E402

PARITY_COMMANDS = (
    "a && b && c",
    "a && { b; c; }; d",
    "(cd web && npm test) && (cd api; pytest | tail || true)",
    "a |& b | c 'x|&y'",
    "x; a && b | c &",
    "for f in $(ls); do y; done && b",
    "if x; then a; elif y; then b; else c; fi",
    "case x in y) z;; esac && echo for",
    "git push 2>/dev/null --" + "force",
    "cat <<EOF > out\nx\nEOF",
    "python3 - <<'EOF'\nprint(1)\nEOF",
    "git commit -F - <<'EOF' && git push\nbody\nEOF",
    'echo "héllo ✓" && ls é',
    "R=$(git rev-parse x) && export A=1 B",
    "export",
    "unset",
)


class BashAstBypassTest(unittest.TestCase):
    def _require_tree_sitter(self):
        if bash_ast.parse_bash("true") is None:
            self.skipTest("tree-sitter CLI or bash.so not installed")

    def test_commit_message_naming_bash_keeps_no_verify(self):
        self._require_tree_sitter()
        calls = git_calls.git_calls('git commit -m "fix bash script" --no-verify', "/repo")
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0].subcommand, "commit")
        self.assertIn("--no-verify", calls[0].arguments)

    def test_escaped_quote_does_not_hide_reset_hard(self):
        self._require_tree_sitter()
        calls = git_calls.git_calls(r"echo \' && git reset --hard && echo \'", "/repo")
        self.assertTrue(any(c.subcommand == "reset" and "--hard" in c.arguments for c in calls))

    def test_quoted_paren_in_command_sub_does_not_hide_reset_hard(self):
        self._require_tree_sitter()
        calls = git_calls.git_calls("echo $(echo ')' && git reset --hard) && echo 'ok'", "/repo")
        self.assertTrue(any(c.subcommand == "reset" and "--hard" in c.arguments for c in calls))

    def test_cd_inside_command_sub_does_not_leak_to_outer_commit(self):
        self._require_tree_sitter()
        calls = git_calls.git_calls("echo $(cd /other && pwd) && git commit -m x", "/repo")
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0].directory, "/repo")

    def test_git_clean_exclude_dash_n_is_still_forced(self):
        calls = git_calls.git_calls("git clean -f -e -n", "/repo")
        self.assertEqual(len(calls), 1)
        self.assertTrue(git_destructive_calls.is_forced_clean(calls[0]))

    def test_flock_dash_c_and_sh_dash_o_detect_land_lane(self):
        self.assertTrue(
            land_lane_calls.runs_script('flock -c "python3 land_lane.py" /tmp/lock', land_lane_calls.SCRIPT_NAME)
        )
        self.assertTrue(
            land_lane_calls.runs_script(
                "sh -o errexit ~/.claude/scripts/tools/hook-python land_lane.py", land_lane_calls.SCRIPT_NAME
            )
        )

    def test_parse_bash_returns_typed_nodes(self):
        root = bash_ast.parse_bash("echo hi | wc -l")
        if root is None:
            self.skipTest("tree-sitter CLI or bash.so not installed")
        self.assertEqual(root.kind, "program")
        self.assertTrue(any(c.kind == "pipeline" for c in root.children))


class BashAstCliPathTest(unittest.TestCase):
    def test_unterminated_quote_on_cli_path_keeps_an_error_tree(self):
        if bash_ast.bash_grammar_path() is None or tree_sitter_xml.tree_sitter_command() is None:
            self.skipTest("tree-sitter CLI or bash.so not installed")
        bash_ast.parse_bash.cache_clear()
        with mock.patch.object(bash_ast_parse, "_python_parser", return_value=None):
            root = bash_ast.parse_bash('git reset --hard "unterminated')
        bash_ast.parse_bash.cache_clear()
        self.assertIsNotNone(root)
        self.assertTrue(bash_ast.has_error(root))


class ReadCommandCase(unittest.TestCase):
    def setUp(self):
        if bash_ast.parse_bash("true") is None:
            self.skipTest("tree-sitter CLI or bash.so not installed")

    def read(self, command):
        parsed = bash_ast.read_command(command)
        self.assertTrue(parsed.readable, f"{command!r}: {parsed.unreadable_reason}")
        return parsed

    def after_success(self, command, earlier, later):
        return bash_ast.runs_only_after_success(self.read(command), earlier, later)

    def surely_ran(self, command, succeeded):
        parsed = self.read(command)
        return [bash_ast.step_surely_ran(parsed, i, succeeded) for i in range(len(parsed.statements))]

    def operators(self, command):
        return [statement.operator for statement in self.read(command).statements]


class RunsOnlyAfterSuccessTest(ReadCommandCase):
    def test_steps_chained_by_and_run_only_after_the_earlier_step_succeeded(self):
        self.assertTrue(self.after_success("a && b && c", 0, 1))
        self.assertTrue(self.after_success("a && b && c", 0, 2))
        self.assertTrue(self.after_success("a && b && c", 1, 2))

    def test_semicolon_newline_or_and_pipe_let_the_later_step_run_after_a_failure(self):
        for command in ("a ; b", "a\nb", "a || b", "a | b"):
            self.assertFalse(self.after_success(command, 0, 1), command)

    def test_one_loose_operator_anywhere_between_the_steps_breaks_the_chain(self):
        self.assertTrue(self.after_success("a && b; c", 0, 1))
        self.assertFalse(self.after_success("a && b; c", 0, 2))
        self.assertFalse(self.after_success("a && b; c", 1, 2))

    def test_a_step_is_not_gated_by_itself_or_by_a_later_step(self):
        self.assertFalse(self.after_success("a && b && c", 1, 1))
        self.assertFalse(self.after_success("a && b && c", 2, 0))

    def test_a_group_opened_on_the_line_after_an_operator_keeps_the_chain_inside_it(self):
        for command in ("a &&\n{ b; c; }", "a &&\n(b; c)"):
            with self.subTest(command=command):
                self.assertTrue(self.after_success(command, 0, 2), command)

    def test_pipes_after_the_first_and_keep_the_chain(self):
        command = "a && b 2>&1 | tail && c | tail"
        self.assertEqual([self.after_success(command, 0, later) for later in (1, 2, 3, 4)], [True] * 4)

    def test_a_pipe_right_after_the_earlier_step_breaks_the_chain(self):
        self.assertFalse(self.after_success("a | cat && b", 0, 2))

    def test_a_group_entered_through_and_holds_the_chain_until_it_closes(self):
        self.assertTrue(self.after_success("a && { b; c; }; d", 0, 1))
        self.assertTrue(self.after_success("a && { b; c; }; d", 0, 2))
        self.assertFalse(self.after_success("a && { b; c; }; d", 0, 3))
        self.assertTrue(self.after_success("a && (b; c); d", 0, 2))
        self.assertFalse(self.after_success("a && (b; c); d", 0, 3))

    def test_a_group_that_is_not_entered_through_and_gives_no_chain(self):
        self.assertFalse(self.after_success("a; { b; c; }", 0, 2))

    def test_an_or_before_the_earlier_step_can_skip_it(self):
        self.assertFalse(self.after_success("t || a && b", 1, 2))
        self.assertFalse(self.after_success("x && t || a && b", 2, 3))
        self.assertTrue(self.after_success("t || x; a && b", 2, 3))
        self.assertTrue(self.after_success("t || x\na && b", 2, 3))
        self.assertTrue(self.after_success("t & a && b", 1, 2))

    def test_a_lone_ampersand_ends_the_chain(self):
        self.assertFalse(self.after_success("a & b", 0, 1))
        self.assertFalse(self.after_success("a && b & c", 0, 2))


class StepSurelyRanTest(ReadCommandCase):
    def test_after_success_only_or_hides_a_step(self):
        self.assertEqual(self.surely_ran("a && b || c", True), [True, True, False])

    def test_after_failure_setup_steps_do_not_hide_the_next_step(self):
        command = "cd x && source v && FOO=1 && export A=1 && pytest && eslint"
        self.assertEqual(self.surely_ran(command, False), [True, True, True, True, True, False])

    def test_after_failure_a_setup_step_before_a_newline_continuation_does_not_hide_the_next_step(self):
        self.assertEqual(self.surely_ran("cd /r &&\nsource env &&\nmake test", False), [True, True, True])

    def test_after_failure_and_or_both_hide_a_step(self):
        self.assertEqual(self.surely_ran("a && b; c", False), [True, False, False])

    def test_after_failure_semicolon_and_pipe_steps_ran(self):
        self.assertEqual(self.surely_ran("a; b | c", False), [True, True, True])

    def test_a_step_sent_to_the_background_never_surely_ran(self):
        self.assertEqual(self.surely_ran("a & b", True), [False, True])
        self.assertEqual(self.surely_ran("x; a && b | c &", True), [True, False, False, False])


class AndStepsTest(ReadCommandCase):
    def test_a_command_joined_only_by_and_gives_its_stripped_steps(self):
        self.assertEqual(["ruff check .", "pytest -q"], bash_ast.and_step_texts(self.read("ruff check . && pytest -q")))

    def test_an_operator_inside_a_parenthesised_group_stays_in_its_step(self):
        cases = {
            "lint && (cd web && npm exec -- vitest run)": ["lint", "(cd web && npm exec -- vitest run)"],
            "(cd web && npm test) && (cd api; pytest | tail || true)": [
                "(cd web && npm test)",
                "(cd api; pytest | tail || true)",
            ],
            "(a && b) | c": None,
            "(a && b) || c": None,
            "'(' && x": ["'('", "x"],
        }
        for command, expected in cases.items():
            with self.subTest(command):
                self.assertEqual(expected, bash_ast.and_step_texts(self.read(command)))

    def test_any_other_operator_gives_none(self):
        for command in ("a || b", "a | b", "a && b; c", "a & b", "a && b &"):
            with self.subTest(command):
                self.assertIsNone(bash_ast.and_step_texts(self.read(command)))

    def test_a_step_keeps_its_negation_and_its_redirects(self):
        cases = {
            "! a && b": ["! a", "b"],
            "a && ! rg -n x f": ["a", "! rg -n x f"],
            "(a) >x && b": ["(a) >x", "b"],
        }
        for command, expected in cases.items():
            with self.subTest(command):
                self.assertEqual(expected, bash_ast.and_step_texts(self.read(command)))

    def test_a_heredoc_outside_a_substitution_gives_none(self):
        self.assertIsNone(bash_ast.and_step_texts(self.read("a <<E && b\nhi\nE")))


class ClosersJoinedTest(ReadCommandCase):
    def test_a_group_closer_after_a_semicolon_stays_in_its_group(self):
        parsed = self.read("{ a; } && b")
        self.assertEqual("{ a; }", parsed.text[parsed.compounds[0].span.start : parsed.compounds[0].span.end])
        self.assertEqual([(), ()], [s.compound[1:] for s in parsed.statements])
        self.assertEqual(1, len(parsed.statements[0].compound))
        self.assertEqual("&&", parsed.statements[1].operator)

    def test_a_redirect_after_a_group_closer_belongs_to_the_group_and_is_no_statement(self):
        parsed = self.read("( a ) 2>&1 && b")
        self.assertEqual([("a",), ("b",)], [s.words for s in parsed.statements])
        self.assertEqual("( a )", parsed.text[parsed.compounds[0].span.start : parsed.compounds[0].span.end])

    def test_words_after_a_list_redirect_join_the_last_command_not_its_substitution(self):
        parsed = self.read("cd x && git push origin $(git branch --show-current) 2>/dev/null --tags")
        expected = ("git", "push", "origin", "$(git branch --show-current)", "--tags")
        self.assertEqual(expected, parsed.statements[1].words)
        self.assertEqual(("git", "branch", "--show-current"), parsed.statements[2].words)

    def test_a_redirect_after_a_list_binds_to_the_last_command_only(self):
        cases = {
            "a && b > f": [[], ["f"]],
            "a || b > f": [[], ["f"]],
            "S=/t && b > f 2>&1": [[], ["f", "1"]],
            "S=1 && b | c > f": [[], [], ["f"]],
            "true && S=1 && b > f": [[], [], ["f"]],
        }
        for command, expected in cases.items():
            with self.subTest(command):
                parsed = self.read(command)
                targets = [[r.target for r in s.redirects] for s in parsed.statements]
                self.assertEqual(expected, targets)

    def test_a_group_closer_behind_an_ampersand_leaves_the_statement_in_the_background(self):
        parsed = self.read("{ a & } && b")
        self.assertEqual([True, False], [s.background for s in parsed.statements])

    def test_a_brace_group_reads_as_one_pipeline(self):
        parsed = self.read("{ a | tail; } && b")
        self.assertEqual(["", "|", "&&"], [s.operator for s in parsed.statements])
        self.assertEqual(("tail",), bash_ast.last_stage(parsed, 1).words)

    def test_each_pipe_both_in_a_step_becomes_a_pipe_step(self):
        parsed = self.read("a |& b | c 'x|&y'")
        self.assertEqual(["", "|&", "|"], [s.operator for s in parsed.statements])
        self.assertEqual([False, True, True], [bash_ast.is_piped(s) for s in parsed.statements])


class CompoundCommandsTest(ReadCommandCase):
    def test_a_for_loop_is_a_group_whose_end_joins_the_step_before_it(self):
        parsed = self.read("for f in x; do y; done && b")
        self.assertEqual(("for_statement", "body"), parsed.statements[0].compound[0][:2])
        self.assertEqual(("x",), parsed.compounds[0].values)
        self.assertEqual(("&&", ()), (parsed.statements[1].operator, parsed.statements[1].compound))

    def test_each_loop_and_if_keyword_opens_a_group(self):
        kinds = {
            "for f in x; do y; done": "for_statement",
            "while x; do y; done": "while_statement",
            "until x; do y; done": "while_statement",
            "select f in x; do y; done": "for_statement",
            "if x; then y; fi": "if_statement",
        }
        for command, kind in kinds.items():
            with self.subTest(command=command):
                parsed = self.read(command)
                self.assertEqual(kind, parsed.compounds[0].kind)
                self.assertEqual(("y",), parsed.statements[-1].words)
                self.assertEqual(kind, parsed.statements[-1].compound[0][0])

    def test_then_else_and_elif_are_parts_of_one_if_group(self):
        parsed = self.read("if x; then a; elif y; then b; else c; fi")
        self.assertEqual(["condition", "then", "elif", "elif", "else"], [s.compound[0][1] for s in parsed.statements])
        self.assertEqual(1, len(parsed.compounds))

    def test_an_end_word_inside_a_subshell_keeps_the_loop_inside_it(self):
        parsed = self.read("( for f in x; do y; done)")
        self.assertEqual(["subshell", "for_statement"], [c.kind for c in parsed.compounds])
        self.assertEqual(0, parsed.compounds[1].parent)

    def test_an_end_word_behind_an_ampersand_sends_the_loop_to_the_background(self):
        parsed = self.read("for f in x; do y; done & wait")
        self.assertEqual([True, False], [s.background for s in parsed.statements])
        self.assertEqual("&", parsed.statements[1].operator)

    def test_nested_compound_commands_balance(self):
        parsed = self.read("for f in x; do for g in y; do z; done; done")
        self.assertEqual([-1, 0], [c.parent for c in parsed.compounds])
        self.assertEqual(2, len(parsed.statements[0].compound))

    def test_a_case_command_and_a_keyword_that_starts_no_step_are_left_alone(self):
        parsed = self.read("case x in y) z;; esac && echo for && ls done")
        self.assertEqual([("z",), ("echo", "for"), ("ls", "done")], [s.words for s in parsed.statements])


class LastStageTest(ReadCommandCase):
    def test_the_last_stage_of_a_pipeline_gives_its_words(self):
        parsed = self.read("a | b | tail -2")
        self.assertIsNone(bash_ast.last_stage(parsed, 0))
        self.assertIsNone(bash_ast.last_stage(parsed, 1))
        self.assertEqual(("tail", "-2"), bash_ast.last_stage(parsed, 2).words)

    def test_a_pipe_both_step_gives_its_last_part(self):
        parsed = self.read("a |& tail")
        self.assertEqual(("tail",), bash_ast.last_stage(parsed, 1).words)

    def test_a_step_with_no_pipe_is_no_pipeline(self):
        self.assertIsNone(bash_ast.last_stage(self.read("tail log && b"), 0))


class DecodeAnsiCTest(unittest.TestCase):
    def test_a_code_point_above_the_unicode_range_does_not_crash(self):
        for word in ("\\U00110000", "\\UFFFFFFFF"):
            with self.subTest(word=word):
                self.assertEqual(bash_ast.decode_ansi_c(word), word)

    def test_a_code_point_in_range_decodes(self):
        self.assertEqual(bash_ast.decode_ansi_c("\\U0010FFFF\\x41"), "\U0010ffffA")


class HeredocBodyLineNumbersTest(ReadCommandCase):
    def test_body_and_terminator_lines_are_numbered_from_one(self):
        cases = {
            "one body": ("cat <<EOF\nbody\nEOF\necho x", {2, 3}),
            "a body fed to a shell": ("bash <<EOF\necho x\nEOF\n", {2, 3}),
            "no terminator": ("cat <<EOF\nbody\n", set()),
            "no heredoc": ("echo x\necho y", set()),
        }
        for name, (script, expected) in cases.items():
            with self.subTest(name=name):
                self.assertEqual(expected, bash_ast.heredoc_body_line_numbers(script))


class RedirectTargetWordsTest(ReadCommandCase):
    def outer_targets(self, command):
        targets = []
        for statement in self.read(command).statements:
            in_substitution = any(kind in bash_ast.SUBSTITUTION_KINDS for kind, _part, _number in statement.compound)
            if not in_substitution:
                targets.extend(redirect.raw_target for redirect in statement.redirects)
        return targets

    def test_each_redirect_operator_form_gives_its_target_word(self):
        cases = {
            "echo hi > a.txt": ["a.txt"],
            "echo hi >> a.txt": ["a.txt"],
            "echo hi > 'a b'": ["'a b'"],
            "echo hi > a.txt; echo x > b.txt": ["a.txt", "b.txt"],
        }
        for text, expected in cases.items():
            self.assertEqual(self.outer_targets(text), expected, text)

    def test_a_process_substitution_and_a_quoted_operator_are_no_redirect(self):
        self.assertEqual(self.outer_targets("echo hi >(cat)"), [])
        self.assertEqual(self.outer_targets("echo 'a > b'"), [])
        self.assertEqual(self.outer_targets("echo $((a>b)) > out"), ["out"])

    def test_a_redirect_inside_a_substitution_is_no_target_of_the_outer_statement(self):
        cases = {
            "echo $(date > /tmp/d)*": [],
            "x=$(make 2> /tmp/err)[1]": [],
            "echo hi > $(date)/x": ["$(date)/x"],
            "echo `date > /tmp/d` > out": ["out"],
        }
        for text, expected in cases.items():
            self.assertEqual(self.outer_targets(text), expected, text)

    def test_a_zsh_only_redirect_operator_is_unreadable(self):
        for operator in (">>|", "&>>|", ">&|", ">>&|", ">!", ">>!", ">&!"):
            with self.subTest(operator=operator):
                self.assertFalse(bash_ast.read_command(f"echo hi {operator} {{a,b}}").readable)


class HeredocSubstitutionTest(ReadCommandCase):
    def substituted(self, command):
        return [
            statement.words
            for statement in self.read(command).statements
            if any(kind in bash_ast.SUBSTITUTION_KINDS for kind, _part, _number in statement.compound)
        ]

    def test_a_substitution_in_an_unquoted_body_is_read(self):
        cases = {
            "dollar": "cat <<E\n$(pytest -x)\nE",
            "backtick": "cat <<E\nrun `pytest -x` now\nE",
            "tab stripped": "cat <<-E\n\t$(pytest -x)\n\tE",
            "after a group": "{ cat; } <<E\n`pytest -x`\nE",
        }
        for name, command in cases.items():
            with self.subTest(name=name):
                self.assertEqual([("pytest", "-x")], self.substituted(command))

    def test_a_quoted_delimiter_keeps_the_body_as_data(self):
        self.assertEqual([], self.substituted("cat <<'E'\n$(pytest) `pytest`\nE"))


class ReadCommandSkeletonTest(ReadCommandCase):
    def test_a_lone_dash_before_a_heredoc_stays_a_word(self):
        parsed = self.read("python3 - <<'EOF'\nprint(1)\nEOF")
        self.assertEqual(("python3", "-"), parsed.statements[0].words)

    def test_the_statement_after_a_heredoc_line_is_read(self):
        parsed = self.read("git commit -F - <<'EOF' && git push\nbody\nEOF")
        self.assertEqual([("git", "commit", "-F", "-"), ("git", "push")], [s.words for s in parsed.statements])
        self.assertEqual("&&", parsed.statements[1].operator)

    def test_the_span_of_a_statement_in_non_ascii_text_slices_back_to_its_text(self):
        command = 'echo "héllo ✓" && ls é'
        parsed = self.read(command)
        texts = [command[s.span.start : s.span.end] for s in parsed.statements]
        self.assertEqual(['echo "héllo ✓"', "ls é"], texts)


class WheelCliParityTest(unittest.TestCase):
    def summaries(self, python_parser_missing):
        bash_ast.parse_bash.cache_clear()
        bash_ast.read_command.cache_clear()
        result = {}
        patch = None
        if python_parser_missing:
            patch = mock.patch.object(bash_ast_parse, "_python_parser", return_value=None)
        try:
            if patch:
                patch.start()
            for command in PARITY_COMMANDS:
                parsed = bash_ast.read_command(command)
                result[command] = (
                    parsed.readable,
                    parsed.unreadable_reason,
                    [
                        (s.operator, s.background, s.kind, s.words, s.raw_words, s.span, s.compound, s.redirect_pairs)
                        for s in parsed.statements
                    ],
                )
        finally:
            if patch:
                patch.stop()
            bash_ast.parse_bash.cache_clear()
            bash_ast.read_command.cache_clear()
        return result

    def test_the_wheel_and_the_cli_read_the_same_statements(self):
        has_cli = bash_ast.bash_grammar_path() is not None and tree_sitter_xml.tree_sitter_command()
        has_wheel = importlib.util.find_spec("tree_sitter_bash") is not None
        if not has_wheel or not has_cli:
            self.skipTest("needs both the tree-sitter wheel and the CLI with a bash grammar")
        self.assertEqual(self.summaries(False), self.summaries(True))


if __name__ == "__main__":
    unittest.main()
