"""Checks for full_check.py, the review loop's full check under a time limit.

Set FULL_CHECK_SCRIPT to run against another copy, such as a staged one."""
import contextlib
import io
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

import fake_gh
import suites_setting_file
import toolkit_paths

SCRIPT = pathlib.Path(os.environ.get("FULL_CHECK_SCRIPT") or toolkit_paths.REVIEW_DIR / "full_check.py")
sys.path.insert(0, str(SCRIPT.parent))
import full_check  # noqa: E402

sys.path.insert(0, str(toolkit_paths.LIB_DIR))
sys.path.insert(0, str(toolkit_paths.CODE_DIR))
import check_parts  # noqa: E402
import expected_red  # noqa: E402
import full_check_receipt  # noqa: E402
import github_run  # noqa: E402
import linked_installs  # noqa: E402
import memory_cap_scope  # noqa: E402
import process_group  # noqa: E402
import reviewed_tree  # noqa: E402
import suites_on_github  # noqa: E402
from systemd_scope import systemd_scope_works  # noqa: E402

# A command that prints a test runner's own summary line.
PASSING_SUITE = "echo '3 passed in 0.1s'"


class FullCheckTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.repo = pathlib.Path(scratch.name)
        self.log = self.repo / "review-gate.log"

    def declare_check(self, command, claude_md=None):
        # The runner runs only the repo's declared Quality check. A command with a backtick cannot sit in the line, so
        # it goes in a script the line runs.
        # With command None, or a claude_md that already has a Quality check line, no line is added.
        claude_md = claude_md or ""
        if command is not None and "Quality check:" not in claude_md:
            if "`" in command:
                (self.repo / "declared-check.sh").write_text(command + "\n")
                command = "sh declared-check.sh"
            claude_md += f"\nQuality check: `{command}`\n"
        (self.repo / "CLAUDE.md").write_text(claude_md)

    def check(self, command, claude_md=None, timeout=None, env=None):
        self.declare_check(command, claude_md)
        argv = [sys.executable, "-B", str(SCRIPT), str(self.repo), "--log", str(self.log)]
        if timeout is not None:
            argv += ["--timeout", str(timeout)]
        return subprocess.run(argv, capture_output=True, text=True, timeout=60, env=env)

    def pyenv_root_with_a_python3_shim(self):
        pyenv_root = self.repo / "pyenv-root"
        shim = pyenv_root / "shims" / "python3"
        shim.parent.mkdir(parents=True)
        shim.write_text("#!/bin/sh\necho pinned python3\n")
        shim.chmod(0o755)
        return pyenv_root

    def test_a_repo_with_a_python_version_file_runs_python3_through_the_pyenv_shims(self):
        (self.repo / ".python-version").write_text("3.12.4\n")
        pyenv_root = self.pyenv_root_with_a_python3_shim()

        completed = self.check("python3", env={**os.environ, "PYENV_ROOT": str(pyenv_root)})

        self.assertEqual(completed.stdout.splitlines()[0], "full check: unverified (exit 0, no test result shown)",
                         completed.stdout)
        self.assertEqual(self.log.read_text(), "pinned python3\n")

    def test_a_linked_worktree_runs_the_check_with_the_version_the_main_checkout_pins(self):
        main_checkout = self.repo / "main"
        linked = self.repo / "linked"
        subprocess.run(["git", "init", "-q", str(main_checkout)], check=True)
        subprocess.run(["git", "-C", str(main_checkout), "-c", "user.name=t", "-c", "user.email=t@t", "commit",
                        "-q", "--allow-empty", "-m", "base"], check=True)
        subprocess.run(["git", "-C", str(main_checkout), "worktree", "add", "-q", str(linked)], check=True)
        (main_checkout / ".python-version").write_text("3.12.4\n")
        self.repo = linked

        completed = self.check('echo "version=$PYENV_VERSION"')

        self.assertIn("version=3.12.4", completed.stdout + self.log.read_text())

    def test_a_repo_with_no_python_version_file_keeps_the_path_as_it_is(self):
        pyenv_root = self.pyenv_root_with_a_python3_shim()

        self.check("command -v python3", env={**os.environ, "PYENV_ROOT": str(pyenv_root)})

        self.assertNotIn(str(pyenv_root), self.log.read_text())

    def missing_module_check(self, module):
        return self.check(f"echo \"ModuleNotFoundError: No module named '{module}'\"; exit 1")

    def test_a_missing_declared_module_is_an_environment_gap_not_a_failure(self):
        (self.repo / "requirements-dev.txt").write_text("# dev tools\n-r requirements.txt\nruff==0.6.9\n")

        completed = self.missing_module_check("ruff")

        self.assertEqual(completed.returncode, 0, completed.stdout)
        self.assertEqual(completed.stdout.splitlines()[0],
                         "full check: not run (environment gap: No module named 'ruff')")

    def collide_times(self, collisions):
        # A check that prints a test-database collision and exits 1 for its first `collisions` runs, then passes.
        counter = self.repo / "runs"
        text = 'django.db.utils.OperationalError: database "test_app" is being accessed by other users'
        return (f'echo x >> "{counter}"; if [ "$(wc -l < "{counter}")" -le {collisions} ]; '
                f"then echo '{text}'; exit 1; fi; echo '3 passed in 0.1s'")

    def test_a_collision_that_passes_on_the_retry_is_a_pass_after_one_wait(self):
        with mock.patch.object(full_check.collision_retry, "wait_out_collision") as wait:
            result, _tail, _details = full_check.run(self.repo, self.collide_times(1), self.log, 120, receipt=False)

        self.assertEqual(full_check.PASSED, result)
        wait.assert_called_once_with()

    def test_a_second_collision_is_a_setup_fault_naming_the_collision_and_the_fix_not_a_failure(self):
        with mock.patch.object(full_check.collision_retry, "wait_out_collision") as wait:
            result, _tail, _details = full_check.run(self.repo, self.collide_times(5), self.log, 120, receipt=False)

        wait.assert_called_once_with()
        self.assertEqual(2, len((self.repo / "runs").read_text().splitlines()))
        self.assertTrue(full_check.is_setup_fault_result(result), result)
        self.assertIn("test database collision", result)
        self.assertIn("gate-env.json", result)
        self.assertFalse(full_check.is_failure(result), result)

    def test_a_collided_part_does_not_hide_a_real_failure_in_another_part(self):
        text = 'django.db.utils.OperationalError: database "test_app" is being accessed by other users'
        collided = ("python", [f"echo '{text}'; (exit 1)"])
        failing = ("package", ["echo 'FAIL: test_x (a.B)'; (exit 1)"])
        joined = check_parts.join_parts([collided, failing])

        with mock.patch.object(full_check.collision_retry, "wait_out_collision"):
            result, _tail, _details = full_check.run(self.repo, joined, self.log, 120, receipt=False)

        self.assertTrue(full_check.is_failure(result), result)

    def test_a_repos_own_failed_step_line_does_not_count_as_failed_parts(self):
        own_summary = "echo 'FAILED: lint duplicate-check'; "

        with mock.patch.object(full_check.collision_retry, "wait_out_collision"):
            result, _tail, _details = full_check.run(self.repo, own_summary + self.collide_times(5), self.log, 120,
                                                     receipt=False)

        self.assertTrue(full_check.is_setup_fault_result(result), result)

    def test_a_collision_with_too_little_time_left_for_a_retry_is_not_retried(self):
        with mock.patch.object(full_check.collision_retry, "wait_out_collision") as wait:
            result, _tail, _details = full_check.run(self.repo, self.collide_times(1), self.log,
                                                     full_check.collision_retry.MIN_COMMAND_SECONDS + 10, receipt=False)

        wait.assert_not_called()
        self.assertEqual(1, len((self.repo / "runs").read_text().splitlines()))
        self.assertTrue(full_check.is_setup_fault_result(result), result)

    def test_collision_text_on_an_exit_0_run_is_a_pass_with_no_wait(self):
        text = 'OperationalError: database "test_app" is being accessed by other users'
        command = f"echo '{text}'; echo '3 passed in 0.1s'"

        with mock.patch.object(full_check.collision_retry, "wait_out_collision") as wait:
            result, _tail, _details = full_check.run(self.repo, command, self.log, 60, receipt=False)

        wait.assert_not_called()
        self.assertEqual(full_check.PASSED, result)

    def test_an_ordinary_failure_is_not_retried(self):
        with mock.patch.object(full_check.collision_retry, "wait_out_collision") as wait:
            result, _tail, _details = full_check.run(self.repo, "echo 'FAIL: test_x (a.T)'; exit 1", self.log, 60,
                                                     receipt=False)

        wait.assert_not_called()
        self.assertEqual("failed (exit 1)", result)

    def test_a_missing_declared_module_is_reported_ahead_of_a_setup_fault_marker(self):
        (self.repo / "requirements-dev.txt").write_text("ruff==0.6.9\n")

        completed = self.check("echo \"ModuleNotFoundError: No module named 'ruff'\"; "
                               "echo ERR_PNPM_NO_IMPORTER_MANIFEST_FOUND; exit 1")

        self.assertEqual(completed.stdout.splitlines()[0],
                         "full check: not run (environment gap: No module named 'ruff')")

    def test_a_missing_tool_is_an_environment_gap_naming_the_tool_not_a_failure(self):
        completed = self.check("echo 'bash: pipenv: command not found'; exit 127")

        self.assertEqual(completed.returncode, 0, completed.stdout)
        self.assertEqual(completed.stdout.splitlines()[0],
                         "full check: not run (environment gap: pipenv not found on PATH)")
        self.assertNotIn("summary:", completed.stdout)

    def test_a_part_exiting_127_still_runs_the_other_part_and_the_result_shows_both(self):
        gap = "sh -c \"echo 'bash: pipenv: command not found'; exit 127\""
        command = check_parts.join_parts([("package", [PASSING_SUITE]), ("python", [gap])])
        # Backend first, so a join that stops at the first failure would skip the frontend part.
        reversed_command = check_parts.join_parts([("python", [gap]), ("package", [PASSING_SUITE])])

        for joined in (command, reversed_command):
            with self.subTest(command=joined):
                completed = self.check(joined)

                lines = completed.stdout.splitlines()
                self.assertEqual("full check: not run (environment gap: pipenv not found on PATH)", lines[0])
                self.assertIn("summary: 3 passed in 0.1s", completed.stdout)
                self.assertIn("FAILED PARTS: python", self.log.read_text())

    def test_a_failed_part_keeps_its_exit_code_in_the_joined_command(self):
        joined = check_parts.join_parts([("package", ["echo 'FAIL: test_x (a.B)'; (exit 1)"]),
                                             ("python", [PASSING_SUITE])])

        completed = self.check(joined)

        self.assertEqual("full check: failed (exit 1)", completed.stdout.splitlines()[0])
        self.assertIn("FAILED PARTS: package", completed.stdout)

    def test_a_failed_part_is_not_hidden_by_another_part_that_hits_an_environment_gap(self):
        failing = ("package", ["echo 'Tests  1 failed | 3 passed'; (exit 1)"])
        missing_tool = ("python", ["sh -c \"echo 'bash: pipenv: command not found'; exit 127\""])
        missing_module = ("python", ["echo \"ModuleNotFoundError: No module named 'ruff'\"; (exit 1)"])
        (self.repo / "requirements.txt").write_text("ruff==0.6.9\n")

        for gap_part in (missing_tool, missing_module):
            for parts in ([failing, gap_part], [gap_part, failing]):
                with self.subTest(parts=parts):
                    completed = self.check(check_parts.join_parts(parts))

                    self.assertEqual("full check: failed (exit 1)", completed.stdout.splitlines()[0])
                    self.assertEqual(1, completed.returncode)

    def test_a_part_with_two_missing_modules_does_not_hide_another_part_that_failed_for_real(self):
        (self.repo / "requirements.txt").write_text("ruff==0.6.9\nblack==24.1\n")
        two_gaps = ("python", ["echo \"ModuleNotFoundError: No module named 'ruff'\"; "
                               "echo \"ModuleNotFoundError: No module named 'black'\"; (exit 1)"])
        real_failure = ("package", ["echo 'Tests  1 failed | 3 passed'; (exit 1)"])

        for parts in ([two_gaps, real_failure], [real_failure, two_gaps]):
            with self.subTest(parts=[name for name, _ in parts]):
                completed = self.check(check_parts.join_parts(parts))

                self.assertEqual("full check: failed (exit 1)", completed.stdout.splitlines()[0])

    def commit_two_parts_and_touch_the_frontend(self):
        # A repo with a package part and a python part committed, and an uncommitted change in the package part.
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)
        (self.repo / "package.json").write_text('{"scripts": {"lint": "eslint ."}}')
        (self.repo / "pytest.ini").write_text("[pytest]\naddopts = -q\n")
        subprocess.run(["git", "-C", str(self.repo), "add", "-A"], check=True)
        subprocess.run(["git", "-C", str(self.repo), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q",
                        "-m", "parts"], check=True)
        (self.repo / "app.js").write_text("1\n")

    def test_the_cli_narrows_the_check_to_the_parts_the_diff_touches(self):
        self.commit_two_parts_and_touch_the_frontend()
        argv = [sys.executable, "-B", str(SCRIPT), str(self.repo), "--log", str(self.log), "--base", "HEAD",
                "--", "npm run lint"]

        completed = subprocess.run(argv, capture_output=True, text=True, timeout=60)

        self.assertIn("command: npm run lint", completed.stdout.splitlines())
        self.assertNotIn("the handed command is not run", completed.stderr)
        started, _rest = full_check_receipt.latest_run(self.repo)
        self.assertEqual("npm run lint", started["configured"])

    def test_resolved_check_runs_only_the_parts_the_diff_touches(self):
        self.commit_two_parts_and_touch_the_frontend()

        self.assertEqual("npm run lint", full_check.resolved_check(self.repo, base="HEAD").command)
        self.assertIn("pytest", full_check.resolved_check(self.repo).command)
        self.assertIn("npm run lint", full_check.resolved_check(self.repo).command)

    def test_a_deleted_python_module_next_to_a_frontend_edit_keeps_the_python_part(self):
        self.commit_two_parts_and_touch_the_frontend()
        (self.repo / "mod.py").write_text("x = 1\n")
        subprocess.run(["git", "-C", str(self.repo), "add", "-A"], check=True)
        subprocess.run(["git", "-C", str(self.repo), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q",
                        "-m", "module"], check=True)
        (self.repo / "mod.py").unlink()
        (self.repo / "app.js").write_text("2\n")

        command = full_check.resolved_check(self.repo, base="HEAD").command

        self.assertIn("pytest", command)
        self.assertIn("npm run lint", command)

    def test_two_127_parts_read_as_an_environment_gap(self):
        pnpm = ("package", ["sh -c \"echo 'bash: pnpm: command not found'; exit 127\""])
        pipenv = ("python", ["sh -c \"echo 'bash: pipenv: command not found'; exit 127\""])

        completed = self.check(check_parts.join_parts([pnpm, pipenv]))

        self.assertEqual("full check: not run (environment gap: pnpm not found on PATH)",
                         completed.stdout.splitlines()[0])

    def test_a_declared_module_part_and_a_127_part_read_as_an_environment_gap(self):
        (self.repo / "requirements.txt").write_text("ruff==0.6.9\n")
        missing_module = ("package", ["echo \"ModuleNotFoundError: No module named 'ruff'\"; (exit 1)"])
        missing_tool = ("python", ["sh -c \"echo 'bash: pipenv: command not found'; exit 127\""])

        for parts in ([missing_module, missing_tool], [missing_tool, missing_module]):
            with self.subTest(parts=parts):
                completed = self.check(check_parts.join_parts(parts))

                self.assertEqual("full check: not run (environment gap: No module named 'ruff')",
                                 completed.stdout.splitlines()[0])

    def test_run_records_the_command_narrowed_to_the_parts_the_diff_touches(self):
        self.commit_two_parts_and_touch_the_frontend()
        narrowed_check = full_check.configured_check_command(self.repo, "HEAD")

        full_check.run(self.repo, narrowed_check, self.log, 60, base="HEAD")

        started, _rest = full_check_receipt.latest_run(self.repo)
        self.assertEqual("npm run lint", started["command"])
        self.assertEqual("npm run lint", started["configured"])

    def test_expected_red_naming_one_step_of_a_two_part_discovered_check_leaves_out_that_step(self):
        self.commit_two_parts_and_touch_the_frontend()
        (self.repo / "plan.md").write_text(
            "## Phase Status\n\n- [ ] Phase 1: Totals (risk: low)\n- [ ] Phase 2: Audit (risk: low)\n\n"
            "## Phase 1: Totals\n\nExpected red: `npm run lint` until Phase 2\n\n## Phase 2: Audit\n")
        whole_check = full_check.configured_check_command(self.repo)

        command, left_out = full_check.phase_check(self.repo, whole_check, "plan.md", "1")

        self.assertNotIn("npm run lint", command)
        self.assertIn("pytest", command)
        self.assertEqual(["npm run lint"], [entry["command"] for entry in left_out])

    def test_run_with_no_base_runs_every_part_of_the_discovered_check(self):
        self.commit_two_parts_and_touch_the_frontend()
        whole_check = full_check.configured_check_command(self.repo)

        full_check.run(self.repo, whole_check, self.log, 60)

        started, _rest = full_check_receipt.latest_run(self.repo)
        self.assertEqual(whole_check, started["command"])
        self.assertIn("pytest", started["command"])

    def test_the_cli_with_no_base_runs_every_part_of_the_discovered_check(self):
        self.commit_two_parts_and_touch_the_frontend()
        whole_check = full_check.configured_check_command(self.repo)
        argv = [sys.executable, "-B", str(SCRIPT), str(self.repo), "--log", str(self.log)]

        completed = subprocess.run(argv, capture_output=True, text=True, timeout=60)

        self.assertIn(f"command: {whole_check}", completed.stdout)

    def test_run_resolves_the_check_once(self):
        self.commit_two_parts_and_touch_the_frontend()
        whole_check = full_check.configured_check_command(self.repo)

        with mock.patch.object(full_check, "resolved_check", wraps=full_check.resolved_check) as resolved:
            full_check.run(self.repo, whole_check, self.log, 60)

        self.assertEqual(1, resolved.call_count)

    def test_run_with_a_base_resolves_the_check_once(self):
        self.commit_two_parts_and_touch_the_frontend()
        whole_check = full_check.configured_check_command(self.repo)

        with mock.patch.object(full_check, "resolved_check", wraps=full_check.resolved_check) as resolved:
            full_check.run(self.repo, whole_check, self.log, 60, base="HEAD")

        self.assertEqual(1, resolved.call_count)

    def test_run_with_no_receipt_and_no_base_resolves_no_check(self):
        with mock.patch.object(full_check, "resolved_check", wraps=full_check.resolved_check) as resolved:
            full_check.run(self.repo, "true", self.log, 60, receipt=False)

        self.assertEqual(0, resolved.call_count)

    def test_a_failed_run_that_echoes_a_missing_tool_line_with_exit_1_is_still_a_failure(self):
        completed = self.check("echo 'bash: pipenv: command not found'; exit 1")

        first_line = completed.stdout.splitlines()[0]
        self.assertNotIn("environment gap", first_line)
        self.assertEqual(first_line, "full check: failed (exit 1)")

    def test_a_missing_undeclared_module_is_a_failure(self):
        (self.repo / "requirements.txt").write_text("flask>=3\n")

        completed = self.missing_module_check("requests")

        self.assertEqual(completed.returncode, 1)
        self.assertEqual(completed.stdout.splitlines()[0], "full check: failed (exit 1)")

        outside = self.check("echo \"ModuleNotFoundError: No module named 'requests'\"; exit 2")

        self.assertEqual(outside.stdout.splitlines()[0], "full check: failed (exit 2)")

    def test_each_dependency_file_shape_declares_its_modules_by_normalized_name(self):
        dependency_files = {
            "pyproject.toml": ('[project]\ndependencies = ["Typing_Extensions>=4"]\n'
                               '[project.optional-dependencies]\ndev = ["pytest-cov"]\n'
                               '[dependency-groups]\nlint = ["mypy", {include-group = "test"}]\n'
                               '[tool.poetry.group.docs.dependencies]\nsphinx = "^7"\n'),
            "setup.cfg": "[options]\ninstall_requires =\n    attrs>=23\n[options.extras_require]\nyaml = PyYAML\n",
            "Pipfile": '[packages]\nrich = "*"\n[dev-packages]\nblack = "*"\n',
        }
        for name, text in dependency_files.items():
            (self.repo / name).write_text(text)

        for module in ("typing_extensions", "pytest_cov", "mypy", "sphinx.ext", "attrs", "yaml", "rich", "black"):
            with self.subTest(module=module):
                completed = self.missing_module_check(module)

                expected = "full check: not run" if module != "yaml" else "full check: failed"
                self.assertTrue(completed.stdout.startswith(expected), completed.stdout)

    def test_a_missing_module_of_the_repo_itself_is_a_failure(self):
        (self.repo / "orders").mkdir()

        completed = self.missing_module_check("orders.totals")

        self.assertEqual(completed.returncode, 1)
        self.assertEqual(completed.stdout.splitlines()[0], "full check: failed (exit 1)")

    def test_a_passing_check_prints_passed_and_the_runner_summary(self):
        completed = self.check(PASSING_SUITE)

        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(completed.stdout.splitlines(),
                         ["full check: passed", f"command: {PASSING_SUITE}", "summary: 3 passed in 0.1s"])
        self.assertEqual(self.log.read_text(), "3 passed in 0.1s\n")

    def test_a_log_under_a_missing_folder_runs_the_check_and_writes_the_log(self):
        self.log = self.repo / "missing" / "nested" / "review-gate.log"

        completed = self.check(PASSING_SUITE)

        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(self.log.read_text(), "3 passed in 0.1s\n")

    def test_an_exit_zero_with_no_runner_summary_is_unverified_not_passed(self):
        completed = self.check("echo 496 tests registered")

        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(completed.stdout.splitlines(),
                         ["full check: unverified (exit 0, no test result shown)",
                          "command: echo 496 tests registered", "summary: not found"])
        self.assertTrue(full_check.is_unverified("unverified (exit 0, no test result shown)"))
        self.assertFalse(full_check.is_unverified("passed"))

    def test_a_chained_command_prints_each_summary_joined_with_a_bar(self):
        completed = self.check("echo '3 passed in 0.1s'; echo '  8 passing (2ms)'")

        self.assertEqual(completed.stdout.splitlines()[2], "summary: 3 passed in 0.1s | 8 passing (2ms)")

    def test_a_log_name_with_an_unfilled_placeholder_is_a_usage_error(self):
        for name in ("review-gate-....log", "review-gate-<branch>.log", "review-gate->x.log"):
            with self.subTest(name=name):
                self.log = self.repo / name

                completed = self.check(PASSING_SUITE)

                self.assertEqual(completed.returncode, 2)
                self.assertFalse(self.log.exists())

    def test_a_failing_check_prints_its_exit_code_and_the_log_tail(self):
        completed = self.check("echo the rounding test failed; exit 3")

        self.assertEqual(completed.returncode, 1)
        self.assertEqual(completed.stdout.splitlines(),
                         ["full check: failed (exit 3)", "command: echo the rounding test failed; exit 3",
                          "the rounding test failed"])

    def test_a_failing_lint_step_shows_its_error_lines_not_the_passing_test_tail(self):
        stand_in = ("printf 'C901 `command_asks_done` is too complex (12 > 10)\\n  --> app.py:12:5\\n'; "
                    "for n in $(seq 1 60); do echo \"test_$n OK\"; done; echo '60 tests, 0 failed'; "
                    "echo 'FAILED: lint'; exit 1")

        completed = self.check(stand_in)

        self.assertEqual(completed.returncode, 1)
        self.assertEqual(completed.stdout.splitlines(), ["full check: failed (exit 1)", "command: sh declared-check.sh",
                                                         "C901 `command_asks_done` is too complex (12 > 10)",
                                                         "  --> app.py:12:5", "FAILED: lint"])

    def test_a_failing_test_step_shows_its_fail_lines(self):
        completed = self.check("echo 'FAIL: test_rounding (test_money.MoneyTest)'; echo 'Ran 9 tests'; exit 1")

        self.assertIn("FAIL: test_rounding (test_money.MoneyTest)", completed.stdout.splitlines())

    def test_a_step_on_a_missing_path_is_a_check_command_error_not_a_failure(self):
        for command in ("git init -q && git diff --exit-code missing/schema.json", "cd missing-dir && true",
                        "python3 missing/manage.py test",
                        "echo 'ERROR: file or directory not found: missing/test_x.py'; exit 4"):
            with self.subTest(command=command):
                completed = self.check(command)

                self.assertEqual(completed.returncode, 0, completed.stdout)
                first_line = completed.stdout.splitlines()[0]
                self.assertTrue(first_line.startswith("full check: not run (check-command error: "), first_line)
                self.assertIn("missing", first_line)

    def test_a_missing_path_in_one_part_does_not_hide_a_failing_other_part(self):
        stand_in = ("echo 'FAIL: test_rounding (test_money.MoneyTest)'; "
                    "echo 'ERROR: file or directory not found: missing/test_x.py'; "
                    "echo 'FAILED PARTS: package python'; exit 1")

        completed = self.check(stand_in)

        self.assertEqual(completed.returncode, 1, completed.stdout)
        self.assertEqual(completed.stdout.splitlines()[0], "full check: failed (exit 1)")

    def test_a_step_on_a_path_the_diff_removed_is_a_failure(self):
        (self.repo / "pkg").mkdir()
        (self.repo / "pkg" / "schema.json").write_text("{}\n")
        for argv in (["init", "-q"], ["add", "pkg"], ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q",
                                                      "-m", "base"], ["rm", "-q", "-r", "pkg"]):
            subprocess.run(["git", *argv], cwd=self.repo, check=True)

        for command in ("git diff --exit-code pkg/schema.json", "cd pkg && true"):
            with self.subTest(command=command):
                completed = self.check(command)

                self.assertEqual(completed.returncode, 1, completed.stdout)
                self.assertTrue(completed.stdout.startswith("full check: failed"), completed.stdout)

    def test_a_package_manager_marker_in_the_output_is_a_setup_fault(self):
        for marker in ("ERR_PNPM_NO_IMPORTER_MANIFEST_FOUND",
                       "ERR_PNPM_BAD_PM_VERSION  This project is configured to use v9"):
            with self.subTest(marker=marker):
                completed = self.check(f"echo '{marker}'; exit 1")

                self.assertEqual(completed.returncode, 1)
                self.assertEqual(completed.stdout.splitlines()[0], "full check: setup fault (exit 1)")

    def test_a_failing_test_name_the_tail_cut_off_is_printed_above_the_tail(self):
        failing_test = "FAILED tests/test_totals.py::test_rounding"
        completed = self.check(f"echo '{failing_test}'; seq 1 100; exit 1")

        self.assertEqual(completed.stdout.splitlines()[2:4], ["Failing tests:", failing_test])

    def test_a_check_past_its_limit_is_not_run_and_leaves_no_process_behind(self):
        pid_file = self.repo / "sleeper.pid"

        completed = self.check(f"sleep 30 & echo $! > {pid_file}; wait", timeout=1)

        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(completed.stdout.splitlines()[0], "full check: not run (timeout)")
        sleeper = int(pid_file.read_text())
        time.sleep(0.2)
        with self.assertRaises(ProcessLookupError):
            os.kill(sleeper, 0)

    def test_the_full_suite_in_ci_line_with_no_declared_check_runs_nothing(self):
        completed = self.check(None, claude_md="# Repo\n\n- Full suite: CI\n")

        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(completed.stdout.splitlines()[0], "full check: not run (CI)")

    def committed_repo(self):
        """Make the repo a git repo with one commit; returns the head sha."""
        subprocess.run(["git", "-C", str(self.repo), "init", "-q"], check=True)
        self.declare_check(f"touch {self.repo}/ran")
        return fake_gh.commit_in(self.repo)

    def test_a_caller_ci_run_replaces_the_declared_check_and_runs_no_command(self):
        head = self.committed_repo()
        fake_gh.patch_path(self, stdout=fake_gh.run_json(head_sha=head))
        text = "https://ci.example/actions/runs/42"

        result, _tail, _details = full_check.run(self.repo, f"touch {self.repo}/ran", self.log, 120, receipt=False,
                                                 ci_run=text)

        self.assertEqual(result, full_check.caller_ci_result(text))
        self.assertTrue(result.startswith(full_check.NOT_RUN_CALLER_CI_PREFIX))
        self.assertIn(text, result)
        self.assertFalse((self.repo / "ran").exists())
        self.assertFalse(full_check.is_failure(result))

    def finished_row_of_ci_run(self, text):
        result, _tail, _details = full_check.run(self.repo, f"touch {self.repo}/ran", self.log, 120, ci_run=text)
        self.assertFalse((self.repo / "ran").exists())
        started, rows = full_check_receipt.latest_run(self.repo)
        self.assertIsNone(started["command"])
        steps = [row for row in rows if row.get("kind") == full_check_receipt.STEP]
        self.assertEqual(steps, [])
        finished = [row for row in rows if row.get("kind") == full_check_receipt.FINISHED]
        self.assertEqual(len(finished), 1)
        self.assertEqual(finished[0]["result"], result)
        return finished[0]

    def test_a_caller_ci_run_writes_a_satisfied_finished_receipt_row(self):
        head = self.committed_repo()
        fake_gh.patch_path(self, stdout=fake_gh.run_json(head_sha=head))

        finished = self.finished_row_of_ci_run("run 7")

        self.assertTrue(finished["satisfied"])
        self.assertTrue(finished["ci"])
        self.assertEqual(finished["result"], full_check.caller_ci_result("run 7"))

    def test_a_ci_run_that_does_not_verify_writes_an_unsatisfied_row_with_the_reason(self):
        head = self.committed_repo()
        cases = {
            "other sha": (fake_gh.run_json(head_sha="0" * 40), "not on HEAD"),
            "pending": (fake_gh.run_json(status="queued", conclusion="", head_sha=head), "queued"),
            "red": (fake_gh.run_json(conclusion="failure", head_sha=head), "failure"),
            "unreadable": ("not json", "printed no JSON"),
        }
        for name, (stdout, expected) in cases.items():
            with self.subTest(name):
                fake_gh.patch_path(self, stdout=stdout)

                finished = self.finished_row_of_ci_run("run 7")

                self.assertFalse(finished["satisfied"])
                self.assertTrue(finished["result"].startswith("not run (CI gate: run 7); not verified: "))
                self.assertIn(expected, finished["result"])

    def test_a_ci_run_text_with_no_id_is_unsatisfied(self):
        head = self.committed_repo()
        fake_gh.patch_path(self, stdout=fake_gh.run_json(head_sha=head))
        finished = self.finished_row_of_ci_run("run-42")
        self.assertFalse(finished["satisfied"])
        self.assertIn("names no CI run id", finished["result"])

    def test_no_ci_run_makes_no_gh_call(self):
        subprocess.run(["git", "-C", str(self.repo), "init", "-q"], check=True)
        calls = self.repo / "gh-calls"
        fake_gh.patch_path(self, args_file=calls)
        self.declare_check(PASSING_SUITE)

        result, _tail, _details = full_check.run(self.repo, PASSING_SUITE, self.log, 120)

        self.assertEqual(result, full_check.PASSED)
        self.assertFalse(calls.exists())

    def test_a_caller_skip_runs_no_command_and_writes_a_satisfied_receipt(self):
        subprocess.run(["git", "-C", str(self.repo), "init", "-q"], check=True)
        self.declare_check(f"touch {self.repo}/ran")

        result, _tail, _details = full_check.run(self.repo, f"touch {self.repo}/ran", self.log, 120, skipped=True)

        self.assertEqual(result, full_check.NOT_RUN_CALLER_SKIPPED)
        self.assertEqual(result, "not run (skipped by the caller)")
        self.assertFalse((self.repo / "ran").exists())
        self.assertFalse(full_check.is_failure(result))
        started, rows = full_check_receipt.latest_run(self.repo)
        self.assertIsNone(started["command"])
        finished = [row for row in rows if row.get("kind") == full_check_receipt.FINISHED]
        self.assertEqual(len(finished), 1)
        self.assertTrue(finished[0]["satisfied"])
        self.assertEqual(finished[0]["result"], full_check.NOT_RUN_CALLER_SKIPPED)

    def finished_row(self):
        _started, rows = full_check_receipt.latest_run(self.repo)
        return next(row for row in rows if row.get("kind") == full_check_receipt.FINISHED)

    def run_main_with_setting(self, text="on\n"):
        source = suites_setting_file.setting_source(self, text)
        argv = [str(self.repo), "--log", str(self.log)]
        with mock.patch.dict(os.environ), contextlib.redirect_stdout(io.StringIO()) as printed:
            os.environ.pop(suites_on_github.SUITES_ON_GITHUB_OFF, None)
            code = full_check.main(argv, source=source)
        return code, printed.getvalue()

    def test_the_setting_skip_runs_no_command_and_marks_the_row_skipped_by_the_setting(self):
        subprocess.run(["git", "-C", str(self.repo), "init", "-q"], check=True)
        self.declare_check(f"touch {self.repo}/ran")

        result, _tail, _details = full_check.run(self.repo, f"touch {self.repo}/ran", self.log, 120,
                                                 setting_skipped=True)

        self.assertEqual(result, full_check.NOT_RUN_SETTING_SKIPPED)
        self.assertEqual(result, "not run (skipped by the suites-on-GitHub setting)")
        self.assertFalse((self.repo / "ran").exists())
        started, _rows = full_check_receipt.latest_run(self.repo)
        self.assertIsNone(started["command"])
        finished = self.finished_row()
        self.assertTrue(finished["satisfied"])
        self.assertTrue(finished["skipped"])
        self.assertEqual(finished["skipped_by"], "setting")

    def test_a_caller_skip_row_names_no_setting(self):
        subprocess.run(["git", "-C", str(self.repo), "init", "-q"], check=True)

        result, _tail, _details = full_check.run(self.repo, "true", self.log, 120, skipped=True,
                                                 setting_skipped=True)

        self.assertEqual(result, full_check.NOT_RUN_CALLER_SKIPPED)
        self.assertNotIn("skipped_by", self.finished_row())

    def test_a_ci_run_wins_over_the_setting_skip(self):
        head = self.committed_repo()
        fake_gh.patch_path(self, stdout=fake_gh.run_json(head_sha=head))

        result, _tail, _details = full_check.run(self.repo, "true", self.log, 120, ci_run="run 7",
                                                 setting_skipped=True)

        self.assertEqual(result, full_check.caller_ci_result("run 7"))
        self.assertNotIn("skipped_by", self.finished_row())

    def plant_workflow(self):
        workflows = self.repo / ".github" / "workflows"
        workflows.mkdir(parents=True)
        (workflows / github_run.WORKFLOW).write_text("name: tests\n")

    def test_main_with_an_on_setting_starts_no_command_and_exits_zero(self):
        subprocess.run(["git", "-C", str(self.repo), "init", "-q"], check=True)
        self.plant_workflow()
        self.declare_check(f"touch {self.repo}/ran")

        code, printed = self.run_main_with_setting()

        self.assertEqual(code, 0)
        self.assertIn(f"full check: {full_check.NOT_RUN_SETTING_SKIPPED}", printed)
        self.assertIn("command: none", printed)
        self.assertFalse((self.repo / "ran").exists())

    def test_main_with_an_off_setting_runs_the_check(self):
        subprocess.run(["git", "-C", str(self.repo), "init", "-q"], check=True)
        self.declare_check(f"touch {self.repo}/ran")

        self.run_main_with_setting("off\n")

        self.assertTrue((self.repo / "ran").exists())

    def test_main_with_an_on_setting_and_no_workflow_runs_the_check(self):
        subprocess.run(["git", "-C", str(self.repo), "init", "-q"], check=True)
        self.declare_check(f"touch {self.repo}/ran")

        self.run_main_with_setting()

        self.assertTrue((self.repo / "ran").exists())

    def test_main_with_an_on_setting_keeps_the_local_check_of_a_repo_whose_suite_runs_in_ci(self):
        subprocess.run(["git", "-C", str(self.repo), "init", "-q"], check=True)
        self.plant_workflow()
        self.declare_check(f"ruff check . > {self.repo}/ran", "# Repo\n\n- Full suite: CI\n")

        self.run_main_with_setting()

        self.assertTrue((self.repo / "ran").exists(), "a CI repo's lint-only check still runs")

    def test_main_with_an_on_setting_skips_a_whole_suite_command_of_a_repo_whose_suite_runs_in_ci(self):
        subprocess.run(["git", "-C", str(self.repo), "init", "-q"], check=True)
        self.plant_workflow()
        self.declare_check("bash tests/run.sh", "# Repo\n\n- Full suite: CI\n")

        code, printed = self.run_main_with_setting()

        self.assertEqual(code, 0)
        self.assertIn("full check: not run (skipped by the suites-on-GitHub setting)", printed)

    def commit_python_part_and_touch_a_frontend_subfolder_file(self):
        # A repo whose only discovered part is the python one, and a change in a frontend folder with no package.json
        # at the root: the change touches no part.
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)
        (self.repo / "pytest.ini").write_text("[pytest]\naddopts = -q\n")
        subprocess.run(["git", "-C", str(self.repo), "add", "-A"], check=True)
        subprocess.run(["git", "-C", str(self.repo), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q",
                        "-m", "python part"], check=True)
        (self.repo / "frontend" / "src").mkdir(parents=True)
        (self.repo / "frontend" / "src" / "App.tsx").write_text("export const App = () => null\n")

    def test_a_change_that_touches_no_part_of_the_discovered_check_has_its_own_result(self):
        self.commit_python_part_and_touch_a_frontend_subfolder_file()
        self.assertIsNone(full_check.configured_check_command(self.repo, "HEAD"))

        result, _tail, _details = full_check.run(self.repo, None, self.log, 60, base="HEAD")

        self.assertEqual(result, full_check.NOT_RUN_NO_PART)
        self.assertEqual(result, "not run (the change touches no part of the discovered check)")
        self.assertEqual(full_check.fault_note(result), "")
        _started, rows = full_check_receipt.latest_run(self.repo)
        finished = [row for row in rows if row.get("kind") == full_check_receipt.FINISHED]
        self.assertTrue(finished[0]["satisfied"])

    def test_no_base_never_reads_as_narrowed_away(self):
        self.commit_python_part_and_touch_a_frontend_subfolder_file()

        self.assertFalse(full_check.discovered_check_narrowed_away(self.repo, None), "no base")
        self.assertTrue(full_check.discovered_check_narrowed_away(self.repo, "HEAD"), "base given")

    def test_no_command_result_prefers_left_out_and_ci_over_no_part(self):
        left_out = [{"command": "npm run lint", "until": "2"}]

        self.assertEqual(full_check.no_command_result(True, [], narrowed_away=True), full_check.NOT_RUN_CI)
        self.assertEqual(full_check.no_command_result(False, left_out, narrowed_away=True),
                         expected_red.not_run_result(left_out))
        self.assertEqual(full_check.no_command_result(False, [], narrowed_away=False), full_check.NOT_RUN_NO_CHECK)

    def test_run_gives_not_run_ci_for_a_change_that_touches_no_part_when_the_suite_runs_in_ci(self):
        self.commit_python_part_and_touch_a_frontend_subfolder_file()
        (self.repo / "CLAUDE.md").write_text("# Repo\n\n- Full suite: CI\n")

        result, _tail, _details = full_check.run(self.repo, None, self.log, 60, base="HEAD")

        self.assertEqual(result, full_check.NOT_RUN_CI)

    def test_run_gives_the_expected_red_result_for_a_change_that_touches_no_part_with_entries_left_out(self):
        self.commit_python_part_and_touch_a_frontend_subfolder_file()
        left_out = [{"command": "npm run lint", "until": "2"}]

        result, _tail, _details = full_check.run(self.repo, None, self.log, 60, base="HEAD", left_out=left_out)

        self.assertEqual(result, expected_red.not_run_result(left_out))

    def test_the_cli_prints_no_add_a_quality_check_note_for_a_change_that_touches_no_part(self):
        self.commit_python_part_and_touch_a_frontend_subfolder_file()
        argv = [sys.executable, "-B", str(SCRIPT), str(self.repo), "--log", str(self.log), "--base", "HEAD"]

        completed = subprocess.run(argv, capture_output=True, text=True, timeout=60, env=self.env_with_home())

        self.assertEqual(completed.returncode, 0, completed.stdout)
        self.assertEqual(completed.stdout.splitlines()[0], f"full check: {full_check.NOT_RUN_NO_PART}")
        self.assertNotIn("Quality check", completed.stdout)

    def test_a_repo_with_no_discovered_check_still_reads_as_no_check_found_with_a_base(self):
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)
        (self.repo / "README.md").write_text("x\n")
        subprocess.run(["git", "-C", str(self.repo), "add", "-A"], check=True)
        subprocess.run(["git", "-C", str(self.repo), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q",
                        "-m", "init"], check=True)
        (self.repo / "app.js").write_text("1\n")

        result, _tail, _details = full_check.run(self.repo, None, self.log, 60, base="HEAD")

        self.assertEqual(result, full_check.NOT_RUN_NO_CHECK)

    def test_a_repo_that_declares_no_check_runs_nothing(self):
        completed = self.check(None, claude_md="# Repo\n")

        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(completed.stdout.splitlines()[0], f"full check: {full_check.NOT_RUN_NO_CHECK}")

    def test_a_repo_with_no_check_says_how_to_name_one(self):
        completed = self.check(None, claude_md="# Repo\n", env=self.env_with_home())

        self.assertIn(f"note: {full_check.NO_CHECK_NOTE}", completed.stdout.splitlines())

    def env_with_home(self, local_text=None):
        """The environment with HOME in a scratch folder that holds a CLAUDE.local.md of `local_text`, when given."""
        home = self.repo.parent / (self.repo.name + "-home")
        (home / ".claude").mkdir(parents=True)
        self.addCleanup(shutil.rmtree, home, ignore_errors=True)
        if local_text is not None:
            (home / ".claude" / "CLAUDE.local.md").write_text(local_text)
        return {**os.environ, "HOME": str(home)}

    def test_a_repo_with_a_makefile_check_target_and_no_line_runs_make_check(self):
        (self.repo / "Makefile").write_text(f"check:\n\t@{PASSING_SUITE}\n")

        completed = self.check(None, claude_md="# Repo\n", env=self.env_with_home())

        self.assertEqual(completed.returncode, 0, completed.stderr)
        lines = completed.stdout.splitlines()
        self.assertEqual(lines[0], "full check: passed")
        self.assertIn("command: make check", lines)

    def test_a_claude_md_line_wins_over_a_discovered_makefile_check(self):
        (self.repo / "Makefile").write_text("check:\n\t@exit 1\n")

        completed = self.check(PASSING_SUITE, env=self.env_with_home())

        self.assertEqual(completed.stdout.splitlines()[0], "full check: passed")
        self.assertIn(f"command: {PASSING_SUITE}", completed.stdout.splitlines())

    def test_a_local_entry_for_the_repo_wins_over_the_claude_md_line(self):
        local_text = f"Quality check ({self.repo.name}): `echo '9 passed in 0.1s'`\n"

        completed = self.check("exit 1", env=self.env_with_home(local_text))

        self.assertEqual(completed.stdout.splitlines()[0], "full check: passed")
        self.assertIn("command: echo '9 passed in 0.1s'", completed.stdout.splitlines())

    def test_a_local_entry_for_another_repo_is_ignored(self):
        local_text = "Quality check (some-other-repo): `exit 1`\n"

        completed = self.check(PASSING_SUITE, env=self.env_with_home(local_text))

        self.assertEqual(completed.stdout.splitlines()[0], "full check: passed")

    def test_a_ci_repo_with_a_makefile_check_target_and_no_line_discovers_nothing(self):
        (self.repo / "Makefile").write_text("check:\n\t@exit 1\n")

        completed = self.check(None, claude_md="- Full suite: CI\n", env=self.env_with_home())

        self.assertEqual(completed.stdout.splitlines()[0], "full check: not run (CI)")

    def test_a_handed_command_that_differs_from_the_declared_check_is_ignored(self):
        marker = self.repo / "ran"
        self.declare_check(PASSING_SUITE)
        argv = [sys.executable, "-B", str(SCRIPT), str(self.repo), "--log", str(self.log), "--", f"touch {marker}"]

        completed = subprocess.run(argv, capture_output=True, text=True, timeout=60)

        self.assertEqual(completed.stdout.splitlines()[0], "full check: passed")
        self.assertIn("the handed command is not run", completed.stderr)
        self.assertFalse(marker.exists())

    def test_the_declared_check_of_a_repo_whose_full_suite_runs_in_ci_runs_as_a_check_with_no_tests(self):
        marker = self.repo / "ran"
        declared = f"touch {marker}"

        completed = self.check(declared, claude_md=f"- Full suite: CI\n- Quality check: `{declared}`\n")

        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(["full check: passed (check only; CI runs the full suite)", f"command: {declared}"],
                         completed.stdout.splitlines())
        self.assertTrue(marker.exists())

    def test_a_full_suite_section_that_documents_ci_counts_as_the_marker_line(self):
        declared = "true"
        claude_md = ("# Repo\n\n## Full test suite\n\nThe full suite runs in CI on every push.\n\n"
                     f"## Checks\n\nQuality check: `{declared}`\n")

        completed = self.check(declared, claude_md=claude_md)

        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(completed.stdout.splitlines()[0], "full check: passed (check only; CI runs the full suite)")

    def test_a_full_suite_section_that_does_not_name_ci_is_not_the_marker(self):
        claude_md = ("## Full suite\n\nRun it locally before you push.\n\n## Deploy\n\nCI deploys on merge.\n\n"
                     "Quality check: `true`\n")

        completed = self.check("true", claude_md=claude_md)

        self.assertEqual(completed.stdout.splitlines()[0], "full check: unverified (exit 0, no test result shown)")

    def test_a_failing_declared_check_of_a_repo_whose_full_suite_runs_in_ci_fails(self):
        completed = self.check("exit 3", claude_md="- Full suite: CI\n- Quality check: `exit 3`\n")

        self.assertEqual(completed.returncode, 1, completed.stderr)
        self.assertEqual(completed.stdout.splitlines()[0], "full check: failed (exit 3)")

    def test_run_runs_the_declared_check_with_its_expected_red_steps_left_out(self):
        marker = self.repo / "ran"
        fake_pytest = self.repo / "bin" / "pytest"
        fake_pytest.parent.mkdir()
        fake_pytest.write_text(f"#!/bin/sh\ntouch {marker}\necho '3 passed in 0.1s'\n")
        fake_pytest.chmod(0o755)
        (self.repo / "CLAUDE.md").write_text(f"Quality check: `pytest tests/ && {PASSING_SUITE}`\n")
        env = {**os.environ, "PATH": f"{fake_pytest.parent}{os.pathsep}{os.environ['PATH']}"}

        result, _tail, _details = full_check.run(self.repo, "pytest tests/", self.log, 60, env=env)

        self.assertEqual(result, full_check.PASSED)
        self.assertTrue(marker.exists())

    def test_the_command_the_claude_md_declares_runs_even_when_it_names_a_tests_folder(self):
        marker = self.repo / "ran"
        (self.repo / "tests").mkdir()
        fake_pytest = self.repo / "bin" / "pytest"
        fake_pytest.parent.mkdir()
        fake_pytest.write_text("#!/bin/sh\necho '3 passed in 0.1s'\n")
        fake_pytest.chmod(0o755)
        env = {**os.environ, "PATH": f"{fake_pytest.parent}{os.pathsep}{os.environ['PATH']}"}
        declared = f"touch {marker}; pytest tests/"

        completed = self.check(declared, claude_md=f"Quality check: `{declared}`\n", env=env)

        self.assertTrue(marker.exists())
        self.assertEqual(completed.stdout.splitlines()[0], "full check: passed")

    def test_a_passing_unittest_suite_with_an_expected_failure_is_a_pass(self):
        suite = "printf 'Ran 4 tests in 0.1s\\n\\nOK (expected failures=1)\\n'"

        completed = self.check(suite)

        self.assertEqual(completed.returncode, 0, completed.stdout)
        self.assertEqual(completed.stdout.splitlines()[0], "full check: passed")

    def test_a_missing_or_misspelled_full_suite_line_still_runs_the_check(self):
        for line in ("Full suite: ci", "Full-suite: CI", "Full suite CI", "Full suite: CI runs it"):
            with self.subTest(line=line):
                completed = self.check(PASSING_SUITE, claude_md=line + "\n")

                self.assertEqual(completed.stdout.splitlines()[0], "full check: passed")

    def test_exit_zero_with_a_failure_count_in_a_runners_summary_is_a_failure(self):
        cases = {
            "pytest": "echo '=== 3 failed, 1 passed in 0.1s ==='; true",
            "a failing summary after the fifth": ("for n in 1 2 3 4 5 6; do echo \"test result: ok. $n passed; "
                                                  "0 failed\"; done; echo '=== 2 failed, 1 passed in 0.1s ==='"),
            "unittest": "printf 'Ran 3 tests in 0.1s\\n\\nFAILED (failures=1)\\n'",
            "mocha": "printf '  3 passing (9ms)\\n  2 failing\\n'",
            "bun": "printf ' 3 pass\\n 2 fail\\n'",
            "node test": "printf '# tests 5\\n# pass 3\\n# fail 2\\n'",
            "playwright": "printf '  2 failed\\n  3 passed (5.2s)\\n'",
            "go": "printf 'ok  \\texample.com/a\\t0.1s\\nFAIL\\texample.com/b\\t0.2s\\n'",
            "dotfiles suite": "printf '9 tests in 2 files, wall-clock 1.0s, sum of per-file seconds 1.5s, 1 failed\\n'",
        }
        for runner, command in cases.items():
            with self.subTest(runner):
                completed = self.check(command)

                self.assertEqual(completed.returncode, 1, completed.stdout)
                self.assertEqual(completed.stdout.splitlines()[0],
                                 "full check: failed (exit 0, summary reports failures)")
        self.assertTrue(full_check.is_failure("failed (exit 0, summary reports failures)"))

    def test_exit_zero_summaries_with_no_failures_stay_passed(self):
        cases = {
            "all passed": "echo '=== 4 passed in 0.1s ==='",
            "pytest xfailed": "echo '=== 4 passed, 1 xfailed in 0.1s ==='",
            "cargo zero failed": "echo 'test result: ok. 5 passed; 0 failed; 0 ignored'",
            "mocha": "printf '  3 passing (9ms)\\n'",
            "bun": "printf ' 3 pass\\n 0 fail\\n'",
            "node test": "printf '# tests 3\\n# pass 3\\n# fail 0\\n'",
            "playwright": "printf '  3 passed (5.2s)\\n'",
            "go": "printf 'ok  \\texample.com/a\\t0.1s\\n'",
            "dotfiles suite": "echo '9 tests in 2 files, wall-clock 1.0s, sum of per-file seconds 1.5s, 0 failed'",
        }
        for name, command in cases.items():
            with self.subTest(name):
                completed = self.check(command)

                self.assertEqual(completed.returncode, 0, completed.stdout)
                self.assertEqual(completed.stdout.splitlines()[0], "full check: passed")


class FullCheckSideEffectsTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.repo = pathlib.Path(scratch.name) / "repo"
        self.repo.mkdir()
        self.log = pathlib.Path(scratch.name) / "review-gate.log"
        for args in (("init", "-q", "-b", "main"), ("config", "user.email", "t@example.com"),
                     ("config", "user.name", "T")):
            subprocess.run(["git", *args], cwd=self.repo, check=True)
        (self.repo / "generated.ts").write_text("generated v1\n")
        subprocess.run(["git", "add", "."], cwd=self.repo, check=True)
        subprocess.run(["git", "commit", "-q", "-m", "files"], cwd=self.repo, check=True)

    def check(self, command, timeout=60):
        (self.repo / "CLAUDE.md").write_text(f"Quality check: `{command}`\n")
        argv = [sys.executable, "-B", str(SCRIPT), str(self.repo), "--log", str(self.log), "--timeout", str(timeout)]
        return subprocess.run(argv, capture_output=True, text=True, timeout=60)

    def result_lines(self, completed):
        """The result lines without the tree line, which the check's own changes make vary, and the command line."""
        return [line for line in completed.stdout.splitlines() if not line.startswith(("tree: ", "command: "))]

    def test_the_result_names_the_tree_the_check_left_as_the_reviewed_tree_fingerprint(self):
        before = reviewed_tree.tree_fingerprint(self.repo, exclude_rel=None)

        completed = self.check(f"echo generated v2 > generated.ts; {PASSING_SUITE}")

        tree_lines = [line for line in completed.stdout.splitlines() if line.startswith("tree: ")]
        expected = reviewed_tree.tree_fingerprint(self.repo, exclude_rel=None)
        self.assertEqual(tree_lines, [f"tree: {expected}"])
        self.assertNotEqual(expected, before)

    def test_a_repo_with_no_commit_still_gets_a_tree_line(self):
        unborn = self.repo.parent / "unborn"
        unborn.mkdir()
        subprocess.run(["git", "init", "-q", "-b", "main"], cwd=unborn, check=True)
        (unborn / "staged.txt").write_text("staged\n")
        subprocess.run(["git", "add", "staged.txt"], cwd=unborn, check=True)
        argv = [sys.executable, "-B", str(SCRIPT), str(unborn), "--log", str(self.log), "--timeout", "60"]

        completed = subprocess.run([*argv, "--", PASSING_SUITE], capture_output=True, text=True, timeout=60)

        tree_lines = [line for line in completed.stdout.splitlines() if line.startswith("tree: ")]
        expected = full_check.checked_tree_fingerprint(str(unborn), str(self.log))
        self.assertIsNotNone(expected, completed.stderr)
        self.assertEqual(tree_lines, [f"tree: {expected}"])

    def test_a_tracked_file_the_check_rewrote_and_a_file_it_created_are_named_and_left_in_place(self):
        command = f"echo generated v2 > generated.ts; mkdir dist; echo built > dist/out.js; {PASSING_SUITE}"

        completed = self.check(command)

        self.assertEqual(self.result_lines(completed), [
            "full check: passed", "summary: 3 passed in 0.1s",
            "changed by the check: generated.ts", "created by the check: dist/out.js"])
        self.assertEqual("generated v2\n", (self.repo / "generated.ts").read_text())
        self.assertTrue((self.repo / "dist" / "out.js").is_file())

    def test_a_file_that_held_edits_before_the_check_and_was_rewritten_is_named_on_its_own_line(self):
        (self.repo / "generated.ts").write_text("edited by the coder\n")

        completed = self.check(f"echo rewritten > generated.ts; {PASSING_SUITE}")

        self.assertEqual(self.result_lines(completed), [
            "full check: passed", "summary: 3 passed in 0.1s", "rewrote edited files: generated.ts"])

    def test_a_check_that_times_out_still_names_what_it_rewrote_and_leaves_it(self):
        completed = self.check("echo generated v2 > generated.ts; sleep 30", timeout=1)

        self.assertEqual(self.result_lines(completed),
                         ["full check: not run (timeout)", f"note: {full_check.TIMEOUT_NOTE}",
                          "changed by the check: generated.ts"])
        self.assertEqual("generated v2\n", (self.repo / "generated.ts").read_text())

    def test_a_repo_that_leaves_its_log_inside_the_work_tree_does_not_report_the_log_as_created(self):
        self.log = self.repo / "review-gate.log"

        completed = self.check(PASSING_SUITE)

        self.assertEqual(self.result_lines(completed), ["full check: passed", "summary: 3 passed in 0.1s"])


class BaseComparisonTest(unittest.TestCase):
    """The check run on HEAD without the diff, and the comparison of its failing lines with the diff's."""

    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.scratch = pathlib.Path(scratch.name)
        self.repo = self.scratch / "shop-api"
        self.repo.mkdir()
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.email", "t@example.com")
        self.git("config", "user.name", "T")
        (self.repo / "app.py").write_text("limit = 1\n")
        self.git("add", "app.py")
        self.git("commit", "-q", "-m", "files")
        self.base_log = self.scratch / "full-check-base.log"

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.repo, capture_output=True, text=True, check=True).stdout

    def base_lines(self, command):
        return full_check.base_run(str(self.repo), command, self.base_log, 60)

    def test_a_check_that_fails_on_head_returns_its_failing_lines_and_leaves_the_work_tree_alone(self):
        (self.repo / "app.py").write_text("limit = 2\n")

        base = self.base_lines("echo 'FAIL: test_old (5.2 s)'; exit 1")

        self.assertEqual((base.result, base.failing_lines), ("failed (exit 1)", {"FAIL: test_old"}))
        self.assertEqual((self.repo / "app.py").read_text(), "limit = 2\n")
        self.assertEqual(self.git("status", "--porcelain"), " M app.py\n")
        self.assertEqual(self.git("worktree", "list", "--porcelain").count("worktree "), 1)

    def test_the_base_tree_is_registered_in_live_trees_while_the_check_runs_and_dropped_after(self):
        trees = set()
        seen = []

        def check_run(base_repo, *args, **kwargs):
            seen.append((set(trees), pathlib.Path(base_repo), pathlib.Path(base_repo).is_dir()))
            return "passed", set(), {}

        with mock.patch.object(full_check, "run", side_effect=check_run):
            full_check.base_run(str(self.repo), "exit 1", self.base_log, 60, live_trees=trees)

        self.assertEqual(len(seen), 1)
        registered, base_tree, tree_existed = seen[0]
        self.assertTrue(tree_existed)
        self.assertEqual(len(registered), 1)
        (root, tree), = registered
        self.assertEqual(pathlib.Path(root).resolve(), self.repo.resolve())
        self.assertTrue(str(tree).endswith("base"))
        self.assertEqual(trees, set())
        base_folder = (self.repo / ".git" / full_check.BASE_TREE_FOLDER).resolve()
        self.assertIn(base_folder, base_tree.resolve().parents)
        self.assertFalse(base_tree.exists())

    def test_a_check_that_fails_only_with_the_diff_has_no_base_failure(self):
        (self.repo / "app.py").write_text("limit = 2\n")
        check = "grep -q 'limit = 1' app.py || { echo 'FAIL: test_new'; exit 1; }"

        self.assertIsNone(self.base_lines(check))

    def test_a_base_run_of_a_declared_scoped_looking_command_is_not_refused_when_the_claude_md_is_untracked(self):
        declared = "echo 'FAIL: test_old'; pytest tests/; exit 1"
        (self.repo / "CLAUDE.md").write_text(f"Quality check: `{declared}`\n")

        base = self.base_lines(declared)

        self.assertEqual((base.result, base.failing_lines), ("failed (exit 1)", {"FAIL: test_old"}))

    def test_a_base_run_that_hits_a_setup_fault_has_no_base_failure(self):
        self.assertIsNone(self.base_lines("echo 'ERR_PNPM_NO_IMPORTER_MANIFEST_FOUND'; exit 1"))

    def test_the_base_run_sees_the_untracked_dependency_folders_of_the_repo(self):
        (self.repo / "node_modules").mkdir()
        (self.repo / "node_modules" / "dep.txt").write_text("dep\n")
        (self.repo / ".venv").mkdir()
        check = "test -f node_modules/dep.txt && test -d .venv && echo 'FAIL: deps linked'; exit 1"

        self.assertEqual(self.base_lines(check).failing_lines, {"FAIL: deps linked"})
        self.assertTrue((self.repo / "node_modules" / "dep.txt").is_file())

    def test_the_worktree_is_removed_when_the_base_run_raises(self):
        with mock.patch.object(full_check, "run", side_effect=RuntimeError("boom")), \
                self.assertRaises(RuntimeError):
            self.base_lines("exit 1")

        self.assertEqual(self.git("worktree", "list", "--porcelain").count("worktree "), 1)

    def add_base_child(self, name, age_seconds):
        """A leftover base worktree under the base folder, last modified `age_seconds` ago."""
        base_parent = self.repo / ".git" / full_check.BASE_TREE_FOLDER
        child = base_parent / name
        child.mkdir(parents=True)
        self.git("worktree", "add", "-q", "--detach", str(child / "base"), "HEAD")
        modified = time.time() - age_seconds
        os.utime(child, (modified, modified))
        return child

    def test_a_base_run_removes_a_leftover_tree_older_than_twice_the_timeout_and_keeps_a_fresh_one(self):
        old_child = self.add_base_child("old", 200)
        fresh_child = self.add_base_child("fresh", 10)

        self.base_lines("echo 'FAIL: test_old'; exit 1")

        self.assertFalse(old_child.exists())
        self.assertTrue(fresh_child.exists())
        worktrees = self.git("worktree", "list", "--porcelain")
        self.assertNotIn(str(old_child), worktrees)
        self.assertIn(str(fresh_child), worktrees)

    def test_a_base_run_keeps_the_record_of_a_user_worktree_whose_folder_is_missing(self):
        user_tree = self.scratch / "user-tree"
        self.git("worktree", "add", "-q", "--detach", str(user_tree), "HEAD")
        shutil.rmtree(user_tree)
        self.add_base_child("old", 200)

        self.base_lines("echo 'FAIL: test_old'; exit 1")

        self.assertIn(str(user_tree), self.git("worktree", "list", "--porcelain"))

    def base_of(self, text, result="failed (exit 1)"):
        self.base_log.write_text(text)
        return full_check.BaseRun(result, *full_check.log_comparison(text.splitlines()))

    def test_head_failing_lines_are_pre_existing_only_when_every_one_fails_on_base(self):
        head_log = self.scratch / "full-check.log"
        old = "FAIL: test_a\nFAIL: test_b\nFAIL: test_c\n"
        cases = {
            "same lines, durations differ":
                ("FAIL: test_a (12ms)\nFAIL: test_b (5.2 s)\n", old, "failed (exit 1)", True),
            "one new failing line on top of an old one":
                ("FAIL: test_a\nFAIL: test_new\n", old, "failed (exit 1)", False),
            "no failing lines on head": ("1 test crashed\n", old, "failed (exit 1)", False),
            "base failure with no lines": ("FAIL: test_a\n", "nothing useful\n", "failed (exit 1)", False),
            "another exit code": ("FAIL: test_a\n", old, "failed (exit 2)", False),
            "a trailing ms timing differs": ("FAIL  a.test.ts > t1 15ms\n", "FAIL  a.test.ts > t1 12ms\n",
                                             "failed (exit 1)", False),
            "a pytest clock suffix on a run over a minute differs":
                ("FAIL: test_a\n1 failed in 65.12s (0:01:05)\n", old + "1 failed in 61.5s (0:01:01)\n",
                 "failed (exit 1)", True),
            "an assertion message with different numbers":
                ("FAILED t.py::test_a - assert expected 5000ms, got 2000ms\n",
                 "FAILED t.py::test_a - assert expected 5000ms, got 3000ms\n", "failed (exit 1)", False),
            "a detail line under a failing test with different millisecond values in its message":
                ("FAIL: test_a\n    AssertionError: expected 5000ms, got 2000ms\n",
                 "FAIL: test_a\n    AssertionError: expected 5000ms, got 3000ms\n", "failed (exit 1)", False),
            "a detail line under a failing test with different passed counts":
                ("FAIL: test_a\n    AssertionError: expected 3 passed\n",
                 "FAIL: test_a\n    AssertionError: expected 5 passed\n", "failed (exit 1)", False),
            "a pytest reason with different warning counts":
                ("FAILED t.py::test_a - expected 3 warnings, got 0\n",
                 "FAILED t.py::test_a - expected 5 warnings, got 0\n", "failed (exit 1)", False),
            "the same test fails with a different assertion":
                ("FAIL: test_a\n    assert 1 == 2\n\nFAIL: test_b\n",
                 "FAIL: test_a\n    assert 1 == 3\n\nFAIL: test_b\n", "failed (exit 1)", False),
            "a jest file fails on a new detail line":
                ("FAIL src/a.test.ts\n  old failure\n  new failure\n", "FAIL src/a.test.ts\n  old failure\n",
                 "failed (exit 1)", False),
            "a jest file gains a second failing test after a blank line":
                ("FAIL src/a.test.js\n  ● suite > old\n\n    Expected: 3\n\n  ● suite > new\n\n    Expected: 5\n",
                 "FAIL src/a.test.js\n  ● suite > old\n\n    Expected: 3\n", "failed (exit 1)", False),
            "a jest run time differs between base and head":
                ("FAIL src/a.test.js\n  ● suite > old\n\n    Expected: 3\n\nTime:        1.5 s\n",
                 "FAIL src/a.test.js\n  ● suite > old\n\n    Expected: 3\n\nTime:        1.2 s\n",
                 "failed (exit 1)", True),
            "a vitest duration and start time differ between base and head":
                ("FAIL  src/a.test.ts > suite > case\nDuration  1.23s (transform 10ms)\nStart at  10:00:05\n",
                 "FAIL  src/a.test.ts > suite > case\nDuration  1.56s (transform 12ms)\nStart at  10:00:00\n",
                 "failed (exit 1)", True),
            "a jest file passes on head beside the failing file it had on base":
                ("FAIL src/a.test.js\n  ● suite > old\n    Expected: 3\n\nPASS a.test.js\nPASS new.test.js\n",
                 "FAIL src/a.test.js\n  ● suite > old\n    Expected: 3\n\nPASS a.test.js\n", "failed (exit 1)", True),
            "a vitest summary whose total in parentheses changes":
                ("FAIL: test_a\nTests  1 failed | 11 passed (13)\n", "FAIL: test_a\nTests  1 failed | 10 passed (12)\n",
                 "failed (exit 1)", True),
            "an xfail test added to a suite that already fails":
                ("FAIL: test_a\n1 failed, 10 passed, 1 xfailed\n", "FAIL: test_a\n1 failed, 10 passed\n",
                 "failed (exit 1)", True),
            "an identical failing block":
                ("FAIL: test_a\n    assert 1 == 2 (5ms)\n\nFAIL: test_b\n",
                 "FAIL: test_a\n    assert 1 == 2 (9ms)\n\nFAIL: test_b\n", "failed (exit 1)", True),
            "a new passing test changes only the passed count":
                ("FAIL: test_a\n1 failed, 11 passed in 1.5s\n", old + "1 failed, 10 passed in 1.2s\n",
                 "failed (exit 1)", True),
            "a new skipped test beside a changed passed count":
                ("FAIL: test_a\n1 failed, 11 passed, 2 skipped\n", old + "1 failed, 10 passed\n",
                 "failed (exit 1)", True),
            "a new compiler error beside an old failure":
                ("FAIL: test_a\nsrc/a.ts(3,1): error TS2322 type mismatch\n", old, "failed (exit 1)", False),
            "a changed total that counts a failure":
                ("FAIL: test_a\n2 failed, 8 passed\n", old + "1 failed, 9 passed\n", "failed (exit 1)", False),
            "a lint error at a new location":
                ("E501 x\n  --> new.py:9:1\nFAILED: lint\n", "E501 x\n  --> old.py:3:1\nFAILED: lint\n",
                 "failed (exit 1)", False),
            "an identical lint error":
                ("E501 x\n  --> old.py:3:1\nFAILED: lint\n", "E501 x\n  --> old.py:3:1\nFAILED: lint\n",
                 "failed (exit 1)", True),
            "a failed-steps summary with a new non-error line":
                ("FAILED: lint duplicate-check\nduplicate code: src/b.py\n", "FAILED: lint duplicate-check\n",
                 "failed (exit 1)", False),
            "identical logs that hold only a failed-steps summary":
                ("FAILED: lint duplicate-check\n", "FAILED: lint duplicate-check\n", "failed (exit 1)", True),
            "a traceback frame whose line number shifted":
                ("FAIL: test_export (api.tests.ExportTest)\nTraceback (most recent call last):\n"
                 '  File "/repo/api/tests/test_api.py", line 3405, in test_export\n'
                 "    self.assertEqual(r.status_code, 200)\nAssertionError: 500 != 200\n",
                 "FAIL: test_export (api.tests.ExportTest)\nTraceback (most recent call last):\n"
                 '  File "/repo/api/tests/test_api.py", line 3397, in test_export\n'
                 "    self.assertEqual(r.status_code, 200)\nAssertionError: 500 != 200\n",
                 "failed (exit 1)", True),
            "a changed timing is not a new line":
                ("FAIL: test_a\nran 10 tests in 1.5s\n", old + "ran 10 tests in 2.5s\n", "failed (exit 1)", True),
        }
        for name, (head_text, base_text, head_result, expected) in cases.items():
            with self.subTest(name):
                base = self.base_of(base_text)
                head_log.write_text(head_text)

                self.assertEqual(full_check.is_pre_existing(head_log, head_result, base), expected)

        head_log.write_text("FAIL: test_a\n")
        self.assertFalse(full_check.is_pre_existing(head_log, "failed (exit 1)", None))

    def test_a_repo_with_an_editable_install_in_its_venv_is_an_editable_install(self):
        site = self.repo / ".venv" / "lib" / "python3.12" / "site-packages"
        site.mkdir(parents=True)
        (site / "__editable__.shop-0.1.pth").write_text("/somewhere\n")

        self.assertIsNone(self.base_lines("echo 'FAIL: test_old'; exit 1"))
        self.assertFalse(self.base_log.exists())

    def test_a_dist_info_without_the_editable_mark_and_a_pth_with_no_path_get_a_base_run(self):
        site = self.repo / ".venv" / "lib" / "python3.12" / "site-packages"
        dist_info = site / "shop-0.1.dist-info"
        dist_info.mkdir(parents=True)
        (dist_info / "direct_url.json").write_text('{"url": "file:///x", "dir_info": {}}')
        (site / "distutils-precedence.pth").write_text("import os\n")

        base = full_check.base_run(str(self.repo), "echo 'FAIL: test_old'; exit 1", self.base_log, 60)

        self.assertFalse(linked_installs.holds_editable_install(self.repo))
        self.assertIsInstance(base, full_check.BaseRun)

    def test_a_virtualenv_outside_the_repo_skips_the_base_run_only_when_it_links_into_the_repo(self):
        site = self.scratch / "elsewhere-env" / "lib" / "python3.12" / "site-packages"
        site.mkdir(parents=True)
        env = {**os.environ, "VIRTUAL_ENV": str(self.scratch / "elsewhere-env")}
        links = {
            "a .pth line": ("shop.pth", f"{self.repo}\n", True),
            "an egg-link": ("shop.egg-link", f"{self.repo}\n.\n", True),
            "an editable finder module": ("__editable___shop_finder.py", f"MAPPING = {{'shop': '{self.repo}/shop'}}\n",
                                          True),
            "a .pth line to another project": ("other.pth", f"{self.scratch}/other-project\n", False),
            "a sibling folder named like the repo": ("sibling.pth", f"{self.repo}-copy\n", False),
            "an egg-link to another project": ("other.egg-link", f"{self.scratch}/other-project\n.\n", False),
            "an editable finder module for another project": (
                "__editable___other_finder.py", f"MAPPING = {{'other': '{self.scratch}/other-project/other'}}\n",
                False),
        }
        for name, (file_name, text, expected) in links.items():
            with self.subTest(name):
                for stale in site.iterdir():
                    stale.unlink()
                (site / file_name).write_text(text)

                base = full_check.base_run(str(self.repo), "echo 'FAIL: test_old'; exit 1", self.base_log, 60, env=env)

                self.assertEqual(base is None, expected)
                self.assertEqual(self.base_log.exists(), not expected)
                self.base_log.unlink(missing_ok=True)

    def test_a_base_run_is_skipped_only_when_the_command_or_env_names_the_repo_path_itself(self):
        cases = {
            "the command": (f"cd {self.repo} && echo 'FAIL: test_old'; exit 1", None, True),
            "a gate-env value": ("echo 'FAIL: test_old'; exit 1", {"APP_DIR": f"{self.repo}/src"}, True),
            "a sibling path named like the repo": (f"echo 'FAIL: test_old'; exit 1 # {self.repo}-v2/run",
                                                   {"APP_DIR": f"{self.repo}-v2"}, False),
        }
        for name, (command, gate_env, blocked) in cases.items():
            with self.subTest(name):
                self.base_log.unlink(missing_ok=True)

                base = full_check.base_run(str(self.repo), command, self.base_log, 60,
                                           env={**os.environ, **(gate_env or {})},
                                           gate_assignments=gate_env)

                self.assertEqual(base is None, blocked)
                self.assertEqual(self.base_log.exists(), not blocked)

    def test_an_inherited_import_path_inside_the_repo_blocks_the_base_run(self):
        (self.repo / "src").mkdir()
        outside = self.scratch / "elsewhere"
        cases = {"PYTHONPATH in the repo": ("PYTHONPATH", f"{outside}{os.pathsep}{self.repo}/src", True),
                 "NODE_PATH in the repo": ("NODE_PATH", f"{self.repo}/node_modules", True),
                 "a relative entry in the repo": ("PYTHONPATH", "src", True),
                 "PYTHONPATH outside the repo": ("PYTHONPATH", str(outside), False),
                 "a sibling named like the repo": ("PYTHONPATH", f"{self.repo}-v2/src", False),
                 "an inherited PWD in the repo": ("PWD", str(self.repo), False)}
        for name, (variable, value, blocked) in cases.items():
            with self.subTest(name):
                base = full_check.base_run(str(self.repo), "echo 'FAIL: test_old'; exit 1", self.base_log, 60,
                                           env={**os.environ, variable: value})

                self.assertEqual(base is None, blocked)

    def test_a_repo_in_a_subfolder_runs_its_check_in_the_same_subfolder_of_the_base_tree(self):
        (self.repo / "pkg").mkdir()
        (self.repo / "pkg" / "app.py").write_text("limit = 1\n")
        self.git("add", "pkg/app.py")
        self.git("commit", "-q", "-m", "pkg")

        base = full_check.base_run(str(self.repo / "pkg"), "test -f app.py && echo 'FAIL: in pkg'; exit 1",
                                   self.base_log, 60)

        self.assertEqual(base.failing_lines, {"FAIL: in pkg"})

    def test_an_untracked_subfolder_with_its_own_dependencies_gets_no_base_run(self):
        (self.repo / "newpkg" / "node_modules").mkdir(parents=True)

        base = full_check.base_run(str(self.repo / "newpkg"), "echo 'FAIL: test_old'; exit 1", self.base_log, 60)

        self.assertIsNone(base)
        self.assertFalse(self.base_log.exists())

    def test_a_django_traceback_in_the_base_run_matches_the_head_run_once_the_temp_paths_are_mapped_back(self):
        traceback = ("FAIL: test_old (shop.tests.OldTest)\n"
                     "Traceback (most recent call last):\n"
                     '  File "{root}/shop/tests.py", line 9, in test_old\n'
                     "    self.assertEqual(1, 2)\n"
                     "AssertionError: 1 != 2\n")
        command = ('printf "FAIL: test_old (shop.tests.OldTest)\\nTraceback (most recent call last):\\n'
                   '  File \\"$PWD/shop/tests.py\\", line 9, in test_old\\n    self.assertEqual(1, 2)\\n'
                   'AssertionError: 1 != 2\\n"; exit 1')
        head_log = self.scratch / "full-check.log"
        head_log.write_text(traceback.format(root=self.repo.resolve()))

        base = full_check.base_run(str(self.repo), command, self.base_log, 60)

        self.assertIn(f'File "{self.repo.resolve()}/shop/tests.py", line 9, in test_old',
                      self.base_log.read_text())
        self.assertTrue(full_check.is_pre_existing(head_log, "failed (exit 1)", base))


class LinkedInstallsTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.scratch = pathlib.Path(scratch.name)
        self.repo = self.scratch / "repo"
        self.repo.mkdir()

    def test_a_dist_info_with_a_direct_url_marked_editable_is_an_editable_install(self):
        dist_info = self.repo / "venv" / "lib" / "python3.12" / "site-packages" / "shop-0.1.dist-info"
        dist_info.mkdir(parents=True)
        (dist_info / "direct_url.json").write_text('{"url": "file:///x", "dir_info": {"editable": true}}')

        self.assertTrue(linked_installs.holds_editable_install(self.repo))

    def test_a_node_modules_symlink_into_the_repo_is_an_editable_install_but_one_into_itself_is_not(self):
        (self.repo / "packages" / "shared").mkdir(parents=True)
        modules = self.repo / "node_modules"
        modules.mkdir()
        (modules / "real").mkdir()
        (modules / "alias").symlink_to(modules / "real", target_is_directory=True)
        self.assertFalse(linked_installs.holds_editable_install(self.repo))

        (modules / "shared").symlink_to(self.repo / "packages" / "shared", target_is_directory=True)

        self.assertTrue(linked_installs.holds_editable_install(self.repo))

    def test_a_scoped_node_modules_symlink_into_the_repo_is_an_editable_install(self):
        (self.repo / "packages" / "shared").mkdir(parents=True)
        scope = self.repo / "node_modules" / "@org"
        scope.mkdir(parents=True)
        (scope / "shared").symlink_to(self.repo / "packages" / "shared", target_is_directory=True)

        self.assertTrue(linked_installs.holds_editable_install(self.repo))

    def test_a_virtualenv_dist_info_marked_editable_is_an_editable_install_only_when_its_url_is_in_the_repo(self):
        dist_info = self.scratch / "elsewhere-env" / "lib" / "python3.12" / "site-packages" / "shop-0.1.dist-info"
        dist_info.mkdir(parents=True)
        env = {"VIRTUAL_ENV": str(self.scratch / "elsewhere-env")}
        urls = {f"file://{self.repo}": True, f"file://{self.scratch}/other-project": False}
        for url, expected in urls.items():
            with self.subTest(url):
                (dist_info / "direct_url.json").write_text(f'{{"url": "{url}", "dir_info": {{"editable": true}}}}')

                self.assertEqual(linked_installs.holds_editable_install(self.repo, env), expected)

    def test_a_conda_environment_that_links_into_the_repo_is_an_editable_install(self):
        site = self.scratch / "conda" / "lib" / "python3.12" / "site-packages"
        site.mkdir(parents=True)
        (site / "shop.egg-link").write_text(f"{self.repo}\n.\n")

        env = {"CONDA_PREFIX": str(self.scratch / "conda")}

        self.assertTrue(linked_installs.holds_editable_install(self.repo, env))


class PhaseExpectedRedTest(unittest.TestCase):
    QUALITY_CHECK = f"{PASSING_SUITE} && exit 1"
    PLAN = ("## Phase Status\n\n- [ ] Phase 1: Totals (risk: low)\n- [ ] Phase 2: Audit (risk: low)\n\n"
            "## Phase 1: Totals\n\nExpected red: `{command}` until Phase 2\n\n## Phase 2: Audit\n")

    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.repo = pathlib.Path(scratch.name)
        self.log = self.repo / "review-gate.log"
        (self.repo / "CLAUDE.md").write_text(f"Quality check: `{self.QUALITY_CHECK}`\n")

    def check(self, *plan_args, expected_red="exit 1", command=QUALITY_CHECK):
        (self.repo / "CLAUDE.md").write_text(f"Quality check: `{command}`\n")
        (self.repo / "plan.md").write_text(self.PLAN.format(command=expected_red))
        argv = [sys.executable, "-B", str(SCRIPT), str(self.repo), "--log", str(self.log), *plan_args]
        return subprocess.run(argv, capture_output=True, text=True, timeout=60)

    def test_the_phase_runs_its_check_without_the_expected_red_step(self):
        completed = self.check("--plan", "plan.md", "--phase", "1")

        self.assertEqual(0, completed.returncode, completed.stdout)
        self.assertIn("expected red: `exit 1` until Phase 2", completed.stdout)

    def test_without_a_plan_the_step_still_fails_the_check(self):
        self.assertEqual(1, self.check().returncode)

    def test_the_whole_check_expected_red_is_not_run(self):
        completed = self.check("--plan", "plan.md", "--phase", "1", expected_red=self.QUALITY_CHECK)

        self.assertEqual(0, completed.returncode, completed.stdout)
        self.assertEqual("full check: not run (expected red until Phase 2)", completed.stdout.splitlines()[0])
        self.assertFalse(self.log.exists())

    def test_a_plan_without_its_phase_or_an_unreadable_plan_is_refused(self):
        self.assertEqual(2, self.check("--plan", "plan.md").returncode)
        self.assertEqual(2, self.check("--plan", "missing.md", "--phase", "1").returncode)


class CappedRunTest(unittest.TestCase):
    """run_check_command starts the check inside the shared capped slice when the machine can run one."""

    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.repo = pathlib.Path(scratch.name)
        self.log = self.repo / "check.log"

    def started_command(self, cap_available):
        with mock.patch.object(memory_cap_scope, "cap_available", return_value=cap_available), \
                mock.patch.object(full_check.subprocess, "Popen") as popen:
            popen.return_value.wait.return_value = 0
            full_check.run_check_command(str(self.repo), "echo hi", self.log, 5, None, None)
        return popen.call_args

    def test_a_capped_machine_runs_the_check_as_the_capped_argv(self):
        call = self.started_command(True)

        argv = call.args[0]
        self.assertIn("--slice=tests.slice", argv)
        self.assertIn("MemoryMax=8G", argv)
        self.assertEqual(["/bin/sh", "-c", "echo hi"], argv[-3:])
        self.assertFalse(call.kwargs.get("shell"))

    def test_the_capped_argv_starts_with_the_absolute_systemd_run_path(self):
        # Popen looks a bare name up in the env it is given, which may lack systemd-run's folder.
        with mock.patch.object(memory_cap_scope, "systemd_run_path", return_value="/opt/sd/bin/systemd-run"):
            call = self.started_command(True)

        self.assertEqual("/opt/sd/bin/systemd-run", call.args[0][0])
        prefix_words = memory_cap_scope.CAPPED_PREFIX_WORDS
        self.assertEqual(list(prefix_words[1:]), call.args[0][1:len(prefix_words)])

    def test_a_machine_without_a_scope_runs_the_plain_shell_command(self):
        call = self.started_command(False)

        self.assertEqual("echo hi", call.args[0])
        self.assertTrue(call.kwargs["shell"])


@unittest.skipUnless(systemd_scope_works(),
                     "systemd-run --user --scope is not available on this machine")
class CappedLiveRunTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.repo = pathlib.Path(scratch.name)
        self.log = self.repo / "check.log"

    def test_the_check_runs_in_the_shared_slice(self):
        exit_code = full_check.run_check_command(str(self.repo), "cat /proc/self/cgroup", self.log, 60, None, None)

        self.assertEqual(0, exit_code)
        self.assertIn("tests.slice", self.log.read_text())

    def test_a_check_past_the_timeout_is_killed_with_nothing_left_running(self):
        pid_file = self.repo / "pid"
        started = []

        exit_code = full_check.run_check_command(
            str(self.repo), f"sleep 30 & echo $! > {pid_file}; wait", self.log, 3, None, started.append)

        self.assertIsNone(exit_code)
        self.assertEqual(1, len(started))
        sleeper = int(pid_file.read_text())
        time.sleep(0.5)
        self.assertFalse(process_group.pid_is_alive(sleeper))
        self.assertFalse(process_group.pid_is_alive(started[0]))


# A normal full run of the dotfiles suite takes about 870 s wall.
DOTFILES_SUITE_WALL_SECONDS = 870


class DefaultLimitTest(unittest.TestCase):
    def test_a_run_with_no_timeout_gets_a_limit_above_a_normal_dotfiles_suite_run(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        repo = pathlib.Path(scratch.name)
        (repo / "CLAUDE.md").write_text(f"Quality check: `{PASSING_SUITE}`\n")
        log = repo / "full-check.log"

        with mock.patch.object(full_check, "run", return_value=("passed", "", {"tree": None})) as run, \
                mock.patch.object(full_check, "print_result"):
            exit_code = full_check.main([str(repo), "--log", str(log)])

        self.assertEqual(exit_code, 0)
        limit = run.call_args.args[3]
        self.assertEqual(limit, full_check.DEFAULT_TIMEOUT_SECONDS)
        self.assertGreaterEqual(limit, 2 * DOTFILES_SUITE_WALL_SECONDS)


class ResolvedPartMismatchTest(unittest.TestCase):
    def test_frontend_only_quality_check_on_backend_only_diff_is_not_run_with_note(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        root = pathlib.Path(scratch.name)
        home = root / "home"
        repo = root / "app"
        (home / ".claude").mkdir(parents=True)
        (repo / "frontend").mkdir(parents=True)
        (repo / "backend").mkdir(parents=True)
        (repo / "frontend" / "index.ts").write_text("export const x = 1;\n")
        (repo / "backend" / "views.py").write_text("def ok(): return 1\n")
        git_env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
                   "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t", "GIT_CONFIG_GLOBAL": "/dev/null"}
        subprocess.run(["git", "init", "-q", str(repo)], check=True, env=git_env)
        subprocess.run(["git", "-C", str(repo), "add", "."], check=True, env=git_env)
        subprocess.run(["git", "-C", str(repo), "commit", "-q", "-m", "base"], check=True, env=git_env)
        (repo / "backend" / "views.py").write_text("def ok(): return 2\n")
        (home / ".claude" / "CLAUDE.local.md").write_text(f"Quality check (app): `cd frontend && {PASSING_SUITE}`\n")
        log = repo / "full-check.log"
        env = {**os.environ, "HOME": str(home), "XDG_STATE_HOME": str(root / "state")}

        completed = subprocess.run(
            [sys.executable, "-B", str(SCRIPT), str(repo), "--log", str(log), "--base", "HEAD"],
            capture_output=True, text=True, timeout=60, env=env,
        )

        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        first_line = completed.stdout.splitlines()[0]
        self.assertTrue(first_line.startswith("full check: not run ("), completed.stdout)
        self.assertNotIn("full check: passed", completed.stdout)
        self.assertIn("backend", first_line)
        self.assertIn("note:", completed.stdout)
        self.assertIn("backend", completed.stdout.split("note:", 1)[1])
        self.assertFalse(log.exists())


if __name__ == "__main__":
    unittest.main()
