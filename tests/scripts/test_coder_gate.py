"""Tests for coder_gate.py: the variables a gate runs its commands with, the scope of a check command (whole suite,
targeted, unresolved), how a make target or docker call is resolved, and the refusal the bash hook gives."""
import contextlib
import importlib.util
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

HERE = pathlib.Path(__file__).resolve().parent
REAL_CLAUDE = pathlib.Path(os.environ.get("CODE_STEP_REAL_CLAUDE") or HERE.parent.parent / "claude" / ".claude")
GATE_SCRIPT = pathlib.Path(os.environ.get("HOOK_SCRIPTS_DIR") or REAL_CLAUDE / "scripts" / "code") / "coder_gate.py"
GIT_IDENTITY = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_COMMITTER_NAME": "t",
                "GIT_COMMITTER_EMAIL": "t@example.com"}
sys.path.insert(0, str(GATE_SCRIPT.parent.parent / "lib"))
import check_scope  # noqa: E402
import fix_fork_review  # noqa: E402
import fork_review  # noqa: E402
import fork_transcript  # noqa: E402
import script_utils  # noqa: E402
import toolkit_paths  # noqa: E402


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
        return subprocess.run([sys.executable, "-B", str(GATE_SCRIPT), "set", *arguments], cwd=self.repo, env=self.env,
                              capture_output=True, text=True)

    def gate_hook(self):
        event = {"agent_type": "coder", "agent_id": "a1", "cwd": str(self.repo),
                 "tool_input": {"message": "BEHAVIOR: done"}}
        return subprocess.run([sys.executable, "-B", str(GATE_SCRIPT), "hook"], cwd=self.repo, env=self.env,
                              input=json.dumps(event), capture_output=True, text=True)

    def stored_gate(self):
        return json.loads((self.repo / ".git/coder-gate.json").read_text())

    def test_the_hook_lets_a_coder_through_silently_when_no_gate_is_set(self):
        done = self.gate_hook()

        self.assertEqual(0, done.returncode)
        self.assertEqual("", done.stdout)
        self.assertEqual("", done.stderr)

    def test_set_stores_each_variable_with_its_value_unquoted(self):
        done = self.gate_set("--env", "A=1", "--env", 'B="two words"', "--env", "C='x y'", "--env", "D=",
                             "python3 -m pytest tests/test_one.py")

        self.assertEqual(0, done.returncode, done.stderr)
        self.assertEqual({"A": "1", "B": "two words", "C": "x y", "D": ""}, self.stored_gate()["env"])
        self.assertEqual(["python3 -m pytest tests/test_one.py"], self.stored_gate()["commands"])

    def test_help_after_any_verb_prints_usage_and_sets_no_gate(self):
        for arguments in (("set", "--help"), ("set", "-h"), ("set", "python3 -m pytest tests/test_one.py", "--help"),
                          ("--help",), ("summary", "-h")):
            with self.subTest(arguments=arguments):
                done = subprocess.run([sys.executable, "-B", str(GATE_SCRIPT), *arguments], cwd=self.repo,
                                      env=self.env, capture_output=True, text=True)

                self.assertEqual(0, done.returncode, done.stderr)
                self.assertIn("usage: coder_gate.py", done.stdout)
                self.assertFalse((self.repo / ".git/coder-gate.json").exists())

    def test_a_stored_command_that_ends_in_a_help_flag_is_not_read_as_help(self):
        done = self.gate_set("python3 -m pytest tests/test_one.py -h")

        self.assertEqual(0, done.returncode, done.stderr)
        self.assertEqual(["python3 -m pytest tests/test_one.py -h"],self.stored_gate()["commands"])
        self.assertNotIn("usage:", done.stdout)

    def test_set_refuses_a_word_that_is_not_a_variable_assignment(self):
        for word in ("not-an-assignment", "A=1 B=2", "=1", "A='unclosed"):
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
        return subprocess.run([sys.executable, "-B", str(GATE_SCRIPT), verb], cwd=self.repo, env=self.env,
                              capture_output=True, text=True)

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
        self.assertIn("flagged", done.stdout)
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
                done = subprocess.run([sys.executable, "-B", str(GATE_SCRIPT), "set", "make test"], cwd=folder,
                                      env=self.env, capture_output=True, text=True)

                self.assertNotEqual(0, done.returncode)
                self.assertIn("refused", done.stderr)
        self.assertFalse((self.repo / ".git/coder-gate.json").exists())

        accepted = self.gate_set("make test FILE=x")

        self.assertEqual(0, accepted.returncode, accepted.stderr)

    def test_set_names_the_target_and_recipe_command_the_bash_hook_names(self):
        (self.repo / "Makefile").write_text("test:\n\t@PYTHONPATH=. pytest\n")
        event = {"agent_type": "coder", "cwd": str(self.repo), "tool_input": {"command": "make test"}}

        refused = self.gate_set("python3 -m pytest tests/a.py", "make test", "ruff check src/a.py")
        hook = subprocess.run([sys.executable, "-B", str(GATE_SCRIPT), "bash-hook"], input=json.dumps(event),
                              env=self.env, capture_output=True, text=True)

        recipe_line = "`make test` runs `PYTHONPATH=. pytest` in target `test`."
        hook_reason = json.loads(hook.stdout)["hookSpecificOutput"]["permissionDecisionReason"]
        self.assertIn(recipe_line, hook_reason)
        self.assertIn(f"  make test\n    {recipe_line}\n", refused.stderr)
        self.assertNotIn("tests/a.py", refused.stderr)
        self.assertNotIn("src/a.py", refused.stderr)

    def test_set_refuses_a_make_command_from_a_repository_with_no_work_tree(self):
        bare_repo = self.repo.parent / "bare.git"
        subprocess.run(["git", "init", "-q", "--bare", str(bare_repo)], check=True, env=self.env)

        done = subprocess.run([sys.executable, "-B", str(GATE_SCRIPT), "set", "make test"], cwd=bare_repo,
                              env=self.env, capture_output=True, text=True)

        self.assertNotEqual(0, done.returncode)
        self.assertIn("must run inside a git work tree", done.stderr)
        self.assertNotIn("Traceback", done.stderr)

    def gate_hook_with_timeout(self, timeout_seconds):
        # Runs the hook in this process, so the timeout constant can be set; returns what the hook printed.
        gate = load_gate_module()
        gate.COMMAND_TIMEOUT_SECONDS = timeout_seconds
        event = {"agent_type": "coder", "agent_id": "a1", "cwd": str(self.repo),
                 "tool_input": {"message": "BEHAVIOR: done"}}
        printed = io.TextIOWrapper(io.BytesIO(), encoding="utf-8")
        with mock.patch.dict(os.environ, self.env), mock.patch.object(sys, "stdin", io.StringIO(json.dumps(event))), \
                contextlib.redirect_stdout(printed):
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
        cleared = subprocess.run([sys.executable, "-B", str(GATE_SCRIPT), "clear"], cwd=self.repo, env=self.env,
                                 capture_output=True, text=True)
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
        event = {"agent_type": "coder", "agent_id": "a1", "cwd": str(self.repo),
                 "tool_input": {"message": "BEHAVIOR: done"}}
        printed = io.TextIOWrapper(io.BytesIO(), encoding="utf-8")
        with mock.patch.dict(os.environ, self.env), mock.patch.object(sys, "stdin", io.StringIO(json.dumps(event))), \
                contextlib.redirect_stdout(printed):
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
        cleared = subprocess.run([sys.executable, "-B", str(GATE_SCRIPT), "clear"], cwd=self.repo, env=self.env,
                                 capture_output=True, text=True)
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
        timeouts = [handler["timeout"]
                    for group in settings["hooks"]["PreToolUse"] if group.get("matcher") == "SubagentHandback"
                    for handler in group["hooks"] if "coder_gate.py hook" in handler.get("command", "")]

        self.assertEqual([gate.HOOK_TIMEOUT_SECONDS], timeouts)
        self.assertGreaterEqual(gate.HOOK_TIMEOUT_SECONDS - gate.GATE_BUDGET_SECONDS, 600)

    def test_a_gate_cleared_during_the_lock_wait_lets_the_hand_back_through(self):
        gate = load_gate_module()
        self.gate_set("echo first")
        event = {"agent_type": "coder", "agent_id": "a1", "cwd": str(self.repo),
                 "tool_input": {"message": "BEHAVIOR: done"}}
        gate_file = self.repo / ".git/coder-gate.json"

        def clear_while_waiting(lock_file, operation):
            gate_file.unlink()

        printed = io.StringIO()
        with mock.patch.dict(os.environ, self.env), \
                mock.patch.object(gate.fcntl, "flock", side_effect=clear_while_waiting), \
                mock.patch.object(sys, "stdin", io.StringIO(json.dumps(event))), \
                contextlib.redirect_stdout(printed):
            gate.run_hook()

        self.assertEqual("", printed.getvalue())
        self.assertFalse(gate_file.exists())

    def test_a_gate_set_again_during_the_lock_wait_lets_the_hand_back_through(self):
        gate = load_gate_module()
        event = {"agent_type": "coder", "agent_id": "a1", "cwd": str(self.repo),
                 "tool_input": {"message": "BEHAVIOR: done"}}
        gate_file = self.repo / ".git/coder-gate.json"

        self.gate_set("echo first")

        def set_again_while_waiting(lock_file, operation):
            rewritten = json.loads(gate_file.read_text())
            rewritten["setAt"] = time.time() + 5
            gate_file.write_text(json.dumps(rewritten))

        printed = io.StringIO()
        with mock.patch.dict(os.environ, self.env), \
                mock.patch.object(gate.fcntl, "flock", side_effect=set_again_while_waiting), \
                mock.patch.object(sys, "stdin", io.StringIO(json.dumps(event))), \
                contextlib.redirect_stdout(printed):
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
        command = ("echo 'bash: no-such-runner-for-the-gate: command not found'; exit 127; "
                   "pytest tests/test_one.py")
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

    def test_a_setup_fault_beside_a_command_error_gets_the_same_outcome_from_the_scoped_run_and_the_hook(self):
        setup_fault = "exit 127"
        command_error = "python3 missing/manage.py test app.tests"
        log_path = self.repo / "scoped-tests.log"
        self.gate_set(setup_fault, command_error)

        self.gate_hook()
        scoped_result = load_gate_module().scoped_run(str(self.repo), [setup_fault, command_error], (),
                                                      log_path).result

        hook_outcome = self.stored_gate()["coders"]["a1"]["result"]
        scoped_outcome = scoped_result.split(":")[0].replace(" ", "-")
        self.assertEqual("command-error", hook_outcome)
        self.assertEqual(hook_outcome, scoped_outcome, scoped_result)

    def test_a_coder_stored_with_the_old_command_lists_keeps_its_counts_and_gets_the_commands_map(self):
        command = "echo ok"
        self.gate_set(command)
        gate = self.stored_gate()
        gate["coders"]["a1"] = {"runs": 2, "denies": 1, "failed": ["old"], "skipped": [], "timed_out": [],
                                "setup_faults": ["old"], "command_errors": [], "result": "deny"}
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


class RunCommandsTests(unittest.TestCase):
    def setUp(self):
        temp_directory = tempfile.TemporaryDirectory()
        self.addCleanup(temp_directory.cleanup)
        self.repo = pathlib.Path(temp_directory.name)
        self.gate = load_gate_module()

    def run_gate_commands(self, *commands, env=None, collect_summaries=False):
        gate = {"repoRoot": str(self.repo), "commands": list(commands), "env": env or {}}
        return self.gate.run_commands(gate, collect_summaries=collect_summaries)

    def started_command(self, cap_available):
        started = []

        def fake_run_process(command, _repo_root, env=None, timeout=None):
            started.append(command)
            return (0, "", "")

        with mock.patch.object(self.gate.memory_cap_scope, "cap_available", return_value=cap_available), \
                mock.patch.object(self.gate.script_utils, "run_process", side_effect=fake_run_process):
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
        script = (f'echo x >> "{counter}"; if [ "$(wc -l < "{counter}")" -le {collisions} ]; '
                  f"then echo '{self.COLLISION_TEXT}'; exit 1; fi; echo '2 passed in 0.1s'")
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
        fault, = sorted_failures.setup_faults
        self.assertIn("test database collision", self.gate.setup_fault_note(fault))
        self.assertIn("gate-env.json", self.gate.setup_fault_note(fault))

    def test_a_collided_run_that_exits_zero_gets_no_wait_and_no_retry(self):
        script = f'echo x >> "{self.repo / "runs"}"; echo \'{self.COLLISION_TEXT}\'; echo \'2 passed in 0.1s\''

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
        with mock.patch.object(self.gate.collision_retry, "wait_out_collision"), \
                mock.patch.object(self.gate.script_utils, "run_process", side_effect=fake_run_process):
            run = self.gate.run_commands(gate, budget)

        self.assertEqual(2, len(timeouts))
        timed_out_command, = run.timed_out
        self.assertEqual(timeouts[1], timed_out_command[2])

    def test_an_ordinary_failure_is_not_retried(self):
        with mock.patch.object(self.gate.collision_retry, "wait_out_collision") as wait:
            run = self.run_gate_commands("echo 'FAIL: test_x (a.T)'; exit 1")

        wait.assert_not_called()
        self.assertEqual(1, len(run.failures))

    def test_a_failing_command_reports_its_exit_code_and_both_streams(self):
        failures, skipped, _, _, _ = self.run_gate_commands("echo to-stdout; echo to-stderr >&2; exit 3")

        self.assertEqual([], skipped)
        (_command, outcome, output), = failures
        self.assertEqual("exit 3", outcome)
        self.assertIn("to-stdout", output)
        self.assertIn("to-stderr", output)

    def test_the_gate_variables_reach_the_command(self):
        failures, _, _, _, _ = self.run_gate_commands('test "$GATE_PROBE" = set', env={"GATE_PROBE": "set"})

        self.assertEqual([], failures)

    def test_a_run_collects_no_runner_summaries_unless_the_caller_asks(self):
        run = self.run_gate_commands('echo "2 passed in 0.1s"')

        self.assertEqual([], run.summaries)

    def test_a_command_that_ran_to_its_end_records_its_runner_summary_and_no_other_command_does(self):
        finished = 'echo "2 passed in 0.1s"'
        timed_out = "sleep 30"
        skipped = "echo {files}"

        with mock.patch.object(self.gate, "COMMAND_TIMEOUT_SECONDS", 1):
            run = self.run_gate_commands(finished, timed_out, skipped, collect_summaries=True)

        self.assertEqual([(finished, ["2 passed in 0.1s"])], run.summaries)
        self.assertEqual([timed_out], [command for command, _output, _timeout in run.timed_out])
        self.assertEqual([skipped], run.skipped)

    def test_a_timeout_kills_a_child_that_holds_the_pipes_open(self):
        marker = self.repo / "survived"
        self.gate.COMMAND_TIMEOUT_SECONDS = 1
        started = time.monotonic()

        command = f"echo before; (sleep 3; touch {marker}) & wait"

        failures, _, timed_out, _, _ = self.run_gate_commands(command)

        self.assertLess(time.monotonic() - started, 3)
        self.assertEqual([], failures)
        (timed_out_command, output, command_timeout), = timed_out
        self.assertEqual(command, timed_out_command)
        self.assertEqual(1, command_timeout)
        self.assertIn("before", output)
        time.sleep(3)
        self.assertFalse(marker.exists())

    def test_a_timed_out_scoped_test_names_the_log_that_keeps_its_output(self):
        log_path = self.repo / "scoped-tests.log"
        command = "echo partial-marker && sleep 30"

        with mock.patch.object(self.gate, "COMMAND_TIMEOUT_SECONDS", 1):
            run = self.gate.scoped_run(str(self.repo), [command], (), log_path)

        self.assertEqual(f"not run (timeout): {command}; full output: {log_path}", run.result)
        self.assertEqual([], run.tails)
        log_text = log_path.read_text()
        self.assertIn(f"$ {command}\ntimeout\n", log_text)
        self.assertIn("partial-marker", log_text)

    def test_a_scoped_run_with_no_budget_left_names_the_commands_that_never_started(self):
        log_path = self.repo / "scoped-tests.log"
        marker = self.repo / "ran.txt"
        command = f"echo ran > {marker}"

        run = self.gate.scoped_run(str(self.repo), [command], (), log_path, 0)

        self.assertEqual(f"not run (time budget used up): {command}", run.result)
        self.assertEqual([], run.tails)
        self.assertFalse(marker.exists())

    def test_a_scoped_run_with_one_command_timed_out_and_another_never_started_names_both(self):
        log_path = self.repo / "scoped-tests.log"
        partial = self.gate.CommandRun([], [], [("slow", "partial", 30)], ["later"], [])

        with mock.patch.object(self.gate, "run_commands", return_value=partial):
            run = self.gate.scoped_run(str(self.repo), ["slow", "later"], (), log_path, 100)

        self.assertTrue(run.result.startswith("not run (timeout): slow"), run.result)
        self.assertIn("not run (time budget used up): later", run.result)
        self.assertEqual([], run.unnamed_lines)
        self.assertTrue(run.gave_no_result)

    def test_a_scoped_run_where_the_second_command_cannot_start_names_only_that_command(self):
        log_path = self.repo / "scoped-tests.log"
        ran = ("echo one", ["1 passed"])
        partial = self.gate.CommandRun([], [], [], ["echo two"], [ran])

        with mock.patch.object(self.gate, "run_commands", return_value=partial):
            run = self.gate.scoped_run(str(self.repo), ["echo one", "echo two"], (), log_path, 100)

        self.assertEqual("not run (time budget used up): echo two", run.result)
        self.assertEqual([ran], run.summaries)
        self.assertEqual([], run.unnamed_lines)
        self.assertTrue(run.gave_no_result)

    def test_a_setup_fault_from_a_missing_tool_names_the_tool_in_the_scoped_lines(self):
        failure = self.gate.GateFailure("env", "exit 127", "bash: pipenv: command not found")

        run = self.scoped_run_of([failure], [], [], ["env"])

        self.assertIn("env (pipenv not found on PATH)", run.result)

    def test_a_scoped_failure_lists_a_missing_tool_setup_fault_with_the_tool(self):
        failures = [self.gate.GateFailure("real", "exit 1", "FAILED tests/test_a.py::test_x - assert 0"),
                    self.gate.GateFailure("env", "exit 127", "bash: pipenv: command not found")]

        run = self.scoped_run_of(failures, [], [], ["real", "env"])

        self.assertEqual(["setup fault: env (pipenv not found on PATH)"], run.unnamed_lines)

    def test_a_scoped_run_lists_a_timed_out_command_as_unrun_even_when_a_command_error_hides_it(self):
        log_path = self.repo / "scoped-tests.log"
        error_output = "ERROR: file or directory not found: missing/test_x.py"
        partial = self.gate.CommandRun([self.gate.GateFailure("bad", "exit 4", error_output)], [],
                                       [("slow", "partial", 30)], [], [])

        with mock.patch.object(self.gate, "run_commands", return_value=partial):
            run = self.gate.scoped_run(str(self.repo), ["bad", "slow"], (), log_path)

        self.assertTrue(run.result.startswith("command error:"), run.result)
        self.assertEqual(["not run: slow"], run.unnamed_lines)  # command error result leaves the timeout unnamed
        self.assertTrue(run.gave_no_result)

    def scoped_run_of(self, failures, timed_out, not_started, commands):
        log_path = self.repo / "scoped-tests.log"
        partial = self.gate.CommandRun(failures, [], timed_out, not_started, [])
        with mock.patch.object(self.gate, "run_commands", return_value=partial):
            return self.gate.scoped_run(str(self.repo), commands, (), log_path, 100)

    def test_a_failed_run_lists_the_unrun_command_error_and_setup_fault_commands_its_result_leaves_out(self):
        failures = [self.gate.GateFailure("real", "exit 1", "FAILED tests/test_a.py::test_x - assert 0"),
                    self.gate.GateFailure("bad", "exit 4", "ERROR: file or directory not found: missing/test_x.py"),
                    self.gate.GateFailure("env", "exit 2", "ModuleNotFoundError: No module named 'sqlalchemy'")]

        run = self.scoped_run_of(failures, [], ["later"], ["real", "bad", "env", "later"])

        self.assertTrue(run.result.startswith("failed:"), run.result)
        self.assertEqual(["not run: later", "command error: bad", "setup fault: env"], run.unnamed_lines)
        self.assertTrue(run.gave_no_result)

    def test_a_command_error_run_lists_only_its_setup_fault_command(self):
        failures = [self.gate.GateFailure("bad", "exit 4", "ERROR: file or directory not found: missing/test_x.py"),
                    self.gate.GateFailure("env", "exit 2", "ModuleNotFoundError: No module named 'sqlalchemy'")]

        run = self.scoped_run_of(failures, [], [], ["bad", "env"])

        self.assertTrue(run.result.startswith("command error:"), run.result)
        self.assertEqual(["setup fault: env"], run.unnamed_lines)
        self.assertTrue(run.gave_no_result)

    def test_a_timed_out_run_with_a_never_started_command_has_no_unnamed_lines(self):
        run = self.scoped_run_of([], [("slow", "partial", 30)], ["later"], ["slow", "later"])

        self.assertTrue(run.result.startswith("not run (timeout):"), run.result)
        self.assertEqual([], run.unnamed_lines)
        self.assertTrue(run.gave_no_result)

    def test_a_setup_fault_run_with_an_unrun_command_names_each_no_result_command_once(self):
        failure = self.gate.GateFailure("env", "exit 2", "ModuleNotFoundError: No module named 'sqlalchemy'")
        cases = [
            ("timeout with a never-started command", [], [("slow", "partial", 30)], ["later"],
             ["slow", "later"], ["slow", "later"]),
            ("command error with a setup fault",
             [self.gate.GateFailure("bad", "exit 4", "ERROR: file or directory not found: missing/test_x.py"),
              failure], [], [], ["bad", "env"], ["bad", "env"]),
            ("setup fault with a never-started command", [failure], [], ["later"], ["env", "later"],
             ["env", "later"]),
        ]
        for message, failures, timed_out, not_started, commands, no_result_commands in cases:
            with self.subTest(message):
                run = self.scoped_run_of(failures, timed_out, not_started, commands)

                shown = run.result + "\n" + "\n".join(run.unnamed_lines)
                for command in no_result_commands:
                    self.assertEqual(1, shown.count(command), f"{message}: {command} in {shown!r}")

    def test_a_scoped_run_ran_nothing_only_when_every_command_was_skipped(self):
        log_path = self.repo / "scoped-tests.log"
        cases = [
            ("every command waits on a changed file", ["echo {files}", "echo {tests}"], True),
            ("one command runs", ["echo {files}", "echo ran"], False),
        ]
        for message, commands, expected in cases:
            with self.subTest(message):
                run = self.gate.scoped_run(str(self.repo), commands, (), log_path)

                self.assertEqual(expected, run.ran_nothing, message)

    def test_a_scoped_test_that_names_a_missing_path_is_a_command_error_with_the_log(self):
        log_path = self.repo / "scoped-tests.log"
        message = "ERROR: file or directory not found: missing/test_x.py"
        command = f'echo "{message}"; exit 1'

        run = self.gate.scoped_run(str(self.repo), [command], (), log_path)

        self.assertEqual(f"command error: {command} ({message}); full output: {log_path}", run.result)
        self.assertEqual([], run.tails)
        self.assertIn(message, log_path.read_text())


def load_gate_module():
    spec = importlib.util.spec_from_file_location("coder_gate_under_test", GATE_SCRIPT)
    gate_module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gate_module)
    return gate_module


class FixForkHandbackTests(unittest.TestCase):
    """PreToolUse SubagentHandback of a /fix code-fork: the hook reads the call's own message."""

    AGENT_ID = "a2e579eef90fbd9e9"
    REFUSED_LAUNCH = f'{fork_transcript.LAUNCH_COMMAND} --aikido "app.py:3=111"'
    NO_REVIEW_LINE = f"{fix_fork_review.NO_REVIEW_PREFIX} every finding was left out"
    NO_REPLY_LINE = f"{fix_fork_review.NO_REPLY_PREFIX} 111"

    def setUp(self):
        temp_directory = tempfile.TemporaryDirectory()
        self.addCleanup(temp_directory.cleanup)
        self.root = pathlib.Path(temp_directory.name)
        self.home = self.root / "home"
        self.home.mkdir()
        self.transcript = self.root / f"agent-{self.AGENT_ID}.jsonl"
        self.env = {**os.environ, "HOME": str(self.home), "CLAUDE_TOOLKIT_TELEMETRY": "0"}

    def write_records(self, *records):
        self.transcript.write_text(fork_transcript.jsonl_text(records))

    def hand_back(self, message):
        event = {"hook_event_name": "PreToolUse", "tool_name": "SubagentHandback", "agent_type": "code-fork",
                 "agent_id": self.AGENT_ID, "agent_transcript_path": str(self.transcript), "cwd": str(self.root),
                 "tool_input": {"message": message}}
        done = subprocess.run([sys.executable, "-B", str(GATE_SCRIPT), "hook"], cwd=self.root, env=self.env,
                              input=json.dumps(event), capture_output=True, text=True)
        self.assertEqual(0, done.returncode, done.stderr)
        return done.stdout

    def denial_reason(self, message):
        output = json.loads(self.hand_back(message))["hookSpecificOutput"]
        self.assertEqual("deny", output["permissionDecision"])
        return output["permissionDecisionReason"]

    def write_refused_launch_fork(self):
        self.write_records(fork_transcript.skill_record("fix"),
                           fork_transcript.bash_record(self.REFUSED_LAUNCH, "l1"),
                           fork_transcript.tool_result_record("l1", is_error=True), fork_transcript.coder_record())

    def test_a_fix_fork_with_a_coder_and_no_launch_is_denied(self):
        self.write_records(fork_transcript.skill_record("fix"), fork_transcript.coder_record())

        self.assertIn(fix_fork_review.NO_LAUNCH_REASON, self.denial_reason("BEHAVIOR: done"))

    def test_a_fix_fork_with_a_refused_launch_and_both_marker_lines_is_not_denied(self):
        self.write_refused_launch_fork()

        self.assertEqual("", self.hand_back(f"{self.NO_REVIEW_LINE}\n{self.NO_REPLY_LINE}"))

    def test_a_fix_fork_with_a_refused_launch_and_no_reply_line_is_denied_naming_the_comment(self):
        self.write_refused_launch_fork()

        reason = self.denial_reason(self.NO_REVIEW_LINE)

        self.assertIn("missing: 111", reason)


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
        return subprocess.run([sys.executable, "-B", str(GATE_SCRIPT), *arguments], cwd=repo, env=env,
                              capture_output=True, text=True)

    def gate_hook(self, event_cwd, session_id=SESSION):
        event = {"agent_type": "coder", "agent_id": "a1", "cwd": str(event_cwd), "session_id": session_id,
                 "tool_input": {"message": "BEHAVIOR: done"}}
        return subprocess.run([sys.executable, "-B", str(GATE_SCRIPT), "hook"], cwd=event_cwd, env=self.env,
                              input=json.dumps(event), capture_output=True, text=True)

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
        cases = [("corrupt json", "{not json", "unreadable session pointer"),
                 ("no gateFile", "{}", "has no gateFile"),
                 ("not an object", "[]", "not a JSON object")]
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
        self.assertEqual([str((self.repo_b / ".git/coder-gate.json").resolve())],
                         [str(pathlib.Path(gate_file).resolve()) for gate_file in remaining])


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
        subprocess.run(["git", "-C", str(main_checkout), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q",
                        "--allow-empty", "-m", "base"], check=True)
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
        gate = {"repoRoot": str(self.linked), "commands": ['test "$PYENV_VERSION" = 9.9'],
                "env": {"PYENV_VERSION": "9.9"}}

        run = self.gate.run_commands(gate)

        self.assertEqual([], run.failures)

    def test_the_scoped_run_and_the_stale_prose_check_run_with_the_check_env(self):
        log_path = self.linked / "scoped.log"

        scoped = self.gate.scoped_run(str(self.linked), ["pinned-gate-tool"], (), log_path)
        hit = self.gate.run_hit_check(str(self.linked), ["pinned-gate-tool"], (), log_path)

        self.assertEqual("passed", scoped.result)
        self.assertEqual("passed", hit.result)


class CommandCheckScopeTests(unittest.TestCase):
    def setUp(self):
        temp_directory = tempfile.TemporaryDirectory()
        self.addCleanup(temp_directory.cleanup)
        self.project = pathlib.Path(temp_directory.name)
        self.gate = load_gate_module()

    def write_makefile(self, text, folder="", name="Makefile"):
        makefile_folder = self.project / folder
        makefile_folder.mkdir(parents=True, exist_ok=True)
        (makefile_folder / name).write_text(text)

    def scope(self, command):
        return check_scope.command_check_scope(command, self.project)

    def test_an_npm_prefix_exec_step_scopes_against_the_callers_folder(self):
        scanned_cwds = {}

        def record_cwd(simple_command, scan, assigned_names):
            scanned_cwds[simple_command.written_command] = simple_command.cwd

        with mock.patch.object(check_scope, "scan_words", record_cwd):
            check_scope.scan_command("npm --prefix pkg exec -- vitest run x", self.project, check_scope.CheckScan())
            check_scope.scan_command("pnpm -C pkg exec vitest run x", self.project, check_scope.CheckScan())

        self.assertEqual(self.project, scanned_cwds["npm --prefix pkg exec -- vitest run x"])
        self.assertEqual(self.project / "pkg", scanned_cwds["pnpm -C pkg exec vitest run x"])

    def test_a_directory_only_test_path_is_whole_only_when_it_is_the_repos_test_root(self):
        (self.project / "tests/unit").mkdir(parents=True)
        (self.project / "spec").mkdir()
        (self.project / "src/tests").mkdir(parents=True)
        cases = {
            "pytest tests/": "whole",
            "pytest tests": "whole",
            "pytest ./tests": "whole",
            "python -m pytest -q tests/": "whole",
            "pytest tests/unit": "targeted",
            "pytest tests/unit/": "targeted",
            "pytest tests/test_x.py": "targeted",
            "pytest src/tests": "targeted",
            "pytest spec": "targeted",
            "pytest tests/ --ignore=tests/slow": "targeted",
            "pytest tests/ -k slow": "targeted",
            "pytest tests/ tests/unit": "targeted",
        }
        for command, expected in cases.items():
            with self.subTest(command=command):
                self.assertEqual(expected, self.scope(command))

    def test_a_selection_flag_with_its_value_attached_and_a_rerun_flag_are_a_scope(self):
        cases = {
            "pytest -kfoo": "targeted",
            "uv run pytest -kfoo": "targeted",
            "pytest -mslow": "targeted",
            "npm test -- --testNamePattern=foo": "targeted",
            "npx jest --testPathPattern=src": "targeted",
            "pytest --lf": "targeted",
            "pytest --last-failed": "targeted",
            "pytest --sw": "targeted",
            "pytest --collect-only": "targeted",
            "pytest -q": "whole",
            "python -m unittest tests.test_a": "targeted",
            "python -m unittest -v tests.test_a": "targeted",
            "python -m unittest": "none",
            "python -m unittest discover": "none",
            "python -m unittest -v discover -s tests": "none",
            "python -m unittest -kfoo": "targeted",
            "python -m unittest discover -k foo": "targeted",
            "python -m unittest discover -s tests -p test_a*.py": "targeted",
            "python -m unittest discover tests test_a.py": "targeted",
            "python -m unittest discover tests": "none",
            "npx vitest run --test-name-pattern=foo": "targeted",
            "bun test --test-name-pattern=foo": "targeted",
        }
        for command, expected in cases.items():
            with self.subTest(command=command):
                self.assertEqual(expected, self.scope(command))

    def test_a_test_root_folder_is_a_path_for_a_javascript_test_run(self):
        (self.project / "tests").mkdir()

        for command in ("npx jest tests", "vitest tests", "npm test tests", "bun test tests"):
            with self.subTest(command):
                self.assertEqual("targeted", self.scope(command))

    def test_a_directory_only_test_path_is_whole_only_when_the_paths_cover_every_test_root(self):
        (self.project / "spec").mkdir()
        (self.project / "integration").mkdir()
        (self.project / "pytest.ini").write_text("[pytest]\ntestpaths = spec integration\n")
        cases = {
            "pytest spec": "targeted",
            "pytest integration/": "targeted",
            "pytest spec integration": "whole",
            "pytest integration ./spec/": "whole",
            "pytest spec integration -k slow": "targeted",
        }
        for command, expected in cases.items():
            with self.subTest(command=command):
                self.assertEqual(expected, self.scope(command))

    def test_a_flagged_command_is_scanned_in_its_flag_folder_with_the_bare_words(self):
        scanned = []
        scan = check_scope.CheckScan()
        with mock.patch.object(check_scope, "scan_words", side_effect=lambda command, *_: scanned.append(command)):
            check_scope.scan_command("pnpm -C pkg exec vitest run a.test.ts", str(self.project), scan)
            check_scope.scan_command("cd pkg && pnpm exec vitest run a.test.ts", str(self.project), scan)

        flagged, changed_directory = scanned
        self.assertEqual(self.project / "pkg", pathlib.Path(flagged.cwd))
        self.assertEqual(["pnpm", "exec", "vitest", "run", "a.test.ts"], flagged.words)
        self.assertEqual(changed_directory.words, flagged.words)
        self.assertEqual(pathlib.Path(changed_directory.cwd), pathlib.Path(flagged.cwd))

    def test_a_flagged_command_naming_every_test_root_of_its_flag_folder_reads_as_whole(self):
        package = self.project / "pkg"
        (package / "spec").mkdir(parents=True)
        (package / "integration").mkdir()
        (package / "pytest.ini").write_text("[pytest]\ntestpaths = spec integration\n")
        # Only a pytest run reads test roots, and no folder-flag package manager runs pytest, so the scope is read at
        # the scan: the flagged form hands the scope reader the same folder and words as the `cd` form, and
        # that folder holds the test roots the words name.
        scanned = []
        for path_words in ("spec integration", "spec"):
            scanned.clear()
            scan = check_scope.CheckScan()
            with mock.patch.object(check_scope, "scan_words",
                                   side_effect=lambda command, *_: scanned.append(command)):
                check_scope.scan_command(f"pnpm -C pkg exec pytest {path_words}", str(self.project), scan)
                check_scope.scan_command(f"cd pkg && pnpm exec pytest {path_words}", str(self.project), scan)

            flagged, changed_directory = scanned
            self.assertEqual(changed_directory.words, flagged.words, path_words)
            self.assertEqual(pathlib.Path(changed_directory.cwd), pathlib.Path(flagged.cwd), path_words)
            self.assertEqual({"spec", "integration"}, check_scope.test_root_directories(flagged.cwd), path_words)
            self.assertEqual(check_scope.direct_check_scope(changed_directory.words, changed_directory.cwd),
                             check_scope.direct_check_scope(flagged.words, flagged.cwd), path_words)

    def test_a_tests_folder_beside_the_testpaths_is_not_a_test_root(self):
        (self.project / "tests").mkdir()
        (self.project / "spec").mkdir()
        (self.project / "pytest.ini").write_text("[pytest]\ntestpaths = spec\n")
        cases = {
            "pytest spec": "whole",
            "pytest tests": "targeted",
            "pytest spec tests": "targeted",
        }
        for command, expected in cases.items():
            with self.subTest(command=command):
                self.assertEqual(expected, self.scope(command))

    def test_testpaths_globs_name_the_test_root_folders_they_match(self):
        (self.project / "tests/unit").mkdir(parents=True)
        (self.project / "tests/slow").mkdir()
        (self.project / "pkg_a/tests").mkdir(parents=True)
        (self.project / "pkg_b/tests").mkdir(parents=True)
        configs = {
            "tests/*": {"pytest tests/unit tests/slow": "whole", "pytest tests/unit": "targeted",
                        "pytest tests": "targeted"},
            "pkg_*/tests": {"pytest pkg_a/tests pkg_b/tests": "whole", "pytest pkg_a/tests": "targeted"},
        }
        for testpaths, cases in configs.items():
            (self.project / "pytest.ini").write_text(f"[pytest]\ntestpaths = {testpaths}\n")
            for command, expected in cases.items():
                with self.subTest(testpaths=testpaths, command=command):
                    self.assertEqual(expected, self.scope(command))

    def test_testpaths_naming_a_file_keep_the_file_as_a_test_root(self):
        (self.project / "tests").mkdir()
        (self.project / "test_smoke.py").write_text("")
        (self.project / "pytest.ini").write_text("[pytest]\ntestpaths = tests test_smoke.py\n")
        cases = {"pytest tests": "targeted", "pytest tests test_smoke.py": "whole"}
        for command, expected in cases.items():
            with self.subTest(command=command):
                self.assertEqual(expected, self.scope(command))

    def test_a_directory_only_test_path_with_no_tests_folder_is_targeted(self):
        self.assertEqual("targeted", self.scope("pytest tests/"))

    def test_the_pytest_testpaths_of_the_repo_are_a_test_root(self):
        (self.project / "spec").mkdir()
        configs = {
            "pytest.ini": "[pytest]\ntestpaths = spec\n",
            "tox.ini": "[pytest]\ntestpaths =\n    spec\n",
            "setup.cfg": "[tool:pytest]\ntestpaths = spec\n",
            "pyproject.toml": "[tool.pytest.ini_options]\ntestpaths = ['spec']\n",
        }
        for name, text in configs.items():
            with self.subTest(name):
                config_file = self.project / name
                config_file.write_text(text)
                try:
                    self.assertEqual("whole", self.scope("pytest spec"))
                    self.assertEqual("whole", self.scope("pytest spec/"))
                finally:
                    config_file.unlink()

    def test_a_test_root_folder_is_a_path_for_a_lint_run(self):
        (self.project / "tests").mkdir()

        for command in ("ruff check tests", "eslint tests", "npm run lint tests"):
            with self.subTest(command):
                self.assertEqual("targeted", self.scope(command))

    def test_a_pyproject_testpaths_string_is_a_test_root(self):
        (self.project / "spec").mkdir()
        (self.project / "pyproject.toml").write_text("[tool.pytest.ini_options]\ntestpaths = 'spec'\n")

        self.assertEqual("whole", self.scope("pytest spec"))

    def test_a_pyproject_that_cannot_be_read_names_no_testpaths(self):
        (self.project / "spec").mkdir()
        (self.project / "pyproject.toml").write_text("[tool.pytest.ini_options\n")

        self.assertEqual("targeted", self.scope("pytest spec"))

    def test_a_direct_command_is_judged_whole_targeted_or_none(self):
        cases = {
            "pytest": "whole",
            "npm run build": "whole",
            "FOO=1 pytest .": "whole",
            "pytest tests/test_x.py": "targeted",
            "jest --onlyChanged": "targeted",
            "git status": "none",
            "pytest 'unclosed": "unresolved",
            "poetry run pytest": "whole",
            "pipenv run pytest": "whole",
            "poetry run pytest tests/test_x.py": "targeted",
            ".venv/bin/python -m pytest": "whole",
            ".venv/bin/python -m pytest tests/test_x.py": "targeted",
            "python manage.py test": "whole",
            "pipenv run python manage.py test": "whole",
            "python manage.py test --noinput": "whole",
            "python manage.py test app.tests": "targeted",
            "python manage.py migrate": "none",
            "python manage.py test -v 2": "whole",
            "python manage.py test --settings x": "whole",
            "./manage.py test": "whole",
            "python backend/manage.py test": "whole",
            "poetry run python backend/manage.py test app.tests": "targeted",
            "python3.12 -m pytest": "whole",
            "uv run pytest": "whole",
            "timeout 60 docker exec c pytest": "whole",
        }
        for command, expected in cases.items():
            with self.subTest(command=command):
                self.assertEqual(expected, self.scope(command))

    def test_a_runner_read_by_its_flags_is_targeted_on_a_name_or_selector_and_none_without(self):
        targeted = (
            "cargo test empty_input", "cargo test tests/foo.rs", "cargo test -p core", "cargo test --package=core",
            "cargo test --test integration", "cargo test --test=integration", "cargo test --bench=parse",
            "cargo test --lib", "cargo test --doc", "cargo test --bins", "cargo nextest run parser",
            "cargo nextest run -E 'test(parser)'", "cargo nextest run -E='test(parser)'",
            "go test -run TestX ./...", "go test -run=TestX ./...", "go test ./pkg/...", "go test .",
            "rspec spec", "rspec -e login", "bundle exec rspec spec/models/user_spec.rb", "mypy src", "pyright src",
            "phpunit tests", "phpunit --filter testLogin", "phpunit --filter=testLogin", "bats -p test/login.bats",
            "docker compose exec web cargo test tests/x.rs", "mypy -p app", "go test -fuzz=FuzzParse",
            "mypy --module=app", "rspec --pattern=spec/models", "rspec --only-failures", "bats --filter=login",
            "cargo nextest run --skip=slow", "cargo nextest run --run-ignored only",
            "cargo nextest run --run-ignored=ignored-only", "cargo nextest run --partition hash:1/2",
            "cargo nextest run --partition=count:1/3", "cargo test -- --ignored", "npx rspec spec", "npx mypy src",
            "bunx mypy src", "phpunit --group=slow", "phpunit --testsuite=unit", "dotnet test --filter=Login",
            "bats --filter-tags=smoke", "rspec --tag=slow", "rspec --example=login", "go test -skip=TestX ./...",
            "mypy --package=app", "cargo nextest run --filterset=test(x)", "cargo test --tests",
            "rspec --next-failure", "cargo test --bin=app", "cargo test --example=demo", "cargo test --examples",
            "cargo test --benches", "cargo nextest run --filter-expr=x", "tsc src/a.ts", "npx tsc src/a.ts",
        )
        whole_runs_read_none = (
            "mypy .", "pyright .", "rspec .", "phpunit .", "bats .", "dotnet test .",
            "cargo test", "cargo nextest run", "cargo +nightly test", "cargo test --manifest-path=/r/a/Cargo.toml",
            "cargo test --target-dir target/x", "cargo test --color always", "cargo clippy --workspace -- -D warnings",
            "go test ./...", "go vet -p 4 ./...",
            "go test -coverprofile cover/c.out ./...", "go build -o bin/app ./...", "go test -mod vendor ./...",
            "tsc -p packages/web/tsconfig.json", "npx tsc --project packages/web/tsconfig.json",
            "tsc -t es2020 --noEmit", "dotnet test --project src/App", "dotnet test --logger trx", "bats -p",
            "rspec --format documentation", "bundle exec rspec --format progress",
            "phpunit --configuration phpunit.xml", "mypy --python-version 3.11", "pyright --pythonversion 3.11",
            "go test -coverpkg ./pkg/... ./...", "go test -bench . ./...", "go test -benchtime 2s -trace t.out ./...",
            "go test -fuzztime 10s ./...", "phpunit -d memory_limit=1G",
            "cargo nextest run --retries 2",
            "phpunit --coverage-clover coverage.xml", "rspec --out results.txt .", "go test -buildmode pie ./...",
            "cargo test --workspace -- --format terse", "cargo test -- --logfile out.txt", "bats -j 4 .",
            "pyright --level error .", "dotnet test --collect \"Code Coverage\"",
            "cargo nextest run --run-ignored all", "cargo nextest run --run-ignored=default",
            "cargo nextest run -P ci", "phpunit --cache-directory .cache", "phpunit --processes 4",
            "phpunit --log-tap out.tap", "rspec --failure-exit-code 2", "rspec --deprecation-out log.txt",
            "rspec -O .rspec-ci", "dotnet test --results-directory out", "dotnet test -e CI=1",
            "dotnet test --blame-hang-timeout 5m", "mypy --always-true DEBUG .",
        )

        for command in targeted:
            with self.subTest(targeted=command):
                self.assertEqual("targeted", self.scope(command))

        # A whole run of these runners stays "none", so the coder gate lets a coder run it.
        for command in whole_runs_read_none:
            with self.subTest(whole=command):
                self.assertEqual("none", self.scope(command))

    def test_a_run_that_excludes_part_of_the_suite_is_targeted(self):
        excluding_runs = (
            "cargo clippy --workspace --exclude foo -- -D warnings", "cargo test --workspace --exclude=foo",
            "cargo nextest run --workspace --exclude foo", "mypy --exclude tests .", "mypy --exclude=tests .",
            "rspec --exclude-pattern spec/slow/**", "rspec --exclude-pattern=spec/slow/**",
            "phpunit --exclude-group slow", "phpunit --exclude-group=slow", "phpunit --exclude-filter=testSlow",
            "phpunit --exclude-testsuite unit", "phpunit --exclude-testsuite=unit", "bats --negative-filter=slow .",
            "python manage.py test --exclude-tag slow", "python manage.py test --exclude-tag=slow",
            "pytest --ignore=tests/slow", "pytest --ignore-glob=tests/slow*", "pytest --deselect=tests/test_a.py::t",
            "npx vitest run --exclude=src/slow", "npx jest --testPathIgnorePatterns=slow",
            "npm test -- --testPathIgnorePatterns=slow", "npm test -- --exclude-tag=slow",
            "yarn test --exclude-tag=slow", "npx eslint --ignore-pattern=src/gen .",
            "npx eslint --ignore-path=.eslintignore .",
            "ruff check --exclude=src/gen", "ruff check --extend-exclude=src/gen",
        )

        for command in excluding_runs:
            with self.subTest(command=command):
                self.assertEqual("targeted", self.scope(command))

    def test_a_run_with_a_flag_that_leaves_nothing_out_is_whole(self):
        whole_runs = (
            "pytest --import-mode=importlib", "npx vitest run --reporter=verbose", "npx eslint --max-warnings=0 .",
            "ruff check --output-format=github", "python manage.py test --settings=x",
            "ruff check --ignore=E501 .",
        )

        for command in whole_runs:
            with self.subTest(command=command):
                self.assertEqual("whole", self.scope(command))

    def test_make_scope_is_read_from_the_makefile(self):
        eight_deep = "".join(f"t{number}: t{number + 1}\n" for number in range(8)) + "t8:\n\tpytest\n"
        cases = [
            ("a runner wrapper is read through",
             {"Makefile": "test:\n\tpytest\n"}, [("poetry run make test", "whole")]),
            ("a recipe that runs the whole suite is whole",
             {"Makefile": "test:\n\tpytest\n"}, [("make test", "whole")]),
            ("a recipe that names a test file is targeted",
             {"Makefile": "test:\n\tpytest tests/test_x.py\n"}, [("make test", "targeted")]),
            ("no target runs the first goal",
             {"Makefile": ".PHONY: test lint\nlint:\n\truff check src\ntest:\n\tpytest\n"}, [("make", "targeted")]),
            ("no target honors the default goal variable",
             {"Makefile": ".DEFAULT_GOAL := test\nlint:\n\truff check src\ntest:\n\tpytest\n"}, [("make", "whole")]),
            ("prerequisites are followed",
             {"Makefile": "check: lint test\nlint:\n\truff check src\ntest:\n\t@pytest\n"}, [("make check", "whole")]),
            ("make recursion in a recipe is followed",
             {"Makefile": "all:\n\t$(MAKE) test\ntest:\n\t-pytest\n"}, [("make all", "whole")]),
            ("prerequisites that form a cycle end", {"Makefile": "a: b\nb: a\n"}, [("make a", "none")]),
            ("recursion deeper than the cap is unresolved", {"Makefile": eight_deep}, [("make t0", "unresolved")]),
            ("the directory option picks the makefile",
             {"sub/Makefile": "test:\n\tpytest\n", "Makefile": "test:\n\tpytest tests/a.py\n"},
             [("make -C sub test", "whole"), ("make --directory=sub test", "whole"), ("cd sub && make test", "whole"),
              ("make test", "targeted")]),
            ("the file option picks the makefile",
             {"ci.mk": "test:\n\tpytest\n", "Makefile": "test:\n\tpytest tests/a.py\n"},
             [("make -f ci.mk test", "whole"), ("make --file=ci.mk test", "whole"), ("make -fci.mk test", "whole")]),
            ("variables in a recipe are expanded",
             {"Makefile": "RUNNER = pytest\nARGS ?=\nBRACED := ${RUNNER}\ntest:\n\t$(RUNNER) $(ARGS)\n"
                          "other:\n\t${BRACED} tests/a.py\n"},
             [("make test", "whole"), ("make other", "targeted")]),
            ("a recipe continued over lines is joined",
             {"Makefile": "test:\n\tpytest \\\n\t  tests/test_x.py\n"}, [("make test", "targeted")]),
            ("a variable argument is let through",
             {"Makefile": "test:\n\tpytest $(FILE)\n"}, [("make test FILE=tests/test_x.py", "unresolved")]),
            ("a variable assignment before make is let through",
             {"Makefile": "test:\n\tpytest $(TESTS)\n"}, [("TESTS=tests/a.py make test", "unresolved")]),
            ("order-only prerequisites are followed",
             {"Makefile": "check: lint | test\nlint:\n\truff check tests/a.py\ntest:\n\tpytest\n"},
             [("make check", "whole")]),
            ("order-only prerequisites alone are followed",
             {"Makefile": "check: | test\ntest:\n\tpytest\n"}, [("make check", "whole")]),
            ("recipe lines inside a define block belong to no rule",
             {"Makefile": "test:\n\tpytest tests/a.py\ndefine HELP\n\tpytest\nendef\n"}, [("make test", "targeted")]),
            ("a target whose chain ran past the depth cap is read again by a shorter path",
             {"Makefile": "check: p test\np: q\nq: test\ntest: u\nu: v\nv:\n\tpytest\n"}, [("make check", "whole")]),
            ("recursion into another directory reads that directory's makefile",
             {"Makefile": "test:\n\tpytest tests/a.py\nall:\n\t$(MAKE) -C sub test\n",
              "sub/Makefile": "test:\n\tpytest\n"}, [("make all", "whole")]),
            ("recursion inside another directory reads that directory's makefile",
             {"Makefile": "test:\n\tpytest tests/a.py\n",
              "sub/Makefile": "all:\n\t$(MAKE) test\ntest:\n\tpytest\n"}, [("make -C sub all", "whole")]),
            ("no makefile is let through", {}, [("make test", "unresolved")]),
            ("no such target is let through", {"Makefile": "lint:\n\truff check src\n"},
             [("make test", "unresolved")]),
            ("a whole recipe command beats an unresolved one",
             {"Makefile": "test:\n\tpytest\n"}, [("make missing test", "whole")]),
            ("a recipe that runs through docker is judged by the command inside",
             {"Makefile": "test:\n\t@docker compose run --rm app npm test\n"}, [("make test", "whole")]),
        ]
        for label, makefiles, commands in cases:
            with self.subTest(label):
                for path, text in makefiles.items():
                    folder, _, name = path.rpartition("/")
                    self.write_makefile(text, folder=folder, name=name)
                for command, expected in commands:
                    self.assertEqual(expected, self.scope(command), command)
                for path in makefiles:
                    (self.project / path).unlink()

    def test_an_assignment_dropped_by_a_wrapper_lets_make_through_and_a_wrapper_inside_docker_is_peeled(self):
        self.write_makefile("test:\n\tnpm test\n")
        cases = {
            "env TESTS=a make test": "unresolved",
            "TESTS=a make test": "unresolved",
            "docker exec x timeout 60 make test": "whole",
            "docker exec x env TESTS=a make test": "unresolved",
        }
        for command, expected in cases.items():
            with self.subTest(command=command):
                self.assertEqual(expected, self.scope(command))

    def test_an_assignment_before_a_docker_call_lets_the_inner_make_through_only_when_the_call_forwards_it(self):
        self.write_makefile("test:\n\tpytest\n")
        cases = {
            "COMPOSE_PROJECT_NAME=x docker compose exec app make test": "whole",
            "FILE=x docker compose exec -e OTHER app make test": "whole",
            "FILE=x docker compose exec -e FILE=y app make test": "unresolved",
            "docker compose exec -e FILE=tests/a.py app make test": "unresolved",
            "FILE=x docker compose exec -e FILE app make test": "unresolved",
            "FILE=x docker compose run --rm --env FILE app make test": "unresolved",
            "FILE=x docker exec --env=FILE app make test": "unresolved",
            "FILE=x docker exec -eFILE app make test": "unresolved",
            "A=1 FILE=x docker compose exec -e FILE app make test": "unresolved",
            "FILE=x docker compose exec -e FILE app pytest": "whole",
        }
        for command, expected in cases.items():
            with self.subTest(command=command):
                self.assertEqual(expected, self.scope(command))

    def test_make_that_runs_no_recipe_is_none(self):
        self.write_makefile("test:\n\tpytest\n")
        options = ("-n", "--dry-run", "--just-print", "--recon", "-q", "--question", "--help", "-h", "-t", "--touch",
                   "-nk", "-sn")
        for option in options:
            with self.subTest(option=option):
                self.assertEqual("none", self.scope(f"make {option} test"))
        self.assertEqual("none", self.scope("make -n test FILE=x"))
        self.assertEqual("none", self.scope("docker compose exec app make -n test"))
        self.assertEqual("whole", self.scope("make -s -j4 test"))

    def test_make_that_prints_the_data_base_or_sets_output_sync_still_runs_the_recipe(self):
        self.write_makefile("test:\n\tpytest\n")

        for option in ("-p", "--print-data-base", "-Onone", "-O"):
            with self.subTest(option=option):
                self.assertEqual("whole", self.scope(f"make {option} test"))

    def test_a_recipe_after_an_include_export_define_or_vpath_line_still_belongs_to_its_rule(self):
        lines_before_the_recipe = {
            "include": "include other.mk",
            "dash include": "-include other.mk",
            "sinclude": "sinclude other.mk",
            "export with assignment": "export FOO = 1",
            "export without assignment": "export FOO",
            "unexport": "unexport FOO",
            "vpath": "vpath %.c src",
            "define block": "define HELP\nTHE TEXT\n\tnot a recipe\nA = 1\nendef",
            "nested define block": "define OUTER\ndefine INNER\nx\nendef\ny\nendef",
            "exported define block": "export define HELP\nx\nendef",
        }
        for name, line in lines_before_the_recipe.items():
            with self.subTest(name=name):
                self.write_makefile(f"test:\n{line}\n\tpytest\n")

                self.assertEqual("whole", self.scope("make test"))

    def test_docker_exec_and_run_are_judged_by_the_command_inside(self):
        cases = {
            "docker compose exec -T app pytest": "whole",
            "docker-compose run --rm -e A=1 app pytest": "whole",
            "docker exec -it -w /app web npm test": "whole",
            "docker run --rm --name x -v /a:/b image pytest": "whole",
            "docker run --memory 1g --cpus 2 app pytest": "whole",
            "docker compose exec app pytest tests/test_x.py": "targeted",
            "docker compose exec app ls": "none",
            "docker compose up -d": "none",
        }
        for command, expected in cases.items():
            with self.subTest(command=command):
                self.assertEqual(expected, self.scope(command))

    def test_the_refusal_text_shows_the_recipe_command_and_the_make_call_as_written(self):
        self.write_makefile("test:\n\tPYTHONPATH=. pytest\n")

        recipe_reason = self.gate.whole_package_reason("make test", self.project)
        docker_reason = self.gate.whole_package_reason("docker compose exec app make test", self.project)

        self.assertIn("`make test` runs `PYTHONPATH=. pytest` in target `test`", recipe_reason)
        self.assertIn("`docker compose exec app make test` runs `PYTHONPATH=. pytest` in target `test`", docker_reason)

    def test_the_bash_hook_names_the_target_and_recipe_command_it_refuses(self):
        self.write_makefile("test:\n\t@docker compose exec -T app pytest\n")
        environment = {**os.environ, "CLAUDE_TOOLKIT_TELEMETRY": "0"}
        event = {"agent_type": "coder", "cwd": str(self.project), "tool_input": {"command": "make test"}}

        done = subprocess.run([sys.executable, "-B", str(GATE_SCRIPT), "bash-hook"], input=json.dumps(event),
                              env=environment, capture_output=True, text=True)

        decision = json.loads(done.stdout)["hookSpecificOutput"]
        self.assertEqual("deny", decision["permissionDecision"])
        reason = decision["permissionDecisionReason"]
        self.assertIn("`make test` runs `docker compose exec -T app pytest` in target `test`", reason)
        self.assertIn("targeted command", reason)

    def test_the_bash_hook_lets_a_targeted_make_target_through(self):
        self.write_makefile("test:\n\tpytest tests/test_x.py\n")
        environment = {**os.environ, "CLAUDE_TOOLKIT_TELEMETRY": "0"}
        event = {"agent_type": "coder", "cwd": str(self.project), "tool_input": {"command": "make test"}}

        done = subprocess.run([sys.executable, "-B", str(GATE_SCRIPT), "bash-hook"], input=json.dumps(event),
                              env=environment, capture_output=True, text=True)

        self.assertEqual("", done.stdout)
        self.assertEqual(0, done.returncode)
        self.assertEqual("", done.stderr)


class StaleProseCheckTests(unittest.TestCase):
    def test_only_the_stale_prose_script_command_is_the_stale_prose_check(self):
        gate = load_gate_module()
        cases = [
            ("the gate's own command", "python3 /home/u/.claude/scripts/code/stale_prose.py --base abc123", True),
            ("a test of the script", "python3 tests/parallel_tests.py test_stale_prose.py", False),
            ("a test file run directly", "python3 -m unittest tests/scripts/test_stale_prose.py", False),
            ("an unparseable command", "echo 'stale_prose.py", False),
        ]
        for message, command, expected in cases:
            with self.subTest(message):
                self.assertEqual(expected, gate.is_stale_prose_check(command))

    def test_run_hit_check_sorts_each_outcome_of_the_command(self):
        gate = load_gate_module()
        command = "python3 stale_prose.py --base abc123"
        missing_path_output = "ERROR: file or directory not found: nope.py\n"
        hit_with_missing_path_text = "No such file or directory: x\ndocs/a.md:1: moveMe\n"
        cases = [
            ("a clean run", ([], [], [], [], []), "passed", [], False),
            ("a timeout", ([], [], [(command, "partial", 60)], [], []), "not run (timeout)", [], True),
            ("a missing path", ([(command, "exit 2", missing_path_output)], [], [], [], []), "command error:", [],
             True),
            ("a hit whose output has a missing-path line",
             ([(command, "exit 1", hit_with_missing_path_text)], [], [], [], []), "passed",
             [hit_with_missing_path_text], True),
        ]
        for message, run_result, result_start, hit_outputs, log_written in cases:
            with self.subTest(message), tempfile.TemporaryDirectory() as scratch:
                log_path = pathlib.Path(scratch) / "logs" / "stale-prose.log"

                with mock.patch.object(gate, "run_commands", return_value=run_result):
                    result, hits, _tails = gate.run_hit_check(scratch, [command], [], log_path)

                self.assertTrue(result.startswith(result_start), result)
                self.assertEqual(hit_outputs, hits)
                self.assertEqual(log_written, log_path.exists())


class PackageFolderFlagTests(unittest.TestCase):
    def setUp(self):
        temp_directory = tempfile.TemporaryDirectory()
        self.addCleanup(temp_directory.cleanup)
        self.repo = pathlib.Path(temp_directory.name).resolve()
        self.env = {**os.environ, **GIT_IDENTITY}
        subprocess.run(["git", "init", "-q"], cwd=self.repo, check=True, env=self.env)
        (self.repo / "pkg" / "src").mkdir(parents=True)
        (self.repo / "pkg" / "src" / "a.ts").write_text("export {}\n")
        (self.repo / "other.ts").write_text("export {}\n")
        gate_spec = importlib.util.spec_from_file_location("coder_gate_folder", GATE_SCRIPT)
        self.gate = importlib.util.module_from_spec(gate_spec)
        gate_spec.loader.exec_module(self.gate)

    def test_files_resolve_against_the_folder_a_package_manager_flag_names(self):
        commands = {
            "pnpm": "pnpm -C pkg exec eslint {files:.ts}",
            "npm": "npm --prefix pkg exec -- eslint {files:.ts}",
            "yarn": "yarn --cwd pkg run eslint {files:.ts}",
        }
        for manager, command in commands.items():
            with self.subTest(manager=manager):
                filled = self.gate.fill_files(command, str(self.repo))
                if manager == "npm":
                    # npm exec runs in the caller's folder, so the paths stay repo-relative.
                    self.assertEqual(command.replace("{files:.ts}", "other.ts pkg/src/a.ts"), filled)
                    continue

                self.assertEqual(command.replace("{files:.ts}", "src/a.ts"), filled)

    def test_an_npm_prefix_exec_step_runs_in_the_repo_folder(self):
        command = "npm --prefix pkg exec -- vitest run {files}"

        self.assertEqual(str(self.repo), self.gate.command_directory(command, str(self.repo)))

    def test_command_directory_reads_the_folder_flag_a_cd_and_an_env_prefix(self):
        cases = {
            "pnpm -C": "pnpm -C pkg exec eslint x.ts",
            "npm --prefix": "npm --prefix pkg run lint",
            "yarn --cwd": "yarn --cwd pkg run eslint x.ts",
            "env prefix": "CI=1 pnpm -C pkg exec eslint x.ts",
            "cd wins over a flag": "cd pkg && pnpm -C other exec eslint x.ts",
        }
        for label, command in cases.items():
            with self.subTest(label):
                self.assertEqual(str(self.repo / "pkg"), self.gate.command_directory(command, str(self.repo)), label)
        self.assertEqual(str(self.repo), self.gate.command_directory("pnpm exec eslint x.ts", str(self.repo)))

    def test_package_folder_split(self):
        cases = [
            (["pnpm", "-C", "pkg", "exec", "x"], "pkg", ["pnpm", "exec", "x"]),
            (["pnpm", "-C"], None, ["pnpm", "-C"]),
            (["pnpm", "exec", "-C", "x"], None, ["pnpm", "exec", "-C", "x"]),
            (["npm", "-C", "pkg", "test"], None, ["npm", "-C", "pkg", "test"]),
            ([], None, []),
        ]
        for words, folder, bare in cases:
            with self.subTest(words=words):
                self.assertEqual((folder, bare), check_scope.package_folder_split(words))

    def test_package_exec_runner_reads_binary_runs_only(self):
        cases = [
            ("npm --prefix pkg exec -- vitest run x", ["vitest", "run", "x"]),
            ("npm exec vitest", ["vitest"]),
            ("pnpm -C pkg exec tsc --noEmit", ["tsc", "--noEmit"]),
            ("yarn --cwd pkg run eslint x.ts", ["eslint", "x.ts"]),
            ("yarn --cwd pkg run typecheck", None),
            ("yarn run lint", None),
            ("npm run lint", None),
            ("pnpm -C pkg test", None),
        ]
        for command, wanted in cases:
            with self.subTest(command=command):
                _, bare_words = check_scope.package_folder_split(command.split())
                self.assertEqual(wanted, check_scope.package_exec_runner(bare_words))

    def test_yarn_run_scripts_stay_checks(self):
        for script in ("lint", "build", "typecheck", "test"):
            with self.subTest(script=script):
                self.assertTrue(check_scope.is_check(f"yarn run {script}"))
        self.assertEqual("whole", check_scope.command_check_scope("yarn run test", str(self.repo)))
        self.assertEqual("whole", check_scope.command_check_scope("yarn run build", str(self.repo)))
        self.assertEqual("targeted", check_scope.command_check_scope("yarn run test a.test.ts", str(self.repo)))

    def test_a_script_run_with_a_folder_flag_scores_as_without_it(self):
        pairs = [
            ("npm --prefix pkg test -- src/a.test.ts", "npm test -- src/a.test.ts"),
            ("pnpm -C pkg test -- src/a.test.ts", "pnpm test -- src/a.test.ts"),
            ("yarn --cwd pkg test -- src/a.test.ts", "yarn test -- src/a.test.ts"),
            ("npm --prefix pkg run build", "npm run build"),
            ("pnpm -C pkg run build", "pnpm run build"),
            ("yarn --cwd pkg run build", "yarn run build"),
        ]
        for flagged, plain in pairs:
            with self.subTest(flagged=flagged):
                self.assertEqual(check_scope.command_check_scope(plain, str(self.repo)),
                                 check_scope.command_check_scope(flagged, str(self.repo)))
                self.assertNotEqual("none", check_scope.command_check_scope(flagged, str(self.repo)))
        for command in ("npm --prefix pkg run typecheck", "pnpm -C pkg run typecheck", "yarn --cwd pkg run typecheck"):
            with self.subTest(command=command):
                self.assertTrue(check_scope.is_check(command))

    def test_a_binary_run_with_a_folder_flag_scores_as_the_bare_binary(self):
        plain = "npx tsc --noEmit"
        flagged_commands = ("npm --prefix pkg exec -- tsc --noEmit", "pnpm -C pkg exec tsc --noEmit",
                            "yarn --cwd pkg run tsc --noEmit")
        for flagged in flagged_commands:
            with self.subTest(flagged=flagged):
                self.assertEqual(check_scope.command_check_scope(plain, str(self.repo)),
                                 check_scope.command_check_scope(flagged, str(self.repo)))
                self.assertTrue(check_scope.is_check(flagged))

    def test_a_folder_flag_command_with_a_targeted_test_file_is_no_whole_check(self):
        commands = ("pnpm -C pkg exec vitest run src/a.test.ts", "npm --prefix pkg exec -- vitest run src/a.test.ts",
                    "yarn --cwd pkg run vitest run src/a.test.ts")
        for command in commands:
            with self.subTest(command=command):
                self.assertFalse(check_scope.runs_whole_check(command, str(self.repo)))
                self.assertEqual("targeted", check_scope.command_check_scope(command, str(self.repo)))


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
        event = {"hook_event_name": "PreToolUse", "tool_name": "SubagentHandback", "agent_type": "code-fork",
                 "agent_id": "f1", "agent_transcript_path": str(self.transcript), "session_id": "s1",
                 "cwd": str(self.repo), "tool_input": {"message": "done"}}
        return subprocess.run([sys.executable, "-B", str(gate_script), "hook"], cwd=self.repo, env=self.env,
                              input=json.dumps(event), capture_output=True, text=True, check=False)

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
        plan.write_text("# Plan\n\n## Phase Status\n\n- [x] Phase 1: Close pass (risk: high)\n\n"
                        "## Phase 1: Close pass\n\n### Success Criteria\n\n- [x] done\n")
        tick = fork_transcript.tool_record("Edit", {"file_path": str(plan), "old_string": "- [ ] Phase 1: Close pass",
                                                    "new_string": "- [x] Phase 1: Close pass"})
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
        self.transcript.write_text(fork_transcript.fixture_text_with(fork_transcript.stop_write_record()))

        done = self.fork_hook()

        self.assertEqual(0, done.returncode, done.stderr)
        self.assertEqual("", done.stdout)

    def test_code_fork_handback_never_reads_the_coder_gate_file(self):
        reviewed_text = fork_transcript.fixture_text_with(
            fork_transcript.bash_record(fork_transcript.REVIEW_START_COMMAND),
            fork_transcript.bash_record(fork_transcript.WAIT_REVIEW_COMMAND))
        self.transcript.write_text(reviewed_text)
        gate_set = subprocess.run([sys.executable, "-B", str(GATE_SCRIPT), "set", "exit 3"], cwd=self.repo,
                                  env=self.env, capture_output=True, text=True, check=False)
        self.assertEqual(0, gate_set.returncode, gate_set.stderr)

        done = self.fork_hook()

        self.assertEqual(0, done.returncode, done.stderr)
        self.assertEqual("", done.stdout)

    def test_a_crash_in_the_fork_review_blocks_the_handback(self):
        scripts = self.root / "scripts"
        shutil.copytree(GATE_SCRIPT.parent.parent / "lib", scripts / "lib",
                        ignore=shutil.ignore_patterns("__pycache__"))
        (scripts / "code").mkdir()
        copied_gate = scripts / "code" / "coder_gate.py"
        shutil.copy(GATE_SCRIPT, copied_gate)
        (scripts / "lib" / "fork_review.py").write_text(
            "def missing_review_reason(hook):\n    raise RuntimeError('boom')\n")
        self.transcript.write_text(fork_transcript.FIXTURE.read_text())

        done = self.fork_hook(copied_gate)

        self.assertEqual(2, done.returncode, done.stderr)
        self.assertIn("boom", done.stderr)

    def test_a_crash_in_the_close_pass_check_passes_the_handback_with_a_stderr_line(self):
        scripts = self.root / "scripts"
        shutil.copytree(GATE_SCRIPT.parent.parent / "lib", scripts / "lib",
                        ignore=shutil.ignore_patterns("__pycache__"))
        (scripts / "code").mkdir()
        copied_gate = scripts / "code" / "coder_gate.py"
        shutil.copy(GATE_SCRIPT, copied_gate)
        (scripts / "lib" / "fork_close_pass.py").write_text(
            "def close_pass_reason(hook):\n    raise RuntimeError('boom')\n")
        reviewed_text = fork_transcript.fixture_text_with(
            fork_transcript.bash_record(fork_transcript.REVIEW_START_COMMAND),
            fork_transcript.bash_record(fork_transcript.WAIT_REVIEW_COMMAND))
        self.transcript.write_text(reviewed_text)

        done = self.fork_hook(copied_gate)

        self.assertEqual(0, done.returncode, done.stderr)
        self.assertEqual("", done.stdout)
        self.assertIn("fork_close_pass skipped: RuntimeError: boom", done.stderr)


if __name__ == "__main__":
    unittest.main()
