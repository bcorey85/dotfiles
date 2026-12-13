"""Checks for log_skill_usage.py, the Claude Code skill-usage telemetry hook.

Set HOOK_SCRIPTS_DIR to run against another directory of scripts."""

import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

import toolkit_paths

SCRIPT = pathlib.Path(os.environ.get("HOOK_SCRIPTS_DIR") or toolkit_paths.TELEMETRY_DIR) / "log_skill_usage.py"


def run_hook(stdin, telemetry: str | None = "1"):
    with tempfile.TemporaryDirectory() as scratch:
        home = pathlib.Path(scratch) / "home"
        (home / ".claude").mkdir(parents=True)
        working = pathlib.Path(scratch) / "work" / "myrepo"
        working.mkdir(parents=True)
        environment = {
            key: value
            for key, value in os.environ.items()
            if key not in ("CLAUDE_PROJECT_DIR", "SKILL_USAGE_FILE", "CLAUDE_TOOLKIT_TELEMETRY")
        }
        environment.update(HOME=str(home), TMPDIR=scratch, PWD=str(working))
        if telemetry is not None:
            environment["CLAUDE_TOOLKIT_TELEMETRY"] = telemetry
        finished = subprocess.run(
            [sys.executable, str(SCRIPT)],
            input=stdin,
            capture_output=True,
            text=True,
            env=environment,
            cwd=str(working),
        )
        log = home / ".claude" / "skill-usage.jsonl"
        rows = [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
        return finished, rows


class LogSkillUsageTest(unittest.TestCase):
    def test_user_command_writes_user_row(self):
        payload = json.dumps(
            {"hook_event_name": "UserPromptSubmit", "prompt": "<command-name>/code</command-name> fix the thing"}
        )
        finished, rows = run_hook(payload)
        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].get("skill"), "code")
        self.assertEqual(rows[0].get("via"), "user")
        self.assertIn("ts", rows[0])

    def test_skill_tool_writes_model_row(self):
        payload = json.dumps(
            {"hook_event_name": "PostToolUse", "tool_name": "Skill", "tool_input": {"skill": "review"}}
        )
        finished, rows = run_hook(payload)
        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].get("skill"), "review")
        self.assertEqual(rows[0].get("via"), "model")

    def test_plain_prompt_writes_nothing(self):
        payload = json.dumps({"hook_event_name": "UserPromptSubmit", "prompt": "just a question"})
        finished, rows = run_hook(payload)
        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(rows, [])

    def test_other_tool_writes_nothing(self):
        payload = json.dumps(
            {"hook_event_name": "PostToolUse", "tool_name": "Read", "tool_input": {"file_path": "/tmp/x"}}
        )
        finished, rows = run_hook(payload)
        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(rows, [])

    def test_switch_off_writes_nothing(self):
        payload = json.dumps(
            {"hook_event_name": "UserPromptSubmit", "prompt": "<command-name>/code</command-name> fix the thing"}
        )
        finished, rows = run_hook(payload, telemetry=None)
        self.assertEqual(finished.returncode, 0, finished.stderr)
        self.assertEqual(rows, [])


if __name__ == "__main__":
    unittest.main()
