"""Checks for quality_check_cap.py: caps a quality check at one re-run per edit."""

import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

import toolkit_paths

sys.path.insert(0, str(toolkit_paths.LIB_DIR))
import memory_cap_scope

HERE = pathlib.Path(__file__).resolve().parent
LIVE_SCRIPTS_DIR = toolkit_paths.GATES_DIR
SCRIPT = (
    pathlib.Path(
        os.environ.get("HOOK_SCRIPTS_DIR") or (HERE if (HERE / "quality_check_cap.py").exists() else LIVE_SCRIPTS_DIR)
    )
    / "quality_check_cap.py"
)
DENY_START = "[quality-check-cap] '"
TICK = 0.03


class QualityCheckCapTest(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.home = self.tmp / "home"
        self.home.mkdir()
        self.work = self.tmp / "work"
        self.work.mkdir()
        self.state_root = self.home / ".claude" / "state" / "quality-check"

    def fire(self, event, tool="Bash", command=None, session="s1", cwd=None, env_extra=None, **extra):
        payload = {
            "hook_event_name": event,
            "tool_name": tool,
            "session_id": session,
            "cwd": str(cwd or self.work),
            "tool_input": {},
        }
        if command is not None:
            payload["tool_input"]["command"] = command
        payload.update(extra)
        finished = self.fire_raw(json.dumps(payload), env_extra)
        if event.startswith("PostToolUse"):
            time.sleep(TICK)
        return finished

    def fire_raw(self, stdin, env_extra=None):
        env = {"PATH": os.environ["PATH"], "HOME": str(self.home), "TMPDIR": str(self.tmp)}
        env.update(env_extra or {})
        return subprocess.run(
            [sys.executable, str(SCRIPT)], input=stdin, capture_output=True, text=True, env=env, cwd=str(self.work)
        )

    def pre(self, command, **options):
        return self.fire("PreToolUse", command=command, **options)

    def post(self, command, **options):
        return self.fire("PostToolUse", command=command, **options)

    def edit(self, tool="Edit", **options):
        return self.fire("PostToolUse", tool=tool, **options)

    def assert_allowed(self, finished):
        self.assertEqual((finished.returncode, finished.stdout, finished.stderr), (0, "", ""))

    def assert_denied(self, finished):
        self.assertEqual(finished.returncode, 0)
        self.assertEqual(finished.stderr, "")
        decision = json.loads(finished.stdout)["hookSpecificOutput"]
        self.assertEqual(decision["hookEventName"], "PreToolUse")
        self.assertEqual(decision["permissionDecision"], "deny")
        self.assertTrue(decision["permissionDecisionReason"].startswith("[quality-check-cap] "))
        return decision["permissionDecisionReason"]

    def state_files(self, session="s1"):
        folder = self.state_root / session
        return sorted(p.name for p in folder.iterdir()) if folder.exists() else []

    def run_records(self, session="s1"):
        return [name for name in self.state_files(session) if not name.endswith(".start")]

    # basics

    def test_first_run_allowed_then_repeat_denied(self):
        self.assert_allowed(self.pre("pytest -q"))
        self.assert_allowed(self.post("pytest -q"))
        reason = self.assert_denied(self.pre("pytest -q"))
        self.assertTrue(
            reason.startswith(DENY_START + "pytest -q' already ran this session and nothing has been edited since."),
            reason,
        )
        self.assertNotIn("#skip-quality-cap", reason)

    def test_a_check_check_scope_reads_through_a_wrapper_or_by_crate_is_capped(self):
        for command in (
            "python3 -m pytest",
            "cargo nextest run",
            "cargo test -p core",
            "cargo test --tests",
            "npm test update",
        ):
            with self.subTest(command=command):
                self.post(command)
                self.assert_denied(self.pre(command))

    def test_a_cargo_test_that_names_a_test_target_is_not_capped(self):
        for command in ("cargo test --lib", "cargo test empty_input", "cargo test --test integration"):
            with self.subTest(command=command):
                self.post(command)
                self.assert_allowed(self.pre(command))

    def test_a_subagents_first_run_is_allowed_after_another_agents_run_on_the_same_tree(self):
        self.post("cargo test", agent_id="coder-1", agent_type="coder")
        self.assert_denied(self.pre("cargo test", agent_id="coder-1", agent_type="coder"))
        self.assert_allowed(self.pre("cargo test", agent_id="reviewer-1", agent_type="test-reviewer"))
        self.assert_allowed(self.pre("cargo test"))
        self.assert_allowed(self.pre("cargo test", agent_id="reviewer-2", agent_type="test-reviewer"))

    def test_a_repeat_is_capped_against_the_same_agents_earlier_run_only(self):
        self.post("cargo test", agent_id="coder-1")
        self.post("cargo test", agent_id="reviewer-1")
        self.assert_denied(self.pre("cargo test", agent_id="reviewer-1"))
        self.assert_denied(self.pre("cargo test", agent_id="coder-1"))
        self.assert_allowed(self.pre("cargo test"))
        self.post("cargo test")
        self.assert_denied(self.pre("cargo test"))
        self.assert_allowed(self.pre("cargo test", agent_id="reviewer-2"))

    def test_the_main_thread_runs_a_check_a_subagent_already_ran(self):
        self.post("pytest -q", agent_id="coder-1")
        self.assert_allowed(self.pre("pytest -q"))
        self.post("pytest -q")
        self.assert_denied(self.pre("pytest -q"))
        self.assert_denied(self.pre("pytest -q", agent_id="coder-1"))

    def test_an_edit_by_any_agent_resets_the_cap_for_every_agent(self):
        self.post("cargo test", agent_id="coder-1")
        self.post("cargo test", agent_id="reviewer-1")
        self.assert_allowed(self.edit(agent_id="coder-2"))
        self.assert_allowed(self.pre("cargo test", agent_id="coder-1"))
        self.assert_allowed(self.pre("cargo test", agent_id="reviewer-1"))

    def test_a_denied_chain_names_the_matched_fragment_and_says_the_other_steps_run_as_their_own_call(self):
        self.post("cargo fmt --check && cargo test && cargo clippy")
        reason = self.assert_denied(self.pre("cargo fmt --check && cargo test && cargo clippy"))
        self.assertTrue(reason.startswith(DENY_START + "cargo test' already ran this session"), reason)
        self.assertIn("none of its other steps ran", reason)
        self.assertIn("Send the other steps again without it, as their own call.", reason)

    def test_a_denied_piped_or_single_check_has_no_chain_advice(self):
        for command in ("pytest 2>&1 | tail -30", "cargo test"):
            with self.subTest(command=command):
                self.post(command)
                reason = self.assert_denied(self.pre(command))
                self.assertNotIn("other steps", reason)

    def test_an_agent_id_cannot_name_a_path_outside_the_session_state(self):
        self.post("cargo test", agent_id="../../escape/x y")
        self.assert_denied(self.pre("cargo test", agent_id="../../escape/x y"))
        self.assertFalse((self.state_root.parent / "escape").exists())
        files = self.state_files()
        self.assertEqual(len(files), 1)
        self.assertRegex(files[0], r"^run-\d+-[0-9a-f]{16}$")

    def test_agent_ids_that_differ_only_in_characters_unsafe_for_a_file_name_are_separate_agents(self):
        self.post("cargo test", agent_id="coder/1")
        self.assert_allowed(self.pre("cargo test", agent_id="coder_1"))
        self.assert_denied(self.pre("cargo test", agent_id="coder/1"))

    def test_edit_after_a_passing_cargo_test_allows_it_again(self):
        for agent in ({}, {"agent_id": "sub-1", "agent_type": "coder"}):
            self.post("cargo test")
            self.assert_denied(self.pre("cargo test"))
            self.assert_allowed(self.edit(**agent))
            self.assert_allowed(self.pre("cargo test"))

    def test_edit_tools_reset_the_cap(self):
        for tool in ("Write", "Edit", "MultiEdit", "NotebookEdit"):
            self.post("pytest")
            self.assert_denied(self.pre("pytest"))
            self.assert_allowed(self.edit(tool=tool))
            self.assertIn("edits", self.state_files())
            self.assert_allowed(self.pre("pytest"))

    def test_unrelated_tools_and_commands_pass_and_record_nothing(self):
        self.assert_allowed(self.fire("PreToolUse", tool="Read"))
        self.assert_allowed(self.pre("ls -la"))
        self.assert_allowed(self.post("ls -la"))
        self.assert_allowed(self.pre(""))
        self.assertEqual(self.state_files(), [])

    def test_check_names_are_recognised(self):
        for command in (
            "npm run lint",
            "pnpm test",
            "yarn typecheck",
            "bun run build",
            "jest",
            "vitest run",
            "tsc --noEmit",
            "eslint .",
            "mypy src",
            "go test ./...",
            "go vet",
            "golangci-lint run",
            "cargo clippy",
            "make check",
            "bundle exec rspec",
            "rspec",
            "phpunit",
            "dotnet test",
            "mvn test",
            "gradle test",
            "shellcheck a.sh",
            "luacheck .",
            "stylua .",
        ):
            self.post(command)
            self.assert_denied(self.pre(command))
        for command in ("npm install", "echo pytest", "go build", "make all", "pytestx"):
            self.post(command)
            self.assert_allowed(self.pre(command))

    # normalising the command

    def test_wrappers_redirects_and_spacing_do_not_change_the_key(self):
        self.post("pytest   tests/a.py")
        for command in (
            "time pytest tests/a.py",
            "npx pytest tests/a.py",
            "pytest tests/a.py > /tmp/check.log 2>&1",
            "pytest tests/a.py 2>&1",
            "pytest tests/a.py | tail -5",
            "pytest tests/a.py;",
        ):
            self.assert_denied(self.pre(command))
        self.assert_allowed(self.pre("pytest tests/b.py"))

    def test_a_rerun_that_adds_or_changes_a_leading_env_prefix_is_allowed(self):
        self.post("pytest x")
        for command in ("FOO=1 pytest x", "env FOO=1 pytest x", "FOO=1 BAR=2 pytest x"):
            with self.subTest(command=command):
                self.assert_allowed(self.pre(command))
        self.post("FOO=1 pytest x")
        self.assert_allowed(self.pre("FOO=2 pytest x"))
        self.assert_denied(self.pre("FOO=1 pytest x"))
        self.assert_denied(self.pre("env FOO=1 pytest x"))

    def test_a_rerun_that_drops_the_env_prefix_is_allowed(self):
        self.post("FOO=1 pytest x")
        self.assert_allowed(self.pre("pytest x"))

    def test_a_memory_capped_run_and_the_plain_run_share_one_key(self):
        capped_prefix = "systemd-run --user --scope --quiet -p MemoryMax=8G -p MemorySwapMax=0"
        self.post(f"{capped_prefix} pytest tests/x.py")
        self.assert_denied(self.pre("pytest tests/x.py"))
        self.edit()
        self.post("pytest tests/y.py")
        self.assert_denied(self.pre(f"{capped_prefix} pytest tests/y.py"))

    def test_a_quoted_systemd_run_option_value_shares_the_plain_key(self):
        for capped_prefix in (
            'systemd-run --user --scope -p "Description=unit tests"',
            "systemd-run --user --scope -p 'MemoryMax=8G' -p MemorySwapMax=0",
        ):
            with self.subTest(capped_prefix=capped_prefix):
                self.edit()
                self.post(f"{capped_prefix} pytest tests/x.py")
                self.assert_denied(self.pre("pytest tests/x.py"))

    def test_only_the_full_suite_deny_text_example_may_run_again_unchanged(self):
        named_module, full_suite = memory_cap_scope.EXAMPLE_COMMANDS
        for command in (named_module, full_suite):
            self.assert_allowed(self.pre(command))
            self.post(command)
        self.assert_denied(self.pre(named_module))
        self.assert_allowed(self.pre(full_suite))

    def test_an_env_prefix_inside_a_cd_chain_is_part_of_the_key(self):
        self.post("pytest x")
        self.assert_allowed(self.pre(f"cd {self.work} && FOO=1 pytest x"))
        self.post(f"cd {self.work} && FOO=1 pytest x")
        self.assert_denied(self.pre(f"cd {self.work} && FOO=1 pytest x"))
        self.assert_allowed(self.pre(f"cd {self.work} && FOO=2 pytest x"))

    def test_keyed_by_cwd_and_cd_prefix(self):
        other = self.tmp / "other"
        other.mkdir()
        self.post("pytest")
        self.assert_allowed(self.pre("pytest", cwd=other))
        self.assert_allowed(self.pre(f"cd {other} && pytest"))
        self.post(f"cd {other} && pytest")
        self.assert_denied(self.pre("pytest", cwd=other))
        self.assert_denied(self.pre(f"cd {self.work}; pytest"))

    def test_tilde_cd_uses_home(self):
        (self.home / "proj").mkdir()
        self.post("cd ~/proj && pytest")
        self.assert_denied(self.pre("pytest", cwd=self.home / "proj"))

    def test_every_segment_of_a_chain_is_checked(self):
        self.post("pytest a.py && eslint .")
        self.assert_denied(self.pre("eslint . || true"))
        self.assert_denied(self.pre("ls; pytest a.py"))

    def test_a_heredoc_body_naming_a_check_is_not_a_run_of_it(self):
        self.post("pytest tests/test_x.py")
        pr_create = "gh pr create --title t --body \"$(cat <<'EOF'\n## Test plan\npytest tests/test_x.py\nEOF\n)\""
        self.assert_allowed(self.pre(pr_create))
        self.post(pr_create)
        self.assertEqual(len(self.state_files()), 1)

    def test_a_search_pattern_naming_a_check_is_not_a_run_of_it(self):
        search = "rg -n -i 'typecheck|tsc|lint' a b | head -20"
        self.post("tsc --noEmit")
        self.assert_allowed(self.pre(search))
        self.assert_allowed(self.post(search))
        self.assert_allowed(self.pre(search))

    def test_skip_comment_allows_pre_and_is_stripped_for_post(self):
        self.post("pytest")
        self.assert_allowed(self.pre("pytest #skip-quality-cap"))
        self.post("mypy . #skip-quality-cap")
        self.assert_denied(self.pre("mypy ."))

    def test_session_state_is_separate(self):
        self.post("pytest", session="a")
        self.assert_denied(self.pre("pytest", session="a"))
        self.assert_allowed(self.pre("pytest", session="b"))

    def test_missing_session_uses_unknown(self):
        payload = {"hook_event_name": "PostToolUse", "tool_name": "Edit", "tool_input": {}, "cwd": str(self.work)}
        self.assert_allowed(self.fire_raw(json.dumps(payload)))
        self.assertEqual(self.state_files("unknown"), ["edits"])

    # failures

    def test_a_check_whose_redirect_could_not_be_opened_never_ran_and_is_not_recorded(self):
        ruff = "ruff check a.py"
        self.fire(
            "PostToolUseFailure",
            command=ruff + " > gone/ruff.log 2>&1",
            error="Exit code 1\nzsh: no such file or directory: gone/ruff.log",
        )
        self.post(ruff + " &> " + str(self.tmp / "gone" / "ruff.log") + "; true")
        self.assertEqual(self.run_records(), [])
        self.assert_allowed(self.pre(ruff + " > /tmp/check.log 2>&1"))
        self.assert_allowed(self.pre(ruff))

    def test_a_check_that_stopped_on_a_missing_path_never_ran_and_is_not_recorded(self):
        errors = {
            "ruff check $FILES": "Exit code 1\nE902 No such file or directory (os error 2)\n"
            "--> a.py b.py:1:1\n\nFound 1 error.",
            "ruff check $PY_FILES": "Exit code 1\na.py b.py:1:1: E902 No such file or directory (os error 2)",
            "pytest $TESTS": "Exit code 4\nERROR: file or directory not found: t1.py t2.py",
            "mypy $SRC": "Exit code 2\nmypy: can't read file 'a.py b.py': No such file or directory",
        }
        for command, error in errors.items():
            with self.subTest(command=command):
                self.fire("PostToolUseFailure", command=command, error=error)
                self.assert_allowed(self.pre(command))

    def test_a_check_whose_redirect_opened_or_cannot_be_resolved_is_recorded(self):
        (self.work / "logs").mkdir()
        (self.work / "logs" / "ruff.log").write_text("")
        for command in (
            "ruff check a.py > logs/ruff.log 2>&1",
            "ruff check b.py > $LOG_DIR/ruff.log",
            "ruff check c.py 2>/dev/null",
        ):
            with self.subTest(command=command):
                self.fire("PostToolUseFailure", command=command, error="Exit code 1")
                self.assert_denied(self.pre(command))

    def test_a_check_whose_command_names_a_quoted_redirect_character_or_a_spaced_file_is_recorded(self):
        (self.work / "my log.txt").write_text("")
        for command in ('pytest -k "a > b"', 'ruff check . > "my log.txt" 2>&1'):
            with self.subTest(command=command):
                self.post(command)
                self.assert_denied(self.pre(command))

    def test_a_check_that_deletes_its_own_log_is_recorded(self):
        command = "ruff check . > /tmp/x.log; cat /tmp/x.log; rm /tmp/x.log"
        self.post(command)
        self.assert_denied(self.pre(command))

    def test_a_check_with_an_output_redirect_into_a_missing_folder_is_not_recorded(self):
        for command in ("ruff check . >> gone/x.log", "ruff check . 2> gone/x.log"):
            with self.subTest(command=command):
                self.post(command)
                self.assertEqual(self.run_records(), [])

    def test_a_check_that_writes_into_the_repo_is_still_capped(self):
        repo = self.make_committed_repo()
        outputs = {"ruff check . > check.log 2>&1": "check.log", "pytest -q": ".coverage"}
        for command, output in outputs.items():
            with self.subTest(command=command):
                self.assert_allowed(self.pre(command, cwd=repo))
                (repo / output).write_text("out\n")
                self.post(command, cwd=repo)
                self.assert_denied(self.pre(command, cwd=repo))

    def test_an_edit_made_while_a_check_in_a_repo_ran_allows_a_rerun(self):
        repo = self.make_committed_repo()
        self.assert_allowed(self.pre("pytest -q", cwd=repo))
        (repo / "check.log").write_text("out\n")
        self.assert_allowed(self.edit())
        self.post("pytest -q", cwd=repo)
        self.assert_allowed(self.pre("pytest -q", cwd=repo))

    def test_a_check_after_a_formatter_joined_by_a_semicolon_is_capped_after_its_own_run(self):
        command = "cargo fmt; cargo clippy"
        self.assert_allowed(self.pre(command))
        self.post(command)
        self.assert_denied(self.pre(command))

    def test_a_skipped_or_formatter_exempt_pre_leaves_no_start_mark_for_the_post(self):
        for exempt in ("pytest -q #skip-quality-cap", "prettier --write . && pytest -q"):
            with self.subTest(exempt=exempt):
                self.setUp()
                self.assert_allowed(self.pre("pytest -q"))
                self.assert_allowed(self.edit())
                self.assert_allowed(self.pre(exempt))
                self.assertEqual(self.state_files(), ["edits"])
                self.post("pytest -q")
                self.assert_denied(self.pre("pytest -q"))

    def test_an_edit_made_while_a_check_ran_allows_a_rerun(self):
        self.assert_allowed(self.pre("pytest -q"))
        self.assert_allowed(self.edit(agent_id="coder-1"))
        self.post("pytest -q")
        self.assert_allowed(self.pre("pytest -q"))
        self.post("pytest -q")
        self.assert_denied(self.pre("pytest -q"))

    def test_a_subagent_that_edits_after_the_sessions_run_runs_the_target_once_then_is_capped(self):
        for agent_id in ("coder-1", None):
            with self.subTest(agent_id=agent_id):
                agent = {"agent_id": agent_id} if agent_id else {}
                self.assert_allowed(self.pre("make test"))
                self.post("make test")
                self.assert_allowed(self.edit(**agent))
                self.assert_allowed(self.pre("make test", **agent))
                self.post("make test", **agent)
                self.assert_denied(self.pre("make test", **agent))

    def test_a_timeout_records_nothing(self):
        self.fire(
            "PostToolUseFailure",
            command="pytest",
            error="Exit code 143\n\nCommand timed out after 2m 0s",
            is_interrupt=False,
            tool_use_id="toolu_01",
            duration_ms=120000,
        )
        self.assertEqual(self.state_files(), [])
        self.assert_allowed(self.pre("pytest"))

    def test_a_failure_whose_output_quotes_the_timeout_text_is_still_recorded(self):
        self.fire(
            "PostToolUseFailure",
            command="pytest",
            is_interrupt=False,
            tool_use_id="toolu_01",
            duration_ms=900,
            error="Exit code 1\nFAILED test_runner.py::test_timeout - AssertionError: 'Command timed out after 5s'",
        )
        self.assert_denied(self.pre("pytest"))

    def test_a_command_not_found_records_nothing(self):
        for code in (126, 127):
            with self.subTest(code=code):
                self.fire(
                    "PostToolUseFailure",
                    command="ruff check src",
                    is_interrupt=False,
                    error=f"Exit code {code}\nzsh: command not found: ruff",
                )
                records = [name for name in self.state_files() if not name.endswith(".start")]
                self.assertEqual(records, [])
                self.assert_allowed(self.pre("ruff check src"))

    def test_a_missing_tool_line_without_an_exit_code_line_records_nothing(self):
        self.fire(
            "PostToolUseFailure", command="ruff check src", is_interrupt=False, error="zsh: command not found: ruff"
        )
        records = [name for name in self.state_files() if not name.endswith(".start")]
        self.assertEqual(records, [])
        self.assert_allowed(self.pre("ruff check src"))

    def test_an_exit_127_with_no_missing_tool_line_records_nothing(self):
        self.fire("PostToolUseFailure", command="ruff check src", is_interrupt=False, error="Exit code 127\n")
        records = [name for name in self.state_files() if not name.endswith(".start")]
        self.assertEqual(records, [])
        self.assert_allowed(self.pre("ruff check src"))

    def test_a_run_a_shell_parse_error_stopped_before_it_started_is_not_counted(self):
        command = 'pytest "tests/test_x.py'
        for error in ('Exit code 1\n(eval):1: unmatched "', "(eval):1: unmatched '"):
            with self.subTest(error=error):
                self.fire("PostToolUseFailure", command=command, error=error)
                self.assertEqual(self.run_records(), [])
                self.assert_allowed(self.pre(command))

    def test_a_failed_run_with_only_an_import_traceback_and_no_runner_summary_records_nothing(self):
        error = (
            'Exit code 2\nTraceback (most recent call last):\n  File "tests/test_x.py", line 1, in <module>\n'
            "    import requests_missing_dep\nModuleNotFoundError: No module named 'requests_missing_dep'"
        )
        self.fire("PostToolUseFailure", command="pytest tests/test_x.py", error=error)
        self.assertEqual(self.run_records(), [])
        self.assert_allowed(self.pre("pytest tests/test_x.py"))

    def test_a_failed_run_missing_a_repo_module_is_recorded_from_a_subfolder_of_the_repo(self):
        repo = self.make_repo()
        (repo / "localpkg").mkdir()
        (repo / "sub").mkdir()
        error = (
            'Exit code 2\nTraceback (most recent call last):\n  File "tests/test_x.py", line 1, in <module>\n'
            "    import localpkg.core\nModuleNotFoundError: No module named 'localpkg.core'"
        )
        self.fire("PostToolUseFailure", command="pytest tests/test_x.py", cwd=repo / "sub", error=error)
        self.assertEqual(len(self.run_records()), 1)
        self.assert_denied(self.pre("pytest tests/test_x.py", cwd=repo / "sub"))

    def test_a_failed_lint_run_with_findings_and_no_runner_summary_is_recorded(self):
        error = "Exit code 1\nsrc/a.py:3:80: E501 Line too long (120 > 100)\nFound 1 error."
        self.fire("PostToolUseFailure", command="ruff check src", error=error)
        self.assert_denied(self.pre("ruff check src"))

    def test_a_passing_summary_beside_a_cannot_start_line_is_recorded(self):
        error = "Exit code 2\n== 3 passed in 0.10s ==\nerror: Failed to spawn: `mypy`"
        self.fire("PostToolUseFailure", command="pytest tests && uv run mypy", error=error)
        self.assertEqual(len(self.run_records()), 1)
        self.assert_denied(self.pre("pytest tests"))

    def test_a_failed_run_with_a_runner_summary_is_recorded_beside_an_import_traceback_line(self):
        error = (
            "Exit code 1\nModuleNotFoundError: No module named 'requests_missing_dep'\n"
            "FAILED tests/test_x.py::test_a - AssertionError\n== 1 failed in 0.10s =="
        )
        self.fire("PostToolUseFailure", command="pytest tests/test_x.py", error=error)
        self.assert_denied(self.pre("pytest tests/test_x.py"))

    def test_a_failed_run_after_setup_steps_joined_by_newline_continuations_is_recorded(self):
        command = f"cd {self.work} &&\nsource env &&\nmake test"
        error = "Exit code 2\nFAILED tests/test_x.py::test_a - AssertionError\n== 1 failed in 0.10s =="
        self.fire("PostToolUseFailure", command=command, error=error)
        self.assert_denied(self.pre(command))

    def test_a_failed_run_after_a_backslash_newline_continuation_is_recorded(self):
        command = f"cd {self.work} && \\\npytest tests/test_x.py"
        error = "Exit code 1\nFAILED tests/test_x.py::test_a - AssertionError\n== 1 failed in 0.10s =="
        self.fire("PostToolUseFailure", command=command, error=error)
        self.assert_denied(self.pre(command))

    def test_an_interrupted_run_records_nothing(self):
        payload = {
            "hook_event_name": "PostToolUseFailure",
            "tool_name": "Bash",
            "session_id": "s1",
            "cwd": str(self.work),
            "tool_input": {"command": "pytest"},
            "is_interrupt": True,
            "error": "Exit code 1\n[Request interrupted by user for tool use]",
        }
        self.fire_raw(json.dumps(payload))
        self.assertEqual(self.state_files(), [])
        self.assert_allowed(self.pre("pytest"))

    def test_the_same_failure_without_the_interrupt_flag_is_recorded(self):
        self.fire(
            "PostToolUseFailure",
            command="pytest",
            is_interrupt=False,
            error="Exit code 1\n[Request interrupted by user for tool use]",
        )
        self.assert_denied(self.pre("pytest"))

    def test_a_run_ended_by_a_signal_is_not_recorded_and_the_rerun_is_allowed(self):
        for code in (129, 137, 144, 192):
            self.fire("PostToolUseFailure", command="pytest", error=f"Exit code {code}\nTerminated")
            self.assertEqual(self.run_records(), [])
            self.assert_allowed(self.pre("pytest"))

    def test_a_signal_exit_leaves_an_earlier_record_of_another_check_alone(self):
        self.fire("PostToolUseFailure", command="pytest", error="Exit code 1")
        self.assert_denied(self.pre("pytest"))
        self.fire("PostToolUseFailure", command="eslint .", error="Exit code 144")
        self.assert_allowed(self.pre("eslint ."))
        self.assert_denied(self.pre("pytest"))

    def test_a_plain_nonzero_exit_is_still_recorded(self):
        for code in (1, 2, 125, 128, 193, 255):
            self.fire("PostToolUseFailure", command="pytest", error=f"Exit code {code}\nFAILED")
            self.assert_denied(self.pre("pytest"))
            self.assert_allowed(self.edit())

    def test_exit_code_text_after_the_first_line_does_not_count_as_the_exit_status(self):
        self.fire("PostToolUseFailure", command="pytest", error="FAILED\nworker ended: Exit code 144")
        self.assert_denied(self.pre("pytest"))

    # only a check that ran is counted

    GATE = (
        "cargo fmt && (cargo fmt --check && cargo clippy --all-targets -- -D warnings && "
        "cargo test --all-targets --no-fail-fast && python3 -m unittest x) > log"
    )

    def test_check_behind_a_failed_and_chain_is_not_counted(self):
        self.fire("PostToolUseFailure", command=self.GATE, error="Exit code 1")
        self.assert_allowed(self.pre("cargo clippy --all-targets -- -D warnings"))
        self.assert_allowed(self.pre("cargo test --all-targets --no-fail-fast"))

    def test_first_check_of_a_failed_chain_is_counted(self):
        self.fire("PostToolUseFailure", command="pytest -q && eslint .", error="Exit code 1")
        self.assert_denied(self.pre("pytest -q"))
        self.assert_allowed(self.pre("eslint ."))

    def test_failed_check_after_cd_or_source_or_assignment_is_counted(self):
        for command in (
            f"cd {self.work} && pytest -q",
            "source .venv/bin/activate && pytest -q",
            ". .venv/bin/activate && pytest -q",
            "FOO=1 && pytest -q",
            f"cd {self.work} && source .venv/bin/activate && pytest -q",
        ):
            self.fire("PostToolUseFailure", command=command, error="Exit code 1")
            self.assert_denied(self.pre(command))
            self.assert_allowed(self.edit())

    def test_failed_check_behind_a_real_command_is_still_not_counted(self):
        self.fire("PostToolUseFailure", command="cd /x && make build && pytest -q", error="Exit code 1")
        self.assert_allowed(self.pre("pytest -q"))

    def test_formatter_after_a_check_does_not_exempt_the_check(self):
        self.post("npm test; prettier --write x")
        self.assert_denied(self.pre("npm test; prettier --write x"))
        self.assert_denied(self.pre("npm test"))
        self.assert_allowed(self.pre("prettier --write x && npm test"))

    def test_formatter_not_joined_to_the_check_by_and_does_not_exempt_it(self):
        self.post("npm test")
        for command in (
            "prettier --write x; npm test",
            "prettier --write x\nnpm test",
            "prettier --write x || npm test",
            "prettier --write x && echo done; npm test",
            "cargo fmt && cargo clippy; npm test",
        ):
            self.assert_denied(self.pre(command))

    def test_a_pipe_inside_an_and_chain_keeps_the_checks_behind_the_formatter(self):
        self.post("cargo clippy && cargo test")
        self.assert_allowed(self.pre("cargo fmt && cargo clippy 2>&1 | tail -50 && cargo test 2>&1 | tail -50"))
        self.assert_denied(self.pre("cargo fmt | cat && cargo clippy"))
        self.assert_denied(self.pre("cargo fmt && cargo clippy | tail -5; cargo test"))
        self.post("npm test")
        self.assert_denied(self.pre("prettier --write x | cat && npm test"))
        self.assert_denied(self.pre("prettier --write x | npm test"))

    def test_any_formatter_before_the_check_exempts_it(self):
        self.post("npm test")
        self.assert_allowed(self.pre("cargo fmt; prettier --write . && npm test"))
        self.assert_allowed(self.pre("prettier --write . && cargo fmt; prettier --write . && npm test"))
        self.assert_denied(self.pre("cargo fmt && prettier --write .; npm test"))

    def test_a_group_entered_through_and_keeps_its_checks_behind_the_formatter(self):
        self.post("cargo clippy && cargo test")
        self.assert_allowed(self.pre("cargo fmt && { cargo clippy; cargo test; }"))
        self.assert_allowed(self.pre("cargo fmt && (cargo clippy; cargo test)"))
        self.assert_denied(self.pre("cargo fmt && { cargo clippy; }; cargo test"))
        self.assert_denied(self.pre("cargo fmt; { cargo clippy; cargo test; }"))

    def test_a_formatter_that_an_or_can_skip_does_not_exempt_the_check(self):
        self.post("npm test")
        self.assert_denied(self.pre("true || prettier --write . && npm test"))
        self.assert_denied(self.pre("make build && echo x || prettier --write . && npm test"))
        self.assert_allowed(self.pre("true || echo x; prettier --write . && npm test"))
        self.assert_allowed(self.pre("true || echo x\nprettier --write . && npm test"))

    def test_a_lone_ampersand_does_not_join_the_formatter_to_the_check(self):
        self.post("npm test")
        self.assert_denied(self.pre("prettier --write x & npm test"))
        self.assert_denied(self.pre("prettier --write x && echo x & npm test"))

    def test_a_check_sent_to_the_background_is_not_recorded(self):
        self.post("npm test &")
        self.assert_allowed(self.pre("npm test"))
        self.post("pytest -q && eslint . &")
        self.assert_allowed(self.pre("pytest -q"))
        self.post("pytest -q & eslint .")
        self.assert_allowed(self.pre("pytest -q"))
        self.assert_denied(self.pre("eslint ."))

    def test_stderr_redirects_and_pipe_stderr_are_not_a_lone_ampersand(self):
        self.post("pytest -q 2>&1 | tail -5")
        self.assert_denied(self.pre("pytest -q"))
        (self.work / "c.log").write_text("")
        for command in ("eslint . &> c.log", "mypy src |& tail -5"):
            self.post(command)
            self.assert_denied(self.pre(command))

    def test_checks_of_a_passing_and_chain_are_all_counted(self):
        self.post("pytest -q && eslint . && mypy src")
        for command in ("pytest -q", "eslint .", "mypy src"):
            self.assert_denied(self.pre(command))

    def test_passing_gate_in_a_subshell_counts_its_checks_with_clean_keys(self):
        self.post(self.GATE)
        reason = self.assert_denied(self.pre("cargo clippy --all-targets -- -D warnings"))
        self.assertTrue(reason.startswith(DENY_START + "cargo clippy --all-targets -- -D warnings' already ran"))
        self.assert_denied(self.pre("cargo test --all-targets --no-fail-fast"))

    def test_check_behind_or_is_not_counted_after_success(self):
        self.post("pytest -q || eslint .")
        self.assert_denied(self.pre("pytest -q"))
        self.assert_allowed(self.pre("eslint ."))

    def test_checks_joined_by_semicolon_and_pipe_are_counted_after_failure(self):
        self.fire("PostToolUseFailure", command="pytest -q; eslint . | tail -3", error="Exit code 1")
        self.assert_denied(self.pre("pytest -q"))
        self.assert_denied(self.pre("eslint ."))

    # changes made by git itself

    def git(self, repo, *args):
        subprocess.run(
            ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", *args],
            check=True,
            capture_output=True,
        )

    def make_committed_repo(self):
        repo = self.make_repo()
        self.git(repo, "commit", "-q", "-m", "first")
        return repo

    def test_commit_made_by_git_between_runs_allows_a_rerun(self):
        repo = self.make_committed_repo()
        self.post("cargo test", cwd=repo)
        self.assert_denied(self.pre("cargo test", cwd=repo))
        time.sleep(0.05)
        (repo / "tracked.py").write_text("merged\n")
        self.git(repo, "commit", "-q", "-am", "merge-like change")
        self.assert_allowed(self.pre("cargo test", cwd=repo))

    def test_branch_switch_between_runs_allows_a_rerun(self):
        repo = self.make_committed_repo()
        self.git(repo, "checkout", "-q", "-b", "other")
        (repo / "tracked.py").write_text("other\n")
        self.git(repo, "commit", "-q", "-am", "other")
        self.git(repo, "checkout", "-q", "-")
        self.post("cargo test", cwd=repo)
        time.sleep(0.05)
        self.git(repo, "merge", "-q", "--no-ff", "-m", "merge", "other")
        self.assert_allowed(self.pre("cargo test", cwd=repo))

    def test_same_tree_in_a_committed_repo_is_still_a_repeat(self):
        repo = self.make_committed_repo()
        (repo / "tracked.py").write_text("dirty\n")
        (repo / "new.py").write_text("n\n")
        self.post("cargo test", cwd=repo)
        self.assert_denied(self.pre("cargo test", cwd=repo))
        self.assert_denied(self.pre("cargo test", cwd=repo))
        (repo / "tracked.py").write_text("changed before the next run\n")
        time.sleep(0.05)
        self.post("pytest", cwd=repo)
        self.assert_denied(self.pre("pytest", cwd=repo))

    def test_git_failure_after_a_recorded_fingerprint_allows(self):
        repo = self.make_committed_repo()
        self.post("cargo test", cwd=repo)
        self.assert_denied(self.pre("cargo test", cwd=repo))
        shutil.rmtree(repo / ".git")
        self.assert_allowed(self.pre("cargo test", cwd=repo))

    # scoped cargo test

    def test_a_cargo_test_scoped_to_a_named_target_is_never_a_repeat(self):
        for command in (
            "cargo test --lib",
            "cargo test --doc",
            "cargo test --test api",
            "cargo test --test=api",
            "cargo test --bin tool",
            "cargo test parses_header",
            "cargo test -p core --lib",
            "cargo test --lib -- --nocapture",
            "cargo fmt --check && cargo test --lib",
        ):
            self.post(command)
            self.assert_allowed(self.pre(command))

    def test_an_unscoped_cargo_test_is_still_a_repeat(self):
        for command in (
            "cargo test",
            "cargo test --workspace",
            "cargo test --workspace --lib",
            "cargo test -p core",
            "cargo test --all-targets",
            "cargo test -- --nocapture",
        ):
            self.post(command)
            self.assert_denied(self.pre(command))

    def test_a_format_check_alone_is_never_a_repeat(self):
        self.post("cargo fmt --check")
        self.assert_allowed(self.pre("cargo fmt --check"))

    # help probes

    def test_a_help_probe_is_never_denied_and_never_recorded(self):
        for command in (
            "cargo test --help",
            "pytest -h",
            "vitest --help",
            "pytest --version",
            "mypy -V",
            "pytest -k foo -h",
        ):
            self.post(command)
            self.assertEqual(self.state_files(), [], command)
            self.assert_allowed(self.pre(command))

    def test_a_help_probe_after_a_recorded_run_of_the_same_check_is_allowed(self):
        self.post("cargo test")
        self.post("pytest")
        self.assert_allowed(self.pre("cargo test --help"))
        self.assert_allowed(self.pre("pytest -h"))
        self.assert_denied(self.pre("cargo test"))
        self.assert_denied(self.pre("pytest"))

    def test_a_help_flag_of_another_step_does_not_make_the_check_a_help_probe(self):
        self.post("pytest tests")
        self.assert_denied(self.pre("pytest tests && grep -h x f"))
        self.assert_denied(self.pre("grep -h x f; pytest tests"))
        self.post("pytest tests && grep -h x f")
        self.assertEqual(len(self.state_files()), 1)

    def test_h_inside_another_flag_or_a_quoted_value_is_not_a_help_probe(self):
        for command in ("pytest --headed", "pytest -rh", "pytest -k 'a -h'"):
            self.post(command)
            self.assert_denied(self.pre(command))

    # deliberate repeats in a for loop

    def test_a_for_loop_repeat_is_allowed_and_recorded_so_a_plain_rerun_is_denied(self):
        self.post("pytest tests/x.py")
        self.assert_allowed(self.pre("for i in 1 2 3; do pytest tests/x.py; done"))
        self.post("for i in 1 2 3; do pytest tests/x.py; done")
        self.assert_denied(self.pre("pytest tests/x.py"))
        self.assert_allowed(self.pre("for i in 1 2 3; do pytest tests/x.py; done"))

    def test_a_for_loop_run_is_recorded_when_nothing_ran_before(self):
        self.post("for i in $(seq 3); do cargo test; done")
        self.assert_denied(self.pre("cargo test"))

    def test_a_for_loop_over_a_seq_substitution_repeats_a_check(self):
        self.post("cargo test")
        self.assert_allowed(self.pre("for i in $(seq 3); do cargo test; done"))
        self.assert_allowed(self.pre("for i in 1 2\ndo\n  cargo test\ndone"))
        self.assert_allowed(self.pre("for i in 1 2; do cargo test 2>&1 | tail -3; done"))

    # a run whose output was cut by tail, head, grep or rg

    def test_a_check_piped_to_tail_is_allowed_once_more_redirected_to_a_file(self):
        ruff = "ruff check a.py b.py c.py"
        self.post(ruff + " 2>&1 | tail -2")
        self.assert_denied(self.pre(ruff))
        for redirected in (
            ruff + " > /tmp/check.log 2>&1",
            ruff + " &> /tmp/check.log",
            ruff + " >> out.log",
            ruff + " 2>&1 | tee /tmp/check.log | tail -5",
        ):
            with self.subTest(command=redirected):
                self.assert_allowed(self.pre(redirected))
        (self.work / "check.log").write_text("")
        self.post(ruff + " > check.log 2>&1")
        self.assert_denied(self.pre(ruff + " > check.log 2>&1"))

    def test_head_and_grep_cut_the_output_too(self):
        for index, cut in enumerate(("| head -20", "| grep -c error", "2>&1 | grep -E 'E[0-9]+'")):
            with self.subTest(cut=cut):
                command = f"pytest tests/t{index}.py"
                self.post(f"{command} {cut}")
                self.assert_allowed(self.pre(f"{command} > /tmp/check.log 2>&1"))

    def test_rg_cuts_the_output_too(self):
        cuts = (
            ("pytest tests/r0.py", "| rg '^(Ran|OK|FAILED)'"),
            ("pytest tests/r1.py", "2>&1 | rg -A 3 FAILED"),
            ("pytest tests/r2.py", "| rg"),
            ("python3 -m unittest discover -s tests", "2>&1 | rg '^(Ran|OK|FAILED)'"),
        )
        for command, cut in cuts:
            with self.subTest(command=command, cut=cut):
                self.post(f"{command} {cut}")
                self.assert_allowed(self.pre(f"{command} > /tmp/check.log 2>&1"))
                reason = self.assert_denied(self.pre(command))
                self.assertIn("tail, head, grep or rg", reason)
                self.assertIn("no tail, head, grep or rg after it", reason)

    def test_a_cut_run_still_denies_a_rerun_that_does_not_keep_the_output(self):
        self.post("pytest -q | tail -3")
        for command in (
            "pytest -q",
            "pytest -q | tail -50",
            "pytest -q 2> err.log",
            "pytest -q > /dev/null",
            "pytest -q >&2",
        ):
            with self.subTest(command=command):
                self.assert_denied(self.pre(command))

    def test_a_run_kept_in_a_file_before_the_filter_is_not_cut(self):
        self.post("pytest -q 2>&1 | tee /tmp/check.log | tail -3")
        self.assert_denied(self.pre("pytest -q > /tmp/check.log 2>&1"))

    def test_the_cut_deny_names_a_form_the_cap_then_allows(self):
        (self.work / "sub").mkdir()
        self.post("cd sub && npm test 2>&1 | tail -2", cwd=self.work)
        reason = self.assert_denied(self.pre("cd sub && npm test", cwd=self.work))
        self.assertIn("`<check> > /tmp/check.log 2>&1`", reason)
        for typed in ("cd sub && npm test", "npx eslint .", "FOO=1 pytest -q"):
            with self.subTest(typed=typed):
                self.post(typed + " 2>&1 | tail -3", cwd=self.work)
                self.assert_allowed(self.pre(typed + " > /tmp/check.log 2>&1", cwd=self.work))

    def test_the_cut_deny_never_suggests_a_command_cut_inside_a_substitution(self):
        cut_run = "ruff check $(git diff --name-only | grep py) | grep -c E"
        self.post(cut_run)
        reason = self.assert_denied(self.pre(cut_run))
        self.assertNotIn("--name-only > /tmp/check.log", reason)
        self.assertIn("rather than built by a `$( )` substitution", reason)

    def test_the_plain_deny_suggests_only_forms_the_cap_allows(self):
        self.post("pytest -q")
        reason = self.assert_denied(self.pre("pytest -q"))
        self.assertIn(
            "fix every failure in one batch, then run it once more with its output redirected to /tmp/check.log", reason
        )
        self.assertIn("one loop over two or more values, `for i in 1 2 3; do <check>; done`", reason)
        self.assert_allowed(self.pre("for i in 1 2 3; do pytest -q; done"))
        self.edit()
        self.assert_allowed(self.pre("pytest -q > /tmp/check.log 2>&1"))

    def test_a_while_or_until_loop_is_still_capped(self):
        self.post("pytest tests/x.py")
        self.assert_denied(self.pre("while true; do pytest tests/x.py; done"))
        self.assert_denied(self.pre("until false; do pytest tests/x.py; done"))

    def test_a_check_outside_a_for_loop_is_still_capped(self):
        self.post("pytest tests/x.py")
        self.assert_denied(self.pre("true; pytest tests/x.py"))
        self.assert_denied(self.pre("if true; then pytest tests/x.py; fi"))
        self.assert_denied(self.pre("for i in 1 2; do echo $i; done; pytest tests/x.py"))
        self.assert_denied(self.pre("for i in 1 2; do while true; do pytest tests/x.py; done; done"))

    def test_a_for_loop_over_one_value_is_still_capped(self):
        self.post("pytest tests/x.py")
        for values in ("1", "$(seq 1)", "{1..1}", "$(seq 3 3)"):
            self.assert_denied(self.pre(f"for i in {values}; do pytest tests/x.py; done"))
        for values in ("{1..3}", "$(seq 1 3)"):
            self.assert_allowed(self.pre(f"for i in {values}; do pytest tests/x.py; done"))

    # formatters that write

    def test_command_with_a_writing_formatter_is_never_a_repeat(self):
        self.post("cargo clippy && cargo test")
        for command in (
            "cargo fmt && cargo clippy",
            "prettier --write . && eslint . && cargo test",
            "ruff format . && cargo test",
            "cargo fmt && cargo clippy && cargo test",
        ):
            self.assert_allowed(self.pre(command))

    def test_read_only_formatter_run_is_still_a_repeat(self):
        self.post("cargo clippy")
        self.assert_denied(self.pre("cargo fmt --check && cargo clippy"))
        self.assert_denied(self.pre("prettier --check . && cargo clippy"))
        self.assert_denied(self.pre("ruff format --check . && cargo clippy"))

    def test_a_git_call_that_rewrites_the_tree_counts_as_an_edit(self):
        self.post("ruff check .")
        for command in (
            "git merge --ff-only topic && ruff check .",
            "git pull && ruff check .",
            "git checkout topic && ruff check .",
            "git reset HEAD~1 && ruff check .",
            "git -C . merge --ff-only topic && ruff check .",
            "git switch topic && ruff check .",
            "git rebase main && ruff check .",
            "git -c rebase.autostash=true pull && ruff check .",
            "git --git-dir /x merge topic && ruff check .",
            "git restore . && ruff check .",
            "git cherry-pick abc && ruff check .",
            "git revert abc && ruff check .",
            "git am p.patch && ruff check .",
            "git apply p.diff && ruff check .",
            "git clean -fd && ruff check .",
            "git rm f && ruff check .",
            "git mv a b && ruff check .",
        ):
            with self.subTest(command=command):
                self.assert_allowed(self.pre(command))
        self.post("git merge --ff-only topic")
        self.assert_allowed(self.pre("ruff check ."))
        self.post("ruff check .")
        self.assert_denied(self.pre("git status && ruff check ."))
        self.assert_denied(self.pre("git log --merges && ruff check ."))

    def test_formatter_run_resets_the_cap_for_other_checks_but_not_its_own_checks(self):
        self.post("pytest")
        self.post("cargo fmt && cargo clippy")
        self.assert_allowed(self.pre("pytest"))
        self.assert_denied(self.pre("cargo clippy"))

    def test_full_gate_after_formatter_and_failed_run_is_allowed(self):
        self.post("cargo clippy --all-targets -- -D warnings")
        self.fire("PostToolUseFailure", command=self.GATE, error="Exit code 1")
        self.assert_allowed(self.pre(self.GATE))

    # changes the Write/Edit hook never saw

    def make_repo(self):
        repo = self.tmp / "repo"
        repo.mkdir()
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        (repo / "tracked.py").write_text("a\n")
        subprocess.run(["git", "-C", str(repo), "add", "tracked.py"], check=True)
        return repo

    def test_shell_modified_file_since_run_allows_rerun(self):
        repo = self.make_repo()
        self.post("pytest", cwd=repo)
        self.assert_denied(self.pre("pytest", cwd=repo))
        time.sleep(0.05)
        (repo / "tracked.py").write_text("b\n")
        self.assert_allowed(self.pre("pytest", cwd=repo))

    def test_new_untracked_file_since_run_allows_rerun(self):
        repo = self.make_repo()
        self.post("pytest", cwd=repo)
        time.sleep(0.05)
        (repo / "fresh.py").write_text("b\n")
        self.assert_allowed(self.pre("pytest", cwd=repo))

    def test_deleted_tracked_file_changes_the_tree_and_allows(self):
        repo = self.make_repo()
        self.post("pytest", cwd=repo)
        time.sleep(0.05)
        (repo / "tracked.py").unlink()
        self.assert_allowed(self.pre("pytest", cwd=repo))

    # environment and robustness

    def test_skip_hooks_env_does_nothing_at_all(self):
        self.assert_allowed(self.fire("PostToolUse", command="pytest", env_extra={"CLAUDE_SKIP_HOOKS": "1"}))
        self.assertFalse(self.state_root.exists())

    def test_unparseable_or_empty_input_exits_zero_silently(self):
        for stdin in ("not json", "[1]", "{", ""):
            self.assert_allowed(self.fire_raw(stdin))

    def test_old_state_is_pruned_and_fresh_state_kept(self):
        old = self.state_root / "old-session"
        old.mkdir(parents=True)
        (old / "run-1").write_text("")
        stale = time.time() - 5 * 86400
        os.utime(str(old / "run-1"), (stale, stale))
        os.utime(str(old), (stale, stale))
        recent = self.state_root / "recent"
        recent.mkdir()
        (recent / "run-2").write_text("")
        self.edit()
        self.assertFalse(old.exists())
        self.assertTrue((recent / "run-2").exists())

    def test_state_dir_creation_failure_fails_open(self):
        (self.home / ".claude").write_text("a file, not a directory")
        self.assert_allowed(self.pre("pytest"))

    def test_internal_error_fails_closed_only_on_pre_bash(self):
        payload = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "session_id": "s1", "tool_input": "oops"}
        reason = self.assert_denied(self.fire_raw(json.dumps(payload)))
        self.assertEqual(
            reason,
            "[quality-check-cap] internal error (exit 5) — failing closed. Stop retrying: a "
            "subagent hands the failure to its caller, and the main session tells the user.",
        )
        payload["hook_event_name"] = "PostToolUse"
        finished = self.fire_raw(json.dumps(payload))
        self.assertEqual((finished.returncode, finished.stdout), (5, ""))

    def test_ruff_check_fix_counts_as_editing_files_before_ruff_check(self):
        self.assert_allowed(self.pre("ruff check x"))
        self.post("ruff check x")
        self.assert_allowed(self.pre("ruff check --fix x && ruff check x"))


if __name__ == "__main__":
    unittest.main()
