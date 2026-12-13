"""Coder gate CLI, hook results and code-fork hand-back."""

import contextlib
import io
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

from coder_gate_test_support import GATE_SCRIPT, GIT_IDENTITY, load_gate_module

sys.path.insert(0, str(GATE_SCRIPT.parent.parent / "lib"))
import fork_review
import fork_transcript
import script_utils
import toolkit_paths


def commands_with(coder, outcome):
    return list(script_utils.details_with_outcome(coder["commands"], outcome))


class CoderGateEnvironmentTests(unittest.TestCase):
    def setUp(self):
        temp_directory = tempfile.TemporaryDirectory()
        self.addCleanup(temp_directory.cleanup)
        self.repo = pathlib.Path(temp_directory.name) / "repo"
        self.repo.mkdir()
        self.home = pathlib.Path(temp_directory.name) / "home"
        self.home.mkdir()
        self.env = {**os.environ, **GIT_IDENTITY, "HOME": str(self.home), "CLAUDE_TOOLKIT_TELEMETRY": "0"}
        self.env.pop("GATE_PROBE", None)
        subprocess.run(["git", "init", "-q"], cwd=self.repo, check=True, env=self.env)

    def gate_set(self, *arguments):
        return subprocess.run(
            [sys.executable, "-B", str(GATE_SCRIPT), "set", *arguments],
            cwd=self.repo,
            env=self.env,
            capture_output=True,
            text=True,
        )

    def gate_hook(self):
        event = {
            "agent_type": "coder",
            "agent_id": "a1",
            "cwd": str(self.repo),
            "tool_input": {"message": "BEHAVIOR: done"},
        }
        return subprocess.run(
            [sys.executable, "-B", str(GATE_SCRIPT), "hook"],
            cwd=self.repo,
            env=self.env,
            input=json.dumps(event),
            capture_output=True,
            text=True,
        )

    def stored_gate(self):
        return json.loads((self.repo / ".git/coder-gate.json").read_text())

    def test_the_hook_lets_a_coder_through_silently_when_no_gate_is_set(self):
        done = self.gate_hook()

        self.assertEqual(0, done.returncode)
        self.assertEqual("", done.stdout)
        self.assertEqual("", done.stderr)

    def test_set_stores_each_variable_with_its_value_unquoted(self):
        done = self.gate_set(
            "--env",
            "A=1",
            "--env",
            'B="two words"',
            "--env",
            "C='x y'",
            "--env",
            "D=",
            "python3 -m pytest tests/test_one.py",
        )

        self.assertEqual(0, done.returncode, done.stderr)
        self.assertEqual({"A": "1", "B": "two words", "C": "x y", "D": ""}, self.stored_gate()["env"])
        self.assertEqual(["python3 -m pytest tests/test_one.py"], self.stored_gate()["commands"])

    def test_help_after_any_verb_prints_usage_and_sets_no_gate(self):
        for arguments in (
            ("set", "--help"),
            ("set", "-h"),
            ("set", "python3 -m pytest tests/test_one.py", "--help"),
            ("--help",),
            ("summary", "-h"),
        ):
            with self.subTest(arguments=arguments):
                done = subprocess.run(
                    [sys.executable, "-B", str(GATE_SCRIPT), *arguments],
                    cwd=self.repo,
                    env=self.env,
                    capture_output=True,
                    text=True,
                )

                self.assertEqual(0, done.returncode, done.stderr)
                self.assertIn("usage: coder_gate.py", done.stdout)
                self.assertFalse((self.repo / ".git/coder-gate.json").exists())

    def test_a_stored_command_that_ends_in_a_help_flag_is_not_read_as_help(self):
        done = self.gate_set("python3 -m pytest tests/test_one.py -h")

        self.assertEqual(0, done.returncode, done.stderr)
        self.assertEqual(["python3 -m pytest tests/test_one.py -h"], self.stored_gate()["commands"])
        self.assertNotIn("usage:", done.stdout)

    def test_set_refuses_a_word_that_is_not_a_variable_assignment(self):
        for word in ("not-an-assignment", "A=1 B=2", "=1", "A='unclosed", "A+=1", "A=(1 2)"):
            with self.subTest(word=word):
                done = self.gate_set("--env", word, "python3 -m pytest tests/test_one.py")

                self.assertNotEqual(0, done.returncode)
                self.assertIn("--env needs NAME=value", done.stderr)

    def test_set_refuses_a_trailing_env_flag_with_no_value(self):
        for arguments in (("python3 -m pytest tests/test_one.py", "--env"), ("--env", "A=1", "--env"), ("--env",)):
            with self.subTest(arguments=arguments):
                done = self.gate_set(*arguments)

                self.assertNotEqual(0, done.returncode)
                self.assertIn("--env needs NAME=value", done.stderr)
                self.assertFalse((self.repo / ".git/coder-gate.json").exists())

    def test_the_hook_runs_each_command_with_the_stored_variables(self):
        probe = 'test "$GATE_PROBE" = "two words"'
        self.gate_set("--env", 'GATE_PROBE="two words"', probe, f"cd . && {probe}")

        done = self.gate_hook()

        self.assertEqual(0, done.returncode, done.stderr)
        self.assertEqual("pass", self.stored_gate()["coders"]["a1"]["result"])

    def gate_verb(self, verb):
        return subprocess.run(
            [sys.executable, "-B", str(GATE_SCRIPT), verb], cwd=self.repo, env=self.env, capture_output=True, text=True
        )

    def test_finish_with_no_gate_prints_none_set_and_exits_zero(self):
        done = self.gate_verb("finish")

        self.assertEqual(0, done.returncode, done.stderr)
        self.assertIn("coder gate: none set", done.stdout)

    def test_finish_runs_the_commands_when_no_coder_handed_back_and_keeps_the_gate_on_a_failure(self):
        self.gate_set("echo typecheck-error; exit 3")

        done = self.gate_verb("finish")

        self.assertEqual(1, done.returncode, done.stderr)
        self.assertIn("typecheck-error", done.stdout)
        last_line = done.stdout.strip().splitlines()[-1]
        self.assertIn("SendMessage", last_line)
        self.assertIn("coder_gate.py finish", last_line)
        stored = self.stored_gate()
        self.assertEqual("deny", stored["finish"]["result"])
        self.assertEqual({}, stored["coders"])

    def test_finish_deletes_the_gate_and_exits_zero_on_a_pass(self):
        self.gate_set("true")

        done = self.gate_verb("finish")

        self.assertEqual(0, done.returncode, done.stderr)
        self.assertIn("pass after 1 run(s)", done.stdout)
        self.assertFalse((self.repo / ".git/coder-gate.json").exists())

    def test_finish_acts_as_clear_when_a_coder_handed_back_through_the_hook(self):
        self.gate_set("exit 3")
        self.gate_hook()

        done = self.gate_verb("finish")

        self.assertEqual(0, done.returncode, done.stderr)
        self.assertIn("coder gate: deny after 1 run(s)", done.stdout)
        self.assertFalse((self.repo / ".git/coder-gate.json").exists())

    def test_finish_stops_refusing_after_three_failing_runs_and_deletes_the_gate(self):
        self.gate_set("echo still-broken; exit 3")

        for _attempt in range(3):
            refused = self.gate_verb("finish")
            self.assertEqual(1, refused.returncode, refused.stderr)
        done = self.gate_verb("finish")

        self.assertEqual(0, done.returncode, done.stderr)
        self.assertIn("still-broken", done.stdout)
        self.assertIn("This is no pass: carry each failing command", done.stdout)
        self.assertFalse((self.repo / ".git/coder-gate.json").exists())

    def test_the_hook_denies_a_command_that_needs_a_variable_the_gate_was_not_given(self):
        self.gate_set('test "$GATE_PROBE" = 1')

        done = self.gate_hook()

        self.assertEqual("deny", self.stored_gate()["coders"]["a1"]["result"])
        self.assertIn("deny", done.stdout)

    def logged_gate_rows(self):
        return script_utils.read_jsonl(self.home / ".claude/coder-gate.jsonl")

    def test_a_denial_by_a_failing_command_logs_the_failure(self):
        self.gate_set("exit 3")
        self.env["CLAUDE_TOOLKIT_TELEMETRY"] = "1"

        self.gate_hook()

        row = self.logged_gate_rows()[-1]
        self.assertEqual("deny", row["result"])
        self.assertEqual(1, row["failed"])
        self.assertNotIn("readability_failed", row)

    def test_a_failing_command_that_prints_a_byte_that_is_not_utf_8_denies_with_its_output(self):
        self.gate_set(r"printf 'bad \377 byte\n'; exit 1")

        done = self.gate_hook()

        self.assertEqual(0, done.returncode, done.stderr)
        self.assertEqual("deny", self.stored_gate()["coders"]["a1"]["result"])
        decision = json.loads(done.stdout)
        self.assertIn("bad � byte", json.dumps(decision, ensure_ascii=False))

    def test_set_judges_a_make_command_from_the_repo_root_the_gate_runs_it_in(self):
        (self.repo / "Makefile").write_text("test:\n\tpytest\n")
        (self.repo / "sub").mkdir()

        for folder in (self.repo, self.repo / "sub"):
            with self.subTest(folder=folder):
                done = subprocess.run(
                    [sys.executable, "-B", str(GATE_SCRIPT), "set", "make test"],
                    cwd=folder,
                    env=self.env,
                    capture_output=True,
                    text=True,
                )

                self.assertNotEqual(0, done.returncode)
                self.assertIn("refused", done.stderr)
        self.assertFalse((self.repo / ".git/coder-gate.json").exists())

        accepted = self.gate_set("make test FILE=x")

        self.assertEqual(0, accepted.returncode, accepted.stderr)

    def test_set_names_the_target_and_recipe_command_the_bash_hook_names(self):
        (self.repo / "Makefile").write_text("test:\n\t@PYTHONPATH=. pytest\n")
        event = {"agent_type": "coder", "cwd": str(self.repo), "tool_input": {"command": "make test"}}

        refused = self.gate_set("python3 -m pytest tests/a.py", "make test", "ruff check src/a.py")
        hook = subprocess.run(
            [sys.executable, "-B", str(GATE_SCRIPT), "bash-hook"],
            input=json.dumps(event),
            env=self.env,
            capture_output=True,
            text=True,
        )

        recipe_line = "`make test` runs `PYTHONPATH=. pytest` in target `test`."
        hook_reason = json.loads(hook.stdout)["hookSpecificOutput"]["permissionDecisionReason"]
        self.assertIn(recipe_line, hook_reason)
        self.assertIn(f"  make test\n    {recipe_line}\n", refused.stderr)
        self.assertNotIn("tests/a.py", refused.stderr)
        self.assertNotIn("src/a.py", refused.stderr)

    def test_set_refuses_command_text_it_cannot_read(self):
        refused = self.gate_set("python3 -m pytest tests/a.py", "npm test; ls *(.)")

        self.assertEqual(1, refused.returncode, refused.stderr)
        self.assertIn("  npm test; ls *(.)\n", refused.stderr)
        self.assertNotIn("tests/a.py", refused.stderr)

    def test_the_bash_hook_denies_command_text_it_cannot_read(self):
        event = {
            "agent_type": "coder",
            "cwd": str(self.repo),
            "tool_input": {"command": "python3 -m pytest tests/a.py; ls *(.)"},
        }

        hook = subprocess.run(
            [sys.executable, "-B", str(GATE_SCRIPT), "bash-hook"],
            input=json.dumps(event),
            env=self.env,
            capture_output=True,
            text=True,
        )

        self.assertEqual(0, hook.returncode, hook.stderr)
        output = json.loads(hook.stdout)["hookSpecificOutput"]
        self.assertEqual("deny", output["permissionDecision"])

    def test_set_refuses_a_make_command_from_a_repository_with_no_work_tree(self):
        bare_repo = self.repo.parent / "bare.git"
        subprocess.run(["git", "init", "-q", "--bare", str(bare_repo)], check=True, env=self.env)

        done = subprocess.run(
            [sys.executable, "-B", str(GATE_SCRIPT), "set", "make test"],
            cwd=bare_repo,
            env=self.env,
            capture_output=True,
            text=True,
        )

        self.assertNotEqual(0, done.returncode)
        self.assertIn("must run inside a git work tree", done.stderr)
        self.assertNotIn("Traceback", done.stderr)

    def gate_hook_with_timeout(self, timeout_seconds):
        # Runs the hook in this process, so the timeout constant can be set; returns what the hook printed.
        gate = load_gate_module()
        gate.COMMAND_TIMEOUT_SECONDS = timeout_seconds
        event = {
            "agent_type": "coder",
            "agent_id": "a1",
            "cwd": str(self.repo),
            "tool_input": {"message": "BEHAVIOR: done"},
        }
        printed = io.TextIOWrapper(io.BytesIO(), encoding="utf-8")
        with (
            mock.patch.dict(os.environ, self.env),
            mock.patch.object(sys, "stdin", io.StringIO(json.dumps(event))),
            contextlib.redirect_stdout(printed),
        ):
            gate.run_hook()
        printed.flush()
        return printed.buffer.getvalue().decode("utf-8")

    def test_the_hook_allows_a_gate_whose_only_command_timed_out_and_stamps_the_timeout(self):
        command = "echo FAILED test_one; sleep 5"
        self.gate_set(command)

        printed = self.gate_hook_with_timeout(1)

        coder = self.stored_gate()["coders"]["a1"]
        self.assertEqual("timeout", coder["result"])
        self.assertEqual([], commands_with(coder, "failed"))
        self.assertEqual([command], commands_with(coder, "timed-out"))
        output = json.loads(printed)["hookSpecificOutput"]
        self.assertEqual("allow", output["permissionDecision"])
        message = output["updatedInput"]["message"]
        self.assertIn(f"`{command}`", message)
        self.assertIn(f"`{command}`, timed out after 1 s", message)
        self.assertIn("timed out with no test result", message)
        self.assertIn("they are not among the failures", message)
        self.assertIn("FAILED test_one", message)
        cleared = subprocess.run(
            [sys.executable, "-B", str(GATE_SCRIPT), "clear"],
            cwd=self.repo,
            env=self.env,
            capture_output=True,
            text=True,
        )
        self.assertIn(f"failed: none, timed out (no test result): {command}", cleared.stdout)

    def test_the_hook_still_denies_a_real_failure_that_ran_beside_a_timeout(self):
        self.gate_set("sleep 5", "exit 3")

        printed = self.gate_hook_with_timeout(1)

        coder = self.stored_gate()["coders"]["a1"]
        self.assertEqual("deny", coder["result"])
        self.assertEqual(["exit 3"], commands_with(coder, "failed"))
        self.assertEqual(["sleep 5"], commands_with(coder, "timed-out"))
        self.assertEqual("deny", json.loads(printed)["hookSpecificOutput"]["permissionDecision"])

    def gate_hook_with_budget(self, budget_seconds, min_command_seconds=1):
        # Runs the hook in this process with a gate budget and a smallest start; returns what it printed.
        gate = load_gate_module()
        gate.GATE_BUDGET_SECONDS = budget_seconds
        gate.MIN_COMMAND_SECONDS = min_command_seconds
        event = {
            "agent_type": "coder",
            "agent_id": "a1",
            "cwd": str(self.repo),
            "tool_input": {"message": "BEHAVIOR: done"},
        }
        printed = io.TextIOWrapper(io.BytesIO(), encoding="utf-8")
        with (
            mock.patch.dict(os.environ, self.env),
            mock.patch.object(sys, "stdin", io.StringIO(json.dumps(event))),
            contextlib.redirect_stdout(printed),
        ):
            gate.run_hook()
        printed.flush()
        return printed.buffer.getvalue().decode("utf-8")

    def test_a_run_over_the_time_budget_names_the_commands_it_did_not_start_and_ends_with_a_verdict(self):
        self.gate_set("sleep 10", "echo second", "echo third")
        started = time.monotonic()

        printed = self.gate_hook_with_budget(2)

        self.assertLess(time.monotonic() - started, 8)
        coder = self.stored_gate()["coders"]["a1"]
        self.assertEqual("timeout", coder["result"])
        self.assertEqual(["sleep 10"], commands_with(coder, "timed-out"))
        self.assertEqual(["echo second", "echo third"], commands_with(coder, "not-started"))
        output = json.loads(printed)["hookSpecificOutput"]
        self.assertEqual("allow", output["permissionDecision"])
        message = output["updatedInput"]["message"]
        self.assertIn("HAND-BACK GATE TIME BUDGET", message)
        self.assertIn("`sleep 10`, timed out after 2 s", message)
        self.assertIn("`echo second`", message)
        self.assertIn("`echo third`", message)
        cleared = subprocess.run(
            [sys.executable, "-B", str(GATE_SCRIPT), "clear"],
            cwd=self.repo,
            env=self.env,
            capture_output=True,
            text=True,
        )
        self.assertIn("not started (time budget used up): echo second, echo third", cleared.stdout)

    def test_a_command_the_budget_leaves_no_time_for_is_not_started_and_none_timed_out(self):
        self.gate_set("sleep 2", "echo second")

        printed = self.gate_hook_with_budget(4, min_command_seconds=3)

        coder = self.stored_gate()["coders"]["a1"]
        self.assertEqual("timeout", coder["result"])
        self.assertEqual(["echo second"], commands_with(coder, "not-started"))
        self.assertEqual([], commands_with(coder, "timed-out"))
        self.assertEqual("allow", json.loads(printed)["hookSpecificOutput"]["permissionDecision"])

    def test_the_gate_budget_ends_before_the_hook_timeout_with_margin(self):
        gate = load_gate_module()
        settings = json.loads((toolkit_paths.CLAUDE_DIR / "settings.json").read_text())
        timeouts = [
            handler["timeout"]
            for group in settings["hooks"]["PreToolUse"]
            if group.get("matcher") == "SubagentHandback"
            for handler in group["hooks"]
            if "coder_gate.py hook" in handler.get("command", "")
        ]

        self.assertEqual([gate.HOOK_TIMEOUT_SECONDS], timeouts)
        self.assertGreaterEqual(gate.HOOK_TIMEOUT_SECONDS - gate.GATE_BUDGET_SECONDS, 600)

    def test_a_gate_cleared_during_the_lock_wait_lets_the_hand_back_through(self):
        gate = load_gate_module()
        self.gate_set("echo first")
        event = {
            "agent_type": "coder",
            "agent_id": "a1",
            "cwd": str(self.repo),
            "tool_input": {"message": "BEHAVIOR: done"},
        }
        gate_file = self.repo / ".git/coder-gate.json"

        def clear_while_waiting(lock_file, operation):
            gate_file.unlink(missing_ok=True)

        printed = io.StringIO()
        with (
            mock.patch.dict(os.environ, self.env),
            mock.patch.object(gate.file_lock.fcntl, "flock", side_effect=clear_while_waiting),
            mock.patch.object(sys, "stdin", io.StringIO(json.dumps(event))),
            contextlib.redirect_stdout(printed),
        ):
            gate.run_hook()

        self.assertEqual("", printed.getvalue())
        self.assertFalse(gate_file.exists())

    def test_a_gate_set_again_during_the_lock_wait_lets_the_hand_back_through(self):
        gate = load_gate_module()
        event = {
            "agent_type": "coder",
            "agent_id": "a1",
            "cwd": str(self.repo),
            "tool_input": {"message": "BEHAVIOR: done"},
        }
        gate_file = self.repo / ".git/coder-gate.json"

        self.gate_set("echo first")

        def set_again_while_waiting(lock_file, operation):
            rewritten = json.loads(gate_file.read_text())
            rewritten["setAt"] = time.time() + 5
            gate_file.write_text(json.dumps(rewritten))

        printed = io.StringIO()
        with (
            mock.patch.dict(os.environ, self.env),
            mock.patch.object(gate.file_lock.fcntl, "flock", side_effect=set_again_while_waiting),
            mock.patch.object(sys, "stdin", io.StringIO(json.dumps(event))),
            contextlib.redirect_stdout(printed),
        ):
            gate.run_hook()

        self.assertEqual("", printed.getvalue())
        self.assertEqual({}, self.stored_gate()["coders"])

    def test_a_missing_program_is_a_setup_fault_that_allows_the_hand_back_and_names_the_command(self):
        command = "no-such-runner-for-the-gate pytest tests/test_one.py"
        self.gate_set(command)

        hook = self.gate_hook()

        coder = self.stored_gate()["coders"]["a1"]
        self.assertEqual("setup-fault", coder["result"])
        self.assertEqual(0, coder["denies"])
        self.assertEqual([], commands_with(coder, "failed"))
        self.assertEqual([command], commands_with(coder, "setup-fault"))
        output = json.loads(hook.stdout)["hookSpecificOutput"]
        self.assertEqual("allow", output["permissionDecision"])
        message = output["updatedInput"]["message"]
        self.assertIn("HAND-BACK GATE SETUP FAULT", message)
        self.assertIn(f"`{command}`", message)
        self.assertIn("they are not among the failures", message)

    def test_a_module_missing_from_outside_the_repo_never_spends_a_deny(self):
        self.gate_set("""echo "ModuleNotFoundError: No module named 'sqlalchemy'"; exit 2""")

        for _ in range(4):
            hook = self.gate_hook()
            self.assertEqual("allow", json.loads(hook.stdout)["hookSpecificOutput"]["permissionDecision"])

        coder = self.stored_gate()["coders"]["a1"]
        self.assertEqual("setup-fault", coder["result"])
        self.assertEqual(0, coder["denies"])

    def test_a_missing_repo_module_or_a_missing_module_beside_a_failed_test_still_denies(self):
        (self.repo / "app").mkdir()
        commands = {
            "repo module": """echo "ModuleNotFoundError: No module named 'app.models'"; exit 2""",
            "failed test": """echo "No module named 'yaml'"; echo "1 failed, 2 passed"; exit 1""",
        }
        for case, command in commands.items():
            with self.subTest(case=case):
                (self.repo / ".git/coder-gate.json").unlink(missing_ok=True)
                self.gate_set(command)

                hook = self.gate_hook()

                self.assertEqual("deny", json.loads(hook.stdout)["hookSpecificOutput"]["permissionDecision"])
                self.assertEqual([command], commands_with(self.stored_gate()["coders"]["a1"], "failed"))

    def test_a_denial_lists_the_failing_test_that_the_output_tail_cut_off(self):
        self.gate_set("""echo "FAIL: test_x (app.tests.T)"; seq 1 3000; exit 1""")

        hook = self.gate_hook()

        reason = json.loads(hook.stdout)["hookSpecificOutput"]["permissionDecisionReason"]
        self.assertTrue(reason.startswith("[coder-gate] "), reason)
        self.assertIn("Failing tests:\nFAIL: test_x (app.tests.T)", reason)

    def test_a_missing_tool_stamp_names_the_tool_and_stays_uncounted(self):
        command = "echo 'bash: no-such-runner-for-the-gate: command not found'; exit 127; pytest tests/test_one.py"
        self.gate_set(command)

        hook = self.gate_hook()

        coder = self.stored_gate()["coders"]["a1"]
        self.assertEqual("setup-fault", coder["result"])
        self.assertEqual(0, coder["denies"])
        message = json.loads(hook.stdout)["hookSpecificOutput"]["updatedInput"]["message"]
        self.assertIn(f"`{command}` (no-such-runner-for-the-gate not found on PATH)", message)

    def test_a_django_settings_error_under_pytest_is_a_setup_fault(self):
        commands = {
            "improperly configured": """echo "django.core.exceptions.ImproperlyConfigured: bad"; echo pytest; exit 1""",
            "settings not configured": """echo "INSTALLED_APPS, settings are not configured."; echo pytest; exit 2""",
            "apps not loaded": """echo "AppRegistryNotReady: Apps aren't loaded yet."; echo pytest; exit 2""",
        }
        for case, command in commands.items():
            with self.subTest(case=case):
                (self.repo / ".git/coder-gate.json").unlink(missing_ok=True)
                self.gate_set(command)

                hook = self.gate_hook()

                coder = self.stored_gate()["coders"]["a1"]
                self.assertEqual("setup-fault", coder["result"])
                self.assertEqual(0, coder["denies"])
                self.assertEqual([command], commands_with(coder, "setup-fault"))
                self.assertEqual("allow", json.loads(hook.stdout)["hookSpecificOutput"]["permissionDecision"])

    def test_a_django_settings_error_denies_when_the_coder_changed_a_settings_module_or_app_config(self):
        command = """echo "django.core.exceptions.ImproperlyConfigured: bad"; echo pytest; exit 1"""
        changed_paths = ("app/settings.py", "app/settings/base.py", "app/apps.py", "app/test_settings.py")
        for changed_path in changed_paths:
            with self.subTest(changed_path=changed_path):
                (self.repo / ".git/coder-gate.json").unlink(missing_ok=True)
                (self.repo / changed_path).parent.mkdir(parents=True, exist_ok=True)
                (self.repo / changed_path).write_text("DEBUG = True\n")
                self.gate_set(command)

                hook = self.gate_hook()

                self.assertEqual("deny", json.loads(hook.stdout)["hookSpecificOutput"]["permissionDecision"])
                self.assertEqual([command], commands_with(self.stored_gate()["coders"]["a1"], "failed"))
                (self.repo / changed_path).unlink()

    def test_a_django_settings_error_stays_a_setup_fault_when_the_coder_changed_other_files(self):
        command = """echo "django.core.exceptions.ImproperlyConfigured: bad"; echo pytest; exit 1"""
        (self.repo / "app").mkdir()
        (self.repo / "app/models.py").write_text("x = 1\n")
        self.gate_set(command)

        self.gate_hook()

        self.assertEqual("setup-fault", self.stored_gate()["coders"]["a1"]["result"])

    def test_a_settings_error_beside_a_failed_test_a_syntax_error_or_under_manage_py_test_still_denies(self):
        commands = {
            "failed test": """echo "ImproperlyConfigured: x"; echo pytest; echo "1 failed, 2 passed"; exit 1""",
            "syntax error": """echo pytest; echo "SyntaxError: bad"; echo "settings are not configured"; exit 2""",
            "manage.py test": """echo "ImproperlyConfigured: bad"; echo manage.py test; exit 1""",
        }
        for case, command in commands.items():
            with self.subTest(case=case):
                (self.repo / ".git/coder-gate.json").unlink(missing_ok=True)
                self.gate_set(command)

                hook = self.gate_hook()

                self.assertEqual("deny", json.loads(hook.stdout)["hookSpecificOutput"]["permissionDecision"])
                self.assertEqual([command], commands_with(self.stored_gate()["coders"]["a1"], "failed"))

    def test_a_manage_py_test_run_that_exits_0_after_running_no_test_is_a_setup_fault_not_a_pass(self):
        (self.repo / "manage.py").write_text('print("Ran 0 tests in 0.000s")\n')
        command = "python3 manage.py test app.tests"
        self.gate_set(command)

        hook = self.gate_hook()

        coder = self.stored_gate()["coders"]["a1"]
        self.assertEqual("setup-fault", coder["result"])
        self.assertEqual([command], commands_with(coder, "setup-fault"))
        self.assertEqual("allow", json.loads(hook.stdout)["hookSpecificOutput"]["permissionDecision"])

    def test_a_command_that_only_names_manage_py_test_and_prints_ran_0_tests_is_a_setup_fault(self):
        (self.repo / "manage.py").write_text('print("Ran 0 tests in 0.000s")\n')
        commands = {
            "echo": """echo manage.py test; echo "Ran 0 tests in 0.000s"; exit 0""",
            "no tests ran": """echo manage.py test; echo "no tests ran in 0.01s"; exit 0""",
            "bash -c wrapper": "bash -c 'python3 manage.py test app.tests'",
        }
        for name, command in commands.items():
            with self.subTest(name):
                self.gate_set(command)

                self.gate_hook()

                coder = self.stored_gate()["coders"]["a1"]
                self.assertEqual("setup-fault", coder["result"])
                self.assertEqual([command], commands_with(coder, "setup-fault"))

    def test_a_manage_py_test_run_that_ran_tests_passes(self):
        command = """echo manage.py test; echo "Ran 10 tests in 0.1s"; exit 0"""
        self.gate_set(command)

        self.gate_hook()

        self.assertEqual("pass", self.stored_gate()["coders"]["a1"]["result"])

    def test_a_real_failure_beside_a_setup_fault_denies_with_only_the_real_failure(self):
        self.gate_set("exit 127", "echo assertion-broke; exit 3")

        hook = self.gate_hook()

        coder = self.stored_gate()["coders"]["a1"]
        self.assertEqual("deny", coder["result"])
        self.assertEqual(["echo assertion-broke; exit 3"], commands_with(coder, "failed"))
        self.assertEqual(["exit 127"], commands_with(coder, "setup-fault"))
        reason = json.loads(hook.stdout)["hookSpecificOutput"]["permissionDecisionReason"]
        self.assertIn("assertion-broke", reason)
        self.assertNotIn("`exit 127`", reason)

    def test_a_missing_test_path_is_a_command_error_that_never_spends_a_deny(self):
        commands = {
            "pytest": """echo "ERROR: file or directory not found: backend/app/tests/test_x.py"; exit 4""",
            "python script": "python3 missing/manage.py test app.tests",
        }
        for case, command in commands.items():
            with self.subTest(case=case):
                (self.repo / ".git/coder-gate.json").unlink(missing_ok=True)
                self.gate_set(command)

                for _ in range(4):
                    hook = self.gate_hook()
                    self.assertEqual("allow", json.loads(hook.stdout)["hookSpecificOutput"]["permissionDecision"])

                coder = self.stored_gate()["coders"]["a1"]
                self.assertEqual("command-error", coder["result"])
                self.assertEqual(0, coder["denies"])
                self.assertEqual([], commands_with(coder, "failed"))
                self.assertEqual([command], commands_with(coder, "command-error"))
                message = json.loads(hook.stdout)["hookSpecificOutput"]["updatedInput"]["message"]
                self.assertIn("HAND-BACK GATE COMMAND ERROR", message)
                self.assertIn(f"`{command}`: ", message)
                self.assertIn("they are not among the failures and spent no denial", message)

    def test_a_missing_path_line_for_a_path_that_exists_still_denies(self):
        (self.repo / "tests").mkdir()
        (self.repo / "tests/test_x.py").write_text("")
        command = """echo "ERROR: file or directory not found: tests/test_x.py"; exit 4"""
        self.gate_set(command)

        hook = self.gate_hook()

        self.assertEqual("deny", json.loads(hook.stdout)["hookSpecificOutput"]["permissionDecision"])
        self.assertEqual([command], commands_with(self.stored_gate()["coders"]["a1"], "failed"))

    def test_a_real_failure_beside_a_command_error_denies_with_only_the_real_failure(self):
        missing = "python3 missing/manage.py test app.tests"
        self.gate_set(missing, "echo assertion-broke; exit 3")

        hook = self.gate_hook()

        coder = self.stored_gate()["coders"]["a1"]
        self.assertEqual("deny", coder["result"])
        self.assertEqual(["echo assertion-broke; exit 3"], commands_with(coder, "failed"))
        self.assertEqual([missing], commands_with(coder, "command-error"))
        self.assertNotIn(f"`{missing}`", json.loads(hook.stdout)["hookSpecificOutput"]["permissionDecisionReason"])

    def test_a_coder_stored_with_the_old_command_lists_keeps_its_counts_and_gets_the_commands_map(self):
        command = "echo ok"
        self.gate_set(command)
        gate = self.stored_gate()
        gate["coders"]["a1"] = {
            "runs": 2,
            "denies": 1,
            "failed": ["old"],
            "skipped": [],
            "timed_out": [],
            "setup_faults": ["old"],
            "command_errors": [],
            "result": "deny",
        }
        (self.repo / ".git/coder-gate.json").write_text(json.dumps(gate))

        self.gate_hook()

        coder = self.stored_gate()["coders"]["a1"]
        self.assertEqual({"runs": 3, "denies": 1, "result": "pass", "commands": {}}, coder)

    def test_a_gate_stored_before_variables_existed_still_runs(self):
        self.gate_set("true")
        gate = self.stored_gate()
        del gate["env"]
        (self.repo / ".git/coder-gate.json").write_text(json.dumps(gate))

        self.gate_hook()

        self.assertEqual("pass", self.stored_gate()["coders"]["a1"]["result"])

    def test_a_tracked_file_a_gate_command_deletes_is_back_after_the_hand_back(self):
        fixture = self.repo / "tests" / "fixture.json"
        fixture.parent.mkdir()
        fixture.write_text("{}\n")
        subprocess.run(["git", "add", "-A"], cwd=self.repo, check=True, env=self.env)
        subprocess.run(["git", "commit", "-qm", "fixture"], cwd=self.repo, check=True, env=self.env)
        self.gate_set("rm tests/fixture.json")

        done = self.gate_hook()

        self.assertEqual(0, done.returncode, done.stderr)
        self.assertEqual("{}\n", fixture.read_text())
        status = subprocess.run(
            ["git", "status", "--porcelain", "--untracked-files=no"],
            cwd=self.repo,
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertEqual("", status.stdout)
        self.assertIn("tests/fixture.json", done.stdout)


class ForkHandbackTests(unittest.TestCase):
    """The hand-back hook judges a /code fork on its own transcript: a coder dispatch with no review and no stop.md
    write after it is denied."""

    def setUp(self):
        temp_directory = tempfile.TemporaryDirectory()
        self.addCleanup(temp_directory.cleanup)
        self.root = pathlib.Path(temp_directory.name)
        self.home = self.root / "home"
        self.home.mkdir()
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.env = {**os.environ, **GIT_IDENTITY, "HOME": str(self.home), "CLAUDE_TOOLKIT_TELEMETRY": "0"}
        subprocess.run(["git", "init", "-q"], cwd=self.repo, check=True, env=self.env)
        self.transcript = self.root / "agent-f1.jsonl"

    def fork_hook(self, gate_script=GATE_SCRIPT):
        event = {
            "hook_event_name": "PreToolUse",
            "tool_name": "SubagentHandback",
            "agent_type": "code-fork",
            "agent_id": "f1",
            "agent_transcript_path": str(self.transcript),
            "session_id": "s1",
            "cwd": str(self.repo),
            "tool_input": {"message": "done"},
        }
        return subprocess.run(
            [sys.executable, "-B", str(gate_script), "hook"],
            cwd=self.repo,
            env=self.env,
            input=json.dumps(event),
            capture_output=True,
            text=True,
            check=False,
        )

    def test_code_fork_handback_with_no_review_is_denied(self):
        self.transcript.write_text(fork_transcript.FIXTURE.read_text())

        done = self.fork_hook()

        self.assertEqual(0, done.returncode, done.stderr)
        output = json.loads(done.stdout)["hookSpecificOutput"]
        self.assertEqual("deny", output["permissionDecision"])
        self.assertIn(fork_review.REASON, output["permissionDecisionReason"])
        for phrase in fork_transcript.REASON_PHRASES:
            self.assertIn(phrase, output["permissionDecisionReason"])

    def test_a_code_fork_that_ran_no_review_and_ticked_a_close_pass_is_denied_for_both_reasons(self):
        plan = self.repo / "docs" / "plans" / "p" / "spec.md"
        plan.parent.mkdir(parents=True)
        plan.write_text(
            "# Plan\n\n## Phase Status\n\n- [x] Phase 1: Close pass (risk: high)\n\n"
            "## Phase 1: Close pass\n\n### Success Criteria\n\n- [x] done\n"
        )
        tick = fork_transcript.tool_record(
            "Edit",
            {
                "file_path": str(plan),
                "old_string": "- [ ] Phase 1: Close pass",
                "new_string": "- [x] Phase 1: Close pass",
            },
        )
        self.transcript.write_text(fork_transcript.FIXTURE.read_text())
        coder = self.root / "agent-c1.jsonl"
        coder.write_text(fork_transcript.jsonl_text([tick]))
        coder.with_suffix(".meta.json").write_text(json.dumps({"agentType": "coder", "parentAgentId": "f1"}))

        done = self.fork_hook()

        self.assertEqual(0, done.returncode, done.stderr)
        output = json.loads(done.stdout)["hookSpecificOutput"]
        self.assertEqual("deny", output["permissionDecision"])
        self.assertIn(fork_review.REASON, output["permissionDecisionReason"])
        self.assertIn(f"ticked the close pass of {plan}", output["permissionDecisionReason"])

    def test_code_fork_handback_after_a_stop_md_write_passes(self):
        self.transcript.write_text(fork_transcript.fixture_text_with(*fork_transcript.stop_write_records()))

        done = self.fork_hook()

        self.assertEqual(0, done.returncode, done.stderr)
        self.assertEqual("", done.stdout)

    def test_code_fork_handback_never_reads_the_coder_gate_file(self):
        reviewed_text = fork_transcript.fixture_text_with(
            fork_transcript.bash_record(fork_transcript.REVIEW_START_COMMAND),
            fork_transcript.bash_record(fork_transcript.WAIT_REVIEW_COMMAND),
        )
        self.transcript.write_text(reviewed_text)
        gate_set = subprocess.run(
            [sys.executable, "-B", str(GATE_SCRIPT), "set", "exit 3"],
            cwd=self.repo,
            env=self.env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(0, gate_set.returncode, gate_set.stderr)

        done = self.fork_hook()

        self.assertEqual(0, done.returncode, done.stderr)
        self.assertEqual("", done.stdout)

    def test_a_crash_in_the_fork_review_blocks_the_handback(self):
        scripts = self.root / "scripts"
        shutil.copytree(
            GATE_SCRIPT.parent.parent / "lib", scripts / "lib", ignore=shutil.ignore_patterns("__pycache__")
        )
        (scripts / "code").mkdir()
        copied_gate = scripts / "code" / "coder_gate.py"
        shutil.copy(GATE_SCRIPT, copied_gate)
        (scripts / "lib" / "fork_review.py").write_text(
            "def missing_review_reason(hook):\n    raise RuntimeError('boom')\n"
        )
        self.transcript.write_text(fork_transcript.FIXTURE.read_text())

        done = self.fork_hook(copied_gate)

        self.assertEqual(2, done.returncode, done.stderr)
        self.assertIn("boom", done.stderr)

    def test_a_crash_in_the_close_pass_check_passes_the_handback_with_a_stderr_line(self):
        scripts = self.root / "scripts"
        shutil.copytree(
            GATE_SCRIPT.parent.parent / "lib", scripts / "lib", ignore=shutil.ignore_patterns("__pycache__")
        )
        (scripts / "code").mkdir()
        copied_gate = scripts / "code" / "coder_gate.py"
        shutil.copy(GATE_SCRIPT, copied_gate)
        (scripts / "lib" / "fork_close_pass.py").write_text(
            "def close_pass_reason(hook):\n    raise RuntimeError('boom')\n"
        )
        reviewed_text = fork_transcript.fixture_text_with(
            fork_transcript.bash_record(fork_transcript.REVIEW_START_COMMAND),
            fork_transcript.bash_record(fork_transcript.WAIT_REVIEW_COMMAND),
        )
        self.transcript.write_text(reviewed_text)

        done = self.fork_hook(copied_gate)

        self.assertEqual(0, done.returncode, done.stderr)
        self.assertEqual("", done.stdout)
        self.assertIn("fork_close_pass skipped: RuntimeError: boom", done.stderr)


if __name__ == "__main__":
    unittest.main()
