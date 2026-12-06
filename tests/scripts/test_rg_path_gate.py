"""Checks for rg_path_gate.py, the PreToolUse hook that denies an `rg` call with no path and no piped input.

Set RG_PATH_GATE_SCRIPT to run against another copy, such as a staged one."""

import json
import os
import pathlib
import subprocess
import sys
import unittest

import toolkit_paths

SCRIPT = pathlib.Path(os.environ.get("RG_PATH_GATE_SCRIPT") or toolkit_paths.GATES_DIR / "rg_path_gate.py")


def run_command(command, env=None):
    payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": command, "description": "d"}})
    return subprocess.run([sys.executable, str(SCRIPT)], input=payload, capture_output=True, text=True, env=env)


class RgPathGateTest(unittest.TestCase):
    def assert_denied(self, command, fixed):
        finished = run_command(command)
        self.assertEqual(finished.returncode, 0)
        decision = json.loads(finished.stdout)["hookSpecificOutput"]
        self.assertEqual(decision["permissionDecision"], "deny")
        self.assertNotIn("updatedInput", decision)
        self.assertTrue(decision["permissionDecisionReason"].startswith("[rg-path-gate] "))
        self.assertIn(f"Run this instead: {fixed}", decision["permissionDecisionReason"])

    def assert_rewritten(self, command, updated):
        finished = run_command(command)
        self.assertEqual(finished.returncode, 0)
        decision = json.loads(finished.stdout)["hookSpecificOutput"]
        self.assertEqual(decision["hookEventName"], "PreToolUse")
        self.assertNotIn("permissionDecision", decision)
        self.assertEqual(decision["updatedInput"], {"command": updated, "description": "d"})

    def assert_passes(self, command):
        finished = run_command(command)
        self.assertEqual(finished.returncode, 0)
        self.assertEqual(finished.stdout, "")

    def test_a_one_step_call_with_no_path_is_allowed_with_the_dot_path_appended(self):
        cases = [
            ("rg foo", "rg foo ."),
            ("rg 'foo bar'", "rg 'foo bar' ."),
            # Leading whitespace stays; only the trailing whitespace is replaced by " .".
            ("  rg foo  \n", "  rg foo ."),
            ("rg foo -g '*.py'", "rg foo -g '*.py' ."),
            ("rg -e pat", "rg -e pat ."),
            ("rg -A3 foo", "rg -A3 foo ."),
            ("rg -e a -e b", "rg -e a -e b ."),
            ("rg -ie pat", "rg -ie pat ."),
            ("rg -t py foo", "rg -t py foo ."),
            ("rg --regexp pat", "rg --regexp pat ."),
            ("rg --glob='*.py' foo", "rg --glob='*.py' foo ."),
            ("rg -- -foo", "rg -- -foo ."),
            # A backslash-escaped `$` in double quotes is literal, so nothing expands.
            ('rg "a\\$b"', 'rg "a\\$b" .'),
        ]
        for command, updated in cases:
            with self.subTest(command=command):
                self.assert_rewritten(command, updated)

    def test_chains_and_pipelines_with_hanging_rg_are_rewritten_without_allow(self):
        cases = [
            ("rg foo | head", "rg foo . | head"),
            ("cd /tmp && rg foo", "cd /tmp && rg foo ."),
            ("cd /tmp && rg foo | head -20", "cd /tmp && rg foo . | head -20"),
            ("rg foo && ls", "rg foo . && ls"),
            ("rg foo 2>/dev/null", "rg foo 2>/dev/null ."),
            ('rg "$X"', 'rg "$X" .'),
            ("sed -i 's/a/b/' file; rg foo", "sed -i 's/a/b/' file; rg foo ."),
        ]
        for command, updated in cases:
            with self.subTest(command=command):
                self.assert_rewritten(command, updated)

    def test_a_dollar_inside_single_quotes_is_allowed(self):
        self.assert_rewritten("rg 'foo$'", "rg 'foo$' .")

    def test_a_call_with_no_path_is_denied_with_the_fixed_command(self):
        cases = [
            ("ls && \\\nrg foo", "rg foo ."),
            ("(rg foo)", "rg foo ."),
            ("rg foo 2>", "rg foo ."),
            ("rg foo # note", "rg foo ."),
            ("rg foo;", "rg foo ."),
            ("rg foo &", "rg foo ."),
            ("rg foo\nls", "rg foo ."),
            ("rg foo\nrg bar", "rg foo ."),
        ]
        for command, fixed in cases:
            with self.subTest(command=command):
                self.assert_denied(command, fixed)

    def test_a_dangling_option_is_denied_with_no_fixed_command(self):
        for command in ["rg foo -g", "rg -e", "rg foo -g && ls", "cd /tmp && rg foo -g", "rg", "rg -t py", "rg -i"]:
            with self.subTest(command=command):
                finished = run_command(command)
                self.assertEqual(finished.returncode, 0)
                decision = json.loads(finished.stdout)["hookSpecificOutput"]
                self.assertEqual(decision["permissionDecision"], "deny")
                self.assertNotIn("Run this instead", decision["permissionDecisionReason"])
                self.assertIn("Pass the path.", decision["permissionDecisionReason"])

    def test_a_call_with_a_path_or_input_or_no_rg_command_passes(self):
        commands = [
            "rg foo src/",
            "rg foo .",
            "cat file | rg foo",
            "git log | rg foo | head",
            "rg foo < file.txt",
            "rg foo <<< 'some text'",
            "rg --files",
            "rg --files -g '*.py'",
            "rg foo -g '*.py' src",
            "rg -e pat src",
            "rg -ie pat src",
            "rg -t py foo lib",
            "rg -- -foo src",
            "rg foo -",
            "grep foo",
            "echo rg foo",
            "cat merge.txt",
            "gh pr create --title t --body \"$(cat <<'EOF'\n## Test plan\nrg -n pattern\nEOF\n)\"",
            "echo \"$(cat <<'EOF'\nrg foo\nEOF\n)\"",
            "rg 'foo",
            "",
        ]
        for command in commands:
            with self.subTest(command=command):
                self.assert_passes(command)

    def test_a_chain_whose_last_rg_step_has_no_path_is_allowed_with_the_dot_on_that_step_alone(self):
        cases = [
            (
                "sed -n '5p' file; rg -n \"words\" -g '!docs/plans'",
                "sed -n '5p' file; rg -n \"words\" -g '!docs/plans' .",
            ),
            ("cat file; rg foo", "cat file; rg foo ."),
            ("ls; rg foo", "ls; rg foo ."),
            ("grep x file && rg foo", "grep x file && rg foo ."),
            ("cat a; grep b c; rg foo", "cat a; grep b c; rg foo ."),
            ("wc -l file; rg foo", "wc -l file; rg foo ."),
            ("head file; tail file; rg -n foo", "head file; tail file; rg -n foo ."),
            ("sed -n '5,9p' file; sed -n '2p' other; rg foo", "sed -n '5,9p' file; sed -n '2p' other; rg foo ."),
        ]
        for command, updated in cases:
            with self.subTest(command=command):
                self.assert_rewritten(command, updated)

    def test_unrewritable_chains_stay_denied_with_the_fixed_command(self):
        cases = [
            # A step the gate cannot rewrite, like a subshell, still denies the chain.
            ("sed -n 5p file; (rg foo)", "rg foo ."),
            # A trailing operator or a background step leaves no last rg step to fix.
            ("sed -n 5p file; rg foo;", "rg foo ."),
            ("sed -n 5p file; rg foo &", "rg foo ."),
            ("rg foo\nls", "rg foo ."),
            # A comment changes the raw text the appended dot would land in.
            ("sed -n 5p file; rg foo # note", "rg foo ."),
        ]
        for command, fixed in cases:
            with self.subTest(command=command):
                self.assert_denied(command, fixed)

    def test_a_chain_with_a_dangling_option_or_a_pipe_stays_denied_or_passes_unchanged(self):
        # A dangling option on the chain's rg step is denied with no fixed command.
        for command in ["sed -n 5p file; rg foo -g", "cat file && rg -e"]:
            with self.subTest(command=command):
                finished = run_command(command)
                self.assertEqual(finished.returncode, 0)
                decision = json.loads(finished.stdout)["hookSpecificOutput"]
                self.assertEqual(decision["permissionDecision"], "deny")
                self.assertNotIn("Run this instead", decision["permissionDecisionReason"])
                self.assertIn("Pass the path.", decision["permissionDecisionReason"])
        # A piped rg reads its input on purpose, so the gate leaves it alone.
        for command in ["sed -n '5p' file | rg foo", "cat a; sed -n 1p b | rg foo; ls"]:
            with self.subTest(command=command):
                self.assert_passes(command)

    def test_skip_hooks_env_passes(self):
        env = dict(os.environ, CLAUDE_SKIP_HOOKS="1")
        finished = run_command("rg foo", env=env)
        self.assertEqual((finished.returncode, finished.stdout), (0, ""))

    def test_a_malformed_payload_is_reported_on_stderr_and_does_not_block(self):
        finished = subprocess.run([sys.executable, str(SCRIPT)], input="not json", capture_output=True, text=True)
        self.assertEqual((finished.returncode, finished.stdout), (0, ""))
        self.assertIn("rg_path_gate: crashed, call allowed unchecked", finished.stderr)


if __name__ == "__main__":
    unittest.main()
