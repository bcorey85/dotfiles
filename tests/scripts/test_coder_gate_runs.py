"""Coder gate command execution, interpreter selection and cross-checkout session pointers."""

import json
import os
import pathlib
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

from coder_gate_test_support import GATE_SCRIPT, GIT_IDENTITY, load_gate_module


class RunCommandsTests(unittest.TestCase):
    def setUp(self):
        temp_directory = tempfile.TemporaryDirectory()
        self.addCleanup(temp_directory.cleanup)
        self.repo = pathlib.Path(temp_directory.name)
        self.gate = load_gate_module()

    def run_gate_commands(self, *commands, env=None):
        gate = {"repoRoot": str(self.repo), "commands": list(commands), "env": env or {}}
        return self.gate.run_commands(gate)

    def started_command(self, cap_available):
        started = []

        def fake_run_process(command, _repo_root, env=None, timeout=None):
            started.append(command)
            return (0, "", "")

        with (
            mock.patch.object(self.gate.memory_cap_scope, "cap_available", return_value=cap_available),
            mock.patch.object(self.gate.script_utils, "run_process", side_effect=fake_run_process),
        ):
            self.run_gate_commands("echo hi")
        return started[0]

    def test_a_capped_machine_runs_each_command_as_the_capped_argv(self):
        argv = self.started_command(True)

        self.assertIn("--slice=tests.slice", argv)
        self.assertEqual(["/bin/sh", "-c", "echo hi"], argv[-3:])

    def test_a_machine_without_a_scope_runs_the_plain_shell_command(self):
        self.assertEqual("echo hi", self.started_command(False))

    COLLISION_TEXT = 'django.db.utils.OperationalError: database "test_app" is being accessed by other users'

    def collide_times(self, collisions):
        # A command that prints a test-database collision and exits 1 for its first `collisions` runs, then passes.
        counter = self.repo / "runs"
        script = (
            f'echo x >> "{counter}"; if [ "$(wc -l < "{counter}")" -le {collisions} ]; '
            f"then echo '{self.COLLISION_TEXT}'; exit 1; fi; echo '2 passed in 0.1s'"
        )
        return script

    def test_a_collision_that_passes_on_the_retry_is_a_pass_after_one_wait(self):
        with mock.patch.object(self.gate.collision_retry, "wait_out_collision") as wait:
            run = self.run_gate_commands(self.collide_times(1))

        self.assertEqual([], run.failures)
        wait.assert_called_once_with()

    def test_a_second_collision_is_a_setup_fault_naming_the_fix_and_no_real_failure(self):
        with mock.patch.object(self.gate.collision_retry, "wait_out_collision") as wait:
            run = self.run_gate_commands(self.collide_times(5))

        wait.assert_called_once_with()
        self.assertEqual(2, len((self.repo / "runs").read_text().splitlines()))
        sorted_failures = self.gate.sort_failures(run.failures, str(self.repo))
        self.assertEqual([], sorted_failures.real_failures)
        (fault,) = sorted_failures.setup_faults
        self.assertIn("test database collision", self.gate.setup_fault_note(fault))
        self.assertIn("gate-env.json", self.gate.setup_fault_note(fault))

    def test_a_collided_run_that_exits_zero_gets_no_wait_and_no_retry(self):
        script = f"echo x >> \"{self.repo / 'runs'}\"; echo '{self.COLLISION_TEXT}'; echo '2 passed in 0.1s'"

        with mock.patch.object(self.gate.collision_retry, "wait_out_collision") as wait:
            run = self.run_gate_commands(script)

        wait.assert_not_called()
        self.assertEqual([], run.failures)
        self.assertEqual(1, len((self.repo / "runs").read_text().splitlines()))

    def test_a_collision_with_too_little_budget_left_for_a_retry_is_not_waited_for_or_retried(self):
        gate = {"repoRoot": str(self.repo), "commands": [self.collide_times(5)], "env": {}}
        budget = self.gate.MIN_COMMAND_SECONDS + 5

        with mock.patch.object(self.gate.collision_retry, "wait_out_collision") as wait:
            run = self.gate.run_commands(gate, budget)

        wait.assert_not_called()
        self.assertEqual(1, len((self.repo / "runs").read_text().splitlines()))
        sorted_failures = self.gate.sort_failures(run.failures, str(self.repo))
        self.assertEqual([], sorted_failures.real_failures)
        self.assertEqual(1, len(sorted_failures.setup_faults))

    def test_a_retry_that_times_out_is_stored_with_the_retry_timeout(self):
        timeouts = []
        results = [(1, "", self.COLLISION_TEXT), (None, "partial output", "")]

        def fake_run_process(_command, _repo_root, env=None, timeout=None):
            timeouts.append(timeout)
            return results[len(timeouts) - 1]

        gate = {"repoRoot": str(self.repo), "commands": ["any command"], "env": {}}
        budget = self.gate.MIN_COMMAND_SECONDS + self.gate.collision_retry.TEST_DB_COLLISION_WAIT_SECONDS + 40
        with (
            mock.patch.object(self.gate.collision_retry, "wait_out_collision"),
            mock.patch.object(self.gate.script_utils, "run_process", side_effect=fake_run_process),
        ):
            run = self.gate.run_commands(gate, budget)

        self.assertEqual(2, len(timeouts))
        (timed_out_command,) = run.timed_out
        self.assertEqual(timeouts[1], timed_out_command[2])

    def test_an_ordinary_failure_is_not_retried(self):
        with mock.patch.object(self.gate.collision_retry, "wait_out_collision") as wait:
            run = self.run_gate_commands("echo 'FAIL: test_x (a.T)'; exit 1")

        wait.assert_not_called()
        self.assertEqual(1, len(run.failures))

    def test_a_failing_command_reports_its_exit_code_and_both_streams(self):
        failures, skipped, _, _ = self.run_gate_commands("echo to-stdout; echo to-stderr >&2; exit 3")

        self.assertEqual([], skipped)
        ((_command, outcome, output),) = failures
        self.assertEqual("exit 3", outcome)
        self.assertIn("to-stdout", output)
        self.assertIn("to-stderr", output)

    def test_the_gate_variables_reach_the_command(self):
        failures, _, _, _ = self.run_gate_commands('test "$GATE_PROBE" = set', env={"GATE_PROBE": "set"})

        self.assertEqual([], failures)

    def test_a_timeout_kills_a_child_that_holds_the_pipes_open(self):
        marker = self.repo / "survived"
        self.gate.COMMAND_TIMEOUT_SECONDS = 1
        started = time.monotonic()

        command = f"echo before; (sleep 3; touch {marker}) & wait"

        failures, _, timed_out, _ = self.run_gate_commands(command)

        self.assertLess(time.monotonic() - started, 3)
        self.assertEqual([], failures)
        ((timed_out_command, output, command_timeout),) = timed_out
        self.assertEqual(command, timed_out_command)
        self.assertEqual(1, command_timeout)
        self.assertIn("before", output)
        time.sleep(3)
        self.assertFalse(marker.exists())


class SessionPointerTests(unittest.TestCase):
    """The hand-back hook runs the gate that this session's `set` stored, whatever checkout the hook's cwd is."""

    SESSION = "session-one"

    def setUp(self):
        temp_directory = tempfile.TemporaryDirectory()
        self.addCleanup(temp_directory.cleanup)
        root = pathlib.Path(temp_directory.name)
        self.home = root / "home"
        self.home.mkdir()
        self.repo_a = root / "repo_a"
        self.repo_b = root / "repo_b"
        self.env = {**os.environ, **GIT_IDENTITY, "HOME": str(self.home), "CLAUDE_TOOLKIT_TELEMETRY": "0"}
        self.env.pop("CLAUDE_CODE_SESSION_ID", None)
        for repo in (self.repo_a, self.repo_b):
            repo.mkdir()
            subprocess.run(["git", "init", "-q"], cwd=repo, check=True, env=self.env)

    def gate_verb(self, repo, *arguments, session_id=SESSION):
        env = dict(self.env)
        if session_id:
            env["CLAUDE_CODE_SESSION_ID"] = session_id
        return subprocess.run(
            [sys.executable, "-B", str(GATE_SCRIPT), *arguments], cwd=repo, env=env, capture_output=True, text=True
        )

    def gate_hook(self, event_cwd, session_id=SESSION):
        event = {
            "agent_type": "coder",
            "agent_id": "a1",
            "cwd": str(event_cwd),
            "session_id": session_id,
            "tool_input": {"message": "BEHAVIOR: done"},
        }
        return subprocess.run(
            [sys.executable, "-B", str(GATE_SCRIPT), "hook"],
            cwd=event_cwd,
            env=self.env,
            input=json.dumps(event),
            capture_output=True,
            text=True,
        )

    def stored_coders(self, repo):
        return json.loads((repo / ".git/coder-gate.json").read_text())["coders"]

    def pointer_files(self):
        return list((self.home / ".claude/coder-gate-sessions").glob("*.json"))

    def test_a_hook_from_another_checkout_runs_the_gate_set_in_the_first_checkout(self):
        done = self.gate_verb(self.repo_a, "set", "pwd > ran_here.txt")
        self.assertEqual(0, done.returncode, done.stderr)
        done = self.gate_verb(self.repo_b, "set", "exit 3", session_id=None)
        self.assertEqual(0, done.returncode, done.stderr)

        hook = self.gate_hook(self.repo_b)

        self.assertEqual(0, hook.returncode, hook.stderr)
        self.assertEqual("allow", json.loads(hook.stdout)["hookSpecificOutput"]["permissionDecision"])
        self.assertEqual("pass", self.stored_coders(self.repo_a)["a1"]["result"])
        ran_in = (self.repo_a / "ran_here.txt").read_text().strip()
        self.assertEqual(self.repo_a.resolve(), pathlib.Path(ran_in).resolve())
        self.assertFalse((self.repo_b / "ran_here.txt").exists())
        self.assertEqual({}, self.stored_coders(self.repo_b))

    def test_with_no_pointer_the_hook_runs_the_gate_of_its_cwd(self):
        self.gate_verb(self.repo_a, "set", "exit 3", session_id=None)

        hook = self.gate_hook(self.repo_a)

        self.assertEqual([], self.pointer_files())
        self.assertEqual("deny", json.loads(hook.stdout)["hookSpecificOutput"]["permissionDecision"])
        self.assertEqual("deny", self.stored_coders(self.repo_a)["a1"]["result"])

    def test_a_pointer_whose_gate_file_is_gone_allows_and_does_not_run_the_cwds_gate(self):
        self.gate_verb(self.repo_a, "set", "echo a")
        self.gate_verb(self.repo_b, "set", "exit 3", session_id=None)
        (self.repo_a / ".git/coder-gate.json").unlink()

        hook = self.gate_hook(self.repo_b)

        self.assertEqual(0, hook.returncode, hook.stderr)
        self.assertNotIn("deny", hook.stdout)
        self.assertEqual({}, self.stored_coders(self.repo_b))

    def test_a_second_set_in_the_same_session_moves_the_pointer_to_the_new_repo(self):
        self.gate_verb(self.repo_a, "set", "echo a")
        self.gate_verb(self.repo_b, "set", "pwd > ran_here.txt")

        hook = self.gate_hook(self.repo_a)

        self.assertEqual("allow", json.loads(hook.stdout)["hookSpecificOutput"]["permissionDecision"])
        self.assertTrue((self.repo_b / "ran_here.txt").exists())
        self.assertEqual({}, self.stored_coders(self.repo_a))

    def test_an_unreadable_or_gateless_pointer_falls_back_to_the_cwds_gate_and_reports_it(self):
        cases = [
            ("corrupt json", "{not json", "unreadable session pointer"),
            ("no gateFile", "{}", "has no gateFile"),
            ("not an object", "[]", "not a JSON object"),
        ]
        for name, text, message in cases:
            with self.subTest(name):
                self.gate_verb(self.repo_a, "set", "echo a")
                self.gate_verb(self.repo_b, "set", "exit 3", session_id=None)
                self.pointer_files()[0].write_text(text)

                hook = self.gate_hook(self.repo_b)

                self.assertEqual("deny", json.loads(hook.stdout)["hookSpecificOutput"]["permissionDecision"])
                self.assertIn(message, hook.stderr)

    def test_clear_removes_the_pointer_it_names_and_leaves_another_gates_pointer(self):
        self.gate_verb(self.repo_a, "set", "echo a")
        self.assertEqual(1, len(self.pointer_files()))

        self.gate_verb(self.repo_b, "set", "echo b", session_id="other-session")
        self.gate_verb(self.repo_b, "clear", session_id=self.SESSION)
        self.assertEqual(2, len(self.pointer_files()))

        self.gate_verb(self.repo_a, "clear")

        remaining = [json.loads(pointer.read_text())["gateFile"] for pointer in self.pointer_files()]
        self.assertEqual(
            [str((self.repo_b / ".git/coder-gate.json").resolve())],
            [str(pathlib.Path(gate_file).resolve()) for gate_file in remaining],
        )


class PinnedInterpreterTests(unittest.TestCase):
    """A linked worktree has no `.python-version` while the main checkout pins one: every gate run still gets the
    pyenv shims first and the pinned version."""

    def setUp(self):
        temp_directory = tempfile.TemporaryDirectory()
        self.addCleanup(temp_directory.cleanup)
        root = pathlib.Path(temp_directory.name)
        main_checkout = root / "main"
        self.linked = root / "linked"
        subprocess.run(["git", "init", "-q", str(main_checkout)], check=True)
        subprocess.run(
            [
                "git",
                "-C",
                str(main_checkout),
                "-c",
                "user.name=t",
                "-c",
                "user.email=t@t",
                "commit",
                "-q",
                "--allow-empty",
                "-m",
                "base",
            ],
            check=True,
        )
        subprocess.run(["git", "-C", str(main_checkout), "worktree", "add", "-q", str(self.linked)], check=True)
        (main_checkout / ".python-version").write_text("3.12.4\n")
        shim = root / "pyenv" / "shims" / "pinned-gate-tool"
        shim.parent.mkdir(parents=True)
        shim.write_text('#!/bin/sh\n[ "$PYENV_VERSION" = 3.12.4 ]\n')
        shim.chmod(0o755)
        environment = mock.patch.dict(os.environ, {"PYENV_ROOT": str(root / "pyenv")})
        environment.start()
        self.addCleanup(environment.stop)
        self.gate = load_gate_module()

    def test_run_commands_runs_a_tool_only_the_shims_hold(self):
        gate = {"repoRoot": str(self.linked), "commands": ["pinned-gate-tool"], "env": {}}

        run = self.gate.run_commands(gate)

        self.assertEqual([], run.failures)

    def test_the_gates_own_variables_go_on_top_of_the_check_env(self):
        gate = {
            "repoRoot": str(self.linked),
            "commands": ['test "$PYENV_VERSION" = 9.9'],
            "env": {"PYENV_VERSION": "9.9"},
        }

        run = self.gate.run_commands(gate)

        self.assertEqual([], run.failures)


if __name__ == "__main__":
    unittest.main()
