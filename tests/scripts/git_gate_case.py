"""GateCaseBase, the helpers test_git_discipline_gate.py runs git_discipline_gate.py through."""

import functools
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

import in_process
import toolkit_paths

sys.path.insert(0, str(toolkit_paths.LIB_DIR))
sys.path.insert(0, str(toolkit_paths.GATES_DIR))

import git_discipline_gate

# The in-process gate is always the toolkit's, so a HOOK_SCRIPTS_DIR run uses a subprocess instead,
# which loads that directory's gate and libs together.
SCRIPT = pathlib.Path(os.environ.get("HOOK_SCRIPTS_DIR") or toolkit_paths.GATES_DIR) / "git_discipline_gate.py"

DIRECT_EDIT = "This is a direct-edit repo.\n"
DESTRUCTIVE_DENIED = "[git-discipline-gate] "


class GateCaseBase(unittest.TestCase):
    """The helpers that run the gate. It holds no test, so a subclass does not rerun another subclass's tests."""

    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def repo_on(self, branch, claude_md=None):
        repo = pathlib.Path(tempfile.mkdtemp(dir=str(self.tmp)))
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        subprocess.run(["git", "-C", str(repo), "symbolic-ref", "HEAD", "refs/heads/" + branch], check=True)
        if claude_md is not None:
            (repo / "CLAUDE.md").write_text(claude_md)
        return repo

    def hook_env(self, env_extra=None):
        env = {"PATH": os.environ["PATH"], "HOME": str(self.tmp), "TMPDIR": str(self.tmp)}
        if os.environ.get("HANDBACK_STORE_DIR"):
            env["HANDBACK_STORE_DIR"] = os.environ["HANDBACK_STORE_DIR"]
        env.update(toolkit_paths.SETTING_OFF_ENV)
        env.update(env_extra or {})
        return env

    def run_raw(self, stdin, cwd, env_extra=None):
        """Runs the gate as its own process, for a test of what crosses the process boundary: stdin or the env."""
        return subprocess.run(
            [sys.executable, str(SCRIPT)],
            input=stdin,
            capture_output=True,
            text=True,
            env=self.hook_env(env_extra),
            cwd=str(cwd),
        )

    def run_payload(self, stdin, cwd):
        """Runs the gate's main() in this process; under HOOK_SCRIPTS_DIR it runs the gate as its own process."""
        if os.environ.get("HOOK_SCRIPTS_DIR"):
            return self.run_raw(stdin, cwd)
        gate_run = functools.partial(git_discipline_gate.hook_input.run_gate, git_discipline_gate.main)
        return in_process.run_hook(gate_run, stdin, cwd, self.hook_env(), [str(SCRIPT)])

    def run_command(self, command, cwd=None, branch="feature", transcript_path=None, agent_type=None):
        cwd = cwd or self.repo_on(branch)
        payload = {"tool_input": {"command": command}}
        if transcript_path is not None:
            payload["transcript_path"] = transcript_path
        if agent_type is not None:
            payload["agent_type"] = agent_type
        return self.run_payload(json.dumps(payload), cwd)

    def write_transcript(self, *records):
        transcript = self.tmp / "transcript.jsonl"
        transcript.write_text("".join(json.dumps(record) + "\n" for record in records))
        return str(transcript)

    def typed_prompt(self, text, **extra):
        return {
            "type": "user",
            "origin": {"kind": "human"},
            "promptSource": "typed",
            "message": {"role": "user", "content": text},
            **extra,
        }

    def reason_of(self, finished):
        self.assertEqual(finished.returncode, 0)
        self.assertEqual(finished.stderr, "")
        decision = json.loads(finished.stdout)["hookSpecificOutput"]
        self.assertEqual(decision["hookEventName"], "PreToolUse")
        self.assertEqual(decision["permissionDecision"], "deny")
        return decision["permissionDecisionReason"]

    def assert_denied(self, command, expected_start, **options):
        reason = self.reason_of(self.run_command(command, **options))
        self.assertTrue(reason.startswith(expected_start), reason)
        return reason

    def assert_allowed(self, command, **options):
        finished = self.run_command(command, **options)
        self.assertEqual((finished.returncode, finished.stdout, finished.stderr), (0, "", ""))

    def assert_reminded(self, command, expected_start, **options):
        """The call is not denied: the gate adds `expected_start...` as additionalContext."""
        finished = self.run_command(command, **options)
        self.assertEqual((finished.returncode, finished.stderr), (0, ""))
        output = json.loads(finished.stdout)["hookSpecificOutput"]
        self.assertEqual(output["hookEventName"], "PreToolUse")
        self.assertNotIn("permissionDecision", output)
        self.assertTrue(output["additionalContext"].startswith(expected_start), output["additionalContext"])
        return output["additionalContext"]
