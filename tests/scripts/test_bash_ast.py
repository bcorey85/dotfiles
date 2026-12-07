#!/usr/bin/env python3
"""Tests for lib/bash_ast.py and the 6 shell-parser git-gate bypass fixes."""

import sys
import unittest
from pathlib import Path
from unittest import mock

TESTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS_DIR))
import toolkit_paths  # noqa: E402

sys.path.insert(0, str(toolkit_paths.LIB_DIR))

import bash_ast  # noqa: E402
import git_calls  # noqa: E402
import git_destructive_calls  # noqa: E402
import land_lane_calls  # noqa: E402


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
        if bash_ast.bash_grammar_path() is None or bash_ast.tree_sitter_xml.tree_sitter_command() is None:
            self.skipTest("tree-sitter CLI or bash.so not installed")
        with mock.patch.object(bash_ast, "_python_parser", return_value=None):
            root = bash_ast.parse_bash('git reset --hard "unterminated')
        self.assertIsNotNone(root)
        self.assertTrue(bash_ast.has_error(root))


if __name__ == "__main__":
    unittest.main()
