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
import full_check_base  # noqa: E402
import full_check_receipt  # noqa: E402
import github_run  # noqa: E402
import memory_cap_scope  # noqa: E402
import process_group  # noqa: E402
import reviewed_tree  # noqa: E402
import suites_on_github  # noqa: E402
from systemd_scope import systemd_scope_works  # noqa: E402

PASSING_SUITE = "echo '3 passed in 0.1s'"
DOTFILES_SUITE_WALL_SECONDS = 870
COLLISION_TEXT = 'django.db.utils.OperationalError: database "test_app" is being accessed by other users'
EXIT_ZERO_FAIL_CASES = (
    "echo '=== 3 failed, 1 passed in 0.1s ==='; true",
    'for n in 1 2 3 4 5 6; do echo "test result: ok. $n passed; 0 failed"; done; '
    "echo '=== 2 failed, 1 passed in 0.1s ==='",
    "printf 'Ran 3 tests in 0.1s\\n\\nFAILED (failures=1)\\n'",
    "printf '  3 passing (9ms)\\n  2 failing\\n'",
    "printf ' 3 pass\\n 2 fail\\n'",
    "printf '# tests 5\\n# pass 3\\n# fail 2\\n'",
    "printf '  2 failed\\n  3 passed (5.2s)\\n'",
    "printf 'ok  \\texample.com/a\\t0.1s\\nFAIL\\texample.com/b\\t0.2s\\n'",
    "printf '9 tests in 2 files, wall-clock 1.0s, sum of per-file seconds 1.5s, 1 failed\\n'",
)
EXIT_ZERO_PASS_CASES = (
    "echo '=== 4 passed in 0.1s ==='",
    "echo '=== 4 passed, 1 xfailed in 0.1s ==='",
    "echo 'test result: ok. 5 passed; 0 failed; 0 ignored'",
    "printf '  3 passing (9ms)\\n'",
    "printf ' 3 pass\\n 0 fail\\n'",
    "printf '# tests 3\\n# pass 3\\n# fail 0\\n'",
    "printf '  3 passed (5.2s)\\n'",
    "printf 'ok  \\texample.com/a\\t0.1s\\n'",
    "echo '9 tests in 2 files, wall-clock 1.0s, sum of per-file seconds 1.5s, 0 failed'",
)


def git(repo, *args, env=None):
    subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", *args], check=True, env=env)


def git_commit_all(repo, msg="base", init=False, branch=None, env=None):
    if init:
        subprocess.run(["git", "init", "-q", *(["-b", branch] if branch else []), str(repo)], check=True, env=env)
    git(repo, "add", "-A", env=env)
    git(repo, "commit", "-q", "-m", msg, env=env)


class FullCheckTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.repo = pathlib.Path(scratch.name)
        self.log = self.repo / "review-gate.log"

    def declare_check(self, command, claude_md=None):
        claude_md = claude_md or ""
        if command is not None and "Quality check:" not in claude_md:
            if "`" in command:
                (self.repo / "declared-check.sh").write_text(command + "\n")
                command = "sh declared-check.sh"
            claude_md += f"\nQuality check: `{command}`\n"
        (self.repo / "CLAUDE.md").write_text(claude_md)

    def cli(self, *extra, repo=None, env=None):
        argv = [sys.executable, "-B", str(SCRIPT), str(repo or self.repo), "--log", str(self.log), *extra]
        return subprocess.run(argv, capture_output=True, text=True, timeout=60, env=env)

    def check(self, command, claude_md=None, timeout=None, env=None):
        self.declare_check(command, claude_md)
        extra = ["--timeout", str(timeout)] if timeout is not None else []
        return self.cli(*extra, env=env)

    def first(self, command, claude_md=None, timeout=None, env=None):
        return self.check(command, claude_md=claude_md, timeout=timeout, env=env).stdout.splitlines()[0]

    def check_rc(self, command, rc, line, **kwargs):
        c = self.check(command, **kwargs)
        self.assertEqual((c.returncode, c.stdout.splitlines()[0]), (rc, line))
        return c

    def run_res(self, command, timeout=60, **kwargs):
        return full_check.run(self.repo, command, self.log, timeout, **kwargs)[0]

    def missing_module_check(self, module):
        return self.check(f"echo \"ModuleNotFoundError: No module named '{module}'\"; exit 1")

    def collide_times(self, collisions):
        counter = self.repo / "runs"
        return (
            f'echo x >> "{counter}"; if [ "$(wc -l < "{counter}")" -le {collisions} ]; '
            f"then echo '{COLLISION_TEXT}'; exit 1; fi; echo '3 passed in 0.1s'"
        )

    def commit_two_parts_and_touch_the_frontend(self):
        (self.repo / "package.json").write_text('{"scripts": {"lint": "eslint ."}}')
        (self.repo / "pytest.ini").write_text("[pytest]\naddopts = -q\n")
        git_commit_all(self.repo, "parts", init=True)
        (self.repo / "app.js").write_text("1\n")

    def commit_python_part_and_touch_a_frontend_subfolder_file(self):
        (self.repo / "pytest.ini").write_text("[pytest]\naddopts = -q\n")
        git_commit_all(self.repo, "python part", init=True)
        (self.repo / "frontend" / "src").mkdir(parents=True)
        (self.repo / "frontend" / "src" / "App.tsx").write_text("export const App = () => null\n")

    def committed_repo(self):
        subprocess.run(["git", "-C", str(self.repo), "init", "-q"], check=True)
        self.declare_check(f"touch {self.repo}/ran")
        return fake_gh.commit_in(self.repo)

    def finished_row(self):
        _started, rows = full_check_receipt.latest_run(self.repo)
        return next(row for row in rows if row.get("kind") == full_check_receipt.FINISHED)

    def finished_row_of_ci_run(self, text):
        result, _tail, _details = full_check.run(self.repo, f"touch {self.repo}/ran", self.log, 120, ci_run=text)
        self.assertFalse((self.repo / "ran").exists())
        started, rows = full_check_receipt.latest_run(self.repo)
        self.assertIsNone(started["command"])
        self.assertEqual([r for r in rows if r.get("kind") == full_check_receipt.STEP], [])
        finished = [r for r in rows if r.get("kind") == full_check_receipt.FINISHED]
        self.assertEqual(len(finished), 1)
        self.assertEqual(finished[0]["result"], result)
        return finished[0]

    def run_main_with_setting(self, text="on\n", ci_gate=None, base=None):
        source = suites_setting_file.setting_source(self, text)
        argv = [str(self.repo), "--log", str(self.log)]
        if base:
            argv += ["--base", base]
        if ci_gate:
            argv += ["--ci-gate", ci_gate]
        with mock.patch.dict(os.environ), contextlib.redirect_stdout(io.StringIO()) as printed:
            os.environ.pop(suites_on_github.SUITES_ON_GITHUB_OFF, None)
            code = full_check.main(argv, source=source)
        return code, printed.getvalue()

    def plant_workflow(self):
        workflows = self.repo / ".github" / "workflows"
        workflows.mkdir(parents=True, exist_ok=True)
        (workflows / github_run.WORKFLOW).write_text("name: tests\n")

    def env_with_home(self, local_text=None):
        home = self.repo.parent / (self.repo.name + "-home")
        (home / ".claude").mkdir(parents=True, exist_ok=True)
        self.addCleanup(shutil.rmtree, home, ignore_errors=True)
        if local_text is not None:
            (home / ".claude" / "CLAUDE.local.md").write_text(local_text)
        return {**os.environ, "HOME": str(home)}

    def test_pyenv_version_pinning_and_worktrees(self):
        pyenv_root = self.repo / "pyenv-root"
        shim = pyenv_root / "shims" / "python3"
        shim.parent.mkdir(parents=True)
        shim.write_text("#!/bin/sh\necho pinned python3\n")
        shim.chmod(0o755)
        self.check("command -v python3", env={**os.environ, "PYENV_ROOT": str(pyenv_root)})
        self.assertNotIn(str(pyenv_root), self.log.read_text())
        (self.repo / ".python-version").write_text("3.12.4\n")
        completed = self.check("python3", env={**os.environ, "PYENV_ROOT": str(pyenv_root)})
        self.assertEqual(
            completed.stdout.splitlines()[0], "full check: unverified (exit 0, no test result shown)", completed.stdout
        )
        self.assertEqual(self.log.read_text(), "pinned python3\n")
        main_checkout, linked = self.repo / "main", self.repo / "linked"
        subprocess.run(["git", "init", "-q", str(main_checkout)], check=True)
        git(main_checkout, "commit", "-q", "--allow-empty", "-m", "base")
        git(main_checkout, "worktree", "add", "-q", str(linked))
        (main_checkout / ".python-version").write_text("3.12.4\n")
        self.repo = linked
        completed = self.check('echo "version=$PYENV_VERSION"')
        self.assertIn("version=3.12.4", completed.stdout + self.log.read_text())

    def test_collision_retry_and_targeted_unreadable_command(self):
        def fake_cmd(_repo, _command, log, _timeout, _env, _on_start):
            pathlib.Path(log).write_text("ok\n")
            return 0

        with mock.patch.object(full_check, "run_check_command", fake_cmd):
            res = self.run_res("npm test; ls *(.)", receipt=False, targeted=True)
        self.assertEqual(full_check.UNVERIFIED, res)
        with mock.patch.object(full_check.collision_retry, "wait_out_collision") as wait:
            self.assertEqual(full_check.PASSED, self.run_res(self.collide_times(1), 120, receipt=False))
            wait.assert_called_once_with()
            wait.reset_mock()
            (self.repo / "runs").unlink()
            res = self.run_res(self.collide_times(5), 120, receipt=False)
            wait.assert_called_once_with()
            self.assertEqual(2, len((self.repo / "runs").read_text().splitlines()))
            self.assertTrue(full_check.is_setup_fault_result(res), res)
            self.assertIn("test database collision", res)
            self.assertIn("gate-env.json", res)
            self.assertFalse(full_check.is_failure(res), res)
            joined = check_parts.join_parts(
                [
                    ("python", [f"echo '{COLLISION_TEXT}'; (exit 1)"]),
                    ("package", ["echo 'FAIL: test_x (a.B)'; (exit 1)"]),
                ]
            )
            self.assertTrue(full_check.is_failure(self.run_res(joined, 120, receipt=False)))
            (self.repo / "runs").unlink()
            own = "echo 'FAILED: lint duplicate-check'; " + self.collide_times(5)
            self.assertTrue(full_check.is_setup_fault_result(self.run_res(own, 120, receipt=False)))
            wait.reset_mock()
            (self.repo / "runs").unlink()
            short_t = full_check.collision_retry.MIN_COMMAND_SECONDS + 10
            res = self.run_res(self.collide_times(1), short_t, receipt=False)
            wait.assert_not_called()
            self.assertEqual(1, len((self.repo / "runs").read_text().splitlines()))
            self.assertTrue(full_check.is_setup_fault_result(res), res)
            ok_cmd = f"echo '{COLLISION_TEXT}'; echo '3 passed in 0.1s'"
            self.assertEqual(full_check.PASSED, self.run_res(ok_cmd, receipt=False))
            wait.assert_not_called()
            self.assertEqual("failed (exit 1)", self.run_res("echo 'FAIL: test_x (a.T)'; exit 1", receipt=False))
            wait.assert_not_called()

    def test_missing_modules_and_dependency_declarations(self):
        (self.repo / "requirements-dev.txt").write_text("# dev tools\n-r requirements.txt\nruff==0.6.9\n")
        gap = "full check: not run (environment gap: No module named 'ruff')"
        c = self.missing_module_check("ruff")
        self.assertEqual((c.returncode, c.stdout.splitlines()[0]), (0, gap))
        ahead = "echo \"ModuleNotFoundError: No module named 'ruff'\"; echo ERR_PNPM_NO_IMPORTER_MANIFEST_FOUND; exit 1"
        self.assertEqual(self.first(ahead), gap)
        (self.repo / "requirements.txt").write_text("flask>=3\n")
        c = self.missing_module_check("requests")
        self.assertEqual((c.returncode, c.stdout.splitlines()[0]), (1, "full check: failed (exit 1)"))
        self.assertEqual(
            self.first("echo \"ModuleNotFoundError: No module named 'requests'\"; exit 2"),
            "full check: failed (exit 2)",
        )
        (self.repo / "orders").mkdir()
        local = self.missing_module_check("orders.totals")
        self.assertEqual((local.returncode, local.stdout.splitlines()[0]), (1, "full check: failed (exit 1)"))
        dep_files = {
            "pyproject.toml": (
                '[project]\ndependencies = ["Typing_Extensions>=4"]\n'
                '[project.optional-dependencies]\ndev = ["pytest-cov"]\n'
                '[dependency-groups]\nlint = ["mypy", {include-group = "test"}]\n'
                '[tool.poetry.group.docs.dependencies]\nsphinx = "^7"\n'
            ),
            "setup.cfg": "[options]\ninstall_requires =\n    attrs>=23\n[options.extras_require]\nyaml = PyYAML\n",
            "Pipfile": '[packages]\nrich = "*"\n[dev-packages]\nblack = "*"\n',
        }
        for name, text in dep_files.items():
            (self.repo / name).write_text(text)
        for module in ("typing_extensions", "pytest_cov", "mypy", "sphinx.ext", "attrs", "yaml", "rich", "black"):
            with self.subTest(module=module):
                res = self.missing_module_check(module)
                self.assertTrue(
                    res.stdout.startswith("full check: not run" if module != "yaml" else "full check: failed")
                )

    def test_missing_tools_and_joined_parts(self):
        pipenv_gap = "full check: not run (environment gap: pipenv not found on PATH)"
        comp = self.check_rc("echo 'bash: pipenv: command not found'; exit 127", 0, pipenv_gap)
        self.assertNotIn("summary:", comp.stdout)
        exit1 = self.first("echo 'bash: pipenv: command not found'; exit 1")
        self.assertNotIn("environment gap", exit1)
        self.assertEqual(exit1, "full check: failed (exit 1)")
        gap = "sh -c \"echo 'bash: pipenv: command not found'; exit 127\""
        for parts in (
            [("package", [PASSING_SUITE]), ("python", [gap])],
            [("python", [gap]), ("package", [PASSING_SUITE])],
        ):
            with self.subTest(order=[n for n, _ in parts]):
                c = self.check(check_parts.join_parts(parts))
                self.assertEqual(pipenv_gap, c.stdout.splitlines()[0])
                self.assertIn("summary: 3 passed in 0.1s", c.stdout)
                self.assertIn("FAILED PARTS: python", self.log.read_text())
        c = self.check(
            check_parts.join_parts([("package", ["echo 'FAIL: test_x (a.B)'; (exit 1)"]), ("python", [PASSING_SUITE])])
        )
        self.assertEqual("full check: failed (exit 1)", c.stdout.splitlines()[0])
        self.assertIn("FAILED PARTS: package", c.stdout)
        (self.repo / "requirements.txt").write_text("ruff==0.6.9\nblack==24.1\n")
        failing = ("package", ["echo 'Tests  1 failed | 3 passed'; (exit 1)"])
        missing_tool = ("python", [gap])
        ruff_err = "echo \"ModuleNotFoundError: No module named 'ruff'\""
        missing_mod = ("python", [f"{ruff_err}; (exit 1)"])
        two_gaps = ("python", [f"{ruff_err}; echo \"ModuleNotFoundError: No module named 'black'\"; (exit 1)"])
        for gap_part in (missing_tool, missing_mod, two_gaps):
            for parts in ([failing, gap_part], [gap_part, failing]):
                self.check_rc(check_parts.join_parts(parts), 1, "full check: failed (exit 1)")
        pnpm = ("package", ["sh -c \"echo 'bash: pnpm: command not found'; exit 127\""])
        self.assertEqual(
            "full check: not run (environment gap: pnpm not found on PATH)",
            self.first(check_parts.join_parts([pnpm, missing_tool])),
        )
        mod_pkg = ("package", [f"{ruff_err}; (exit 1)"])
        for parts in ([mod_pkg, missing_tool], [missing_tool, mod_pkg]):
            self.assertEqual(
                "full check: not run (environment gap: No module named 'ruff')",
                self.first(check_parts.join_parts(parts)),
            )

    def test_diff_narrowed_parts_and_resolution(self):
        self.commit_two_parts_and_touch_the_frontend()
        self.assertEqual("npm run lint", full_check.resolved_check(self.repo, base="HEAD").command)
        whole_check = full_check.configured_check_command(self.repo)
        self.assertTrue("pytest" in whole_check and "npm run lint" in whole_check)
        completed = self.cli("--base", "HEAD", "--", "npm run lint")
        self.assertIn("command: npm run lint", completed.stdout.splitlines())
        self.assertNotIn("the handed command is not run", completed.stderr)
        started, _ = full_check_receipt.latest_run(self.repo)
        self.assertEqual("npm run lint", started["configured"])
        self.log.unlink(missing_ok=True)
        full_check.run(self.repo, full_check.configured_check_command(self.repo, "HEAD"), self.log, 60, base="HEAD")
        started, _ = full_check_receipt.latest_run(self.repo)
        self.assertEqual(("npm run lint", "npm run lint"), (started["command"], started["configured"]))
        (self.repo / "plan.md").write_text(
            "## Phase Status\n\n- [ ] Phase 1: Totals (risk: low)\n- [ ] Phase 2: Audit (risk: low)\n\n"
            "## Phase 1: Totals\n\nExpected red: `npm run lint` until Phase 2\n\n## Phase 2: Audit\n"
        )
        cmd, left_out = full_check.phase_check(self.repo, whole_check, "plan.md", "1")
        self.assertTrue("npm run lint" not in cmd and "pytest" in cmd)
        self.assertEqual(["npm run lint"], [e["command"] for e in left_out])
        full_check.run(self.repo, whole_check, self.log, 60)
        self.assertEqual(whole_check, full_check_receipt.latest_run(self.repo)[0]["command"])
        self.assertIn(f"command: {whole_check}", self.cli().stdout)
        for kwargs, count in (({}, 1), ({"base": "HEAD"}, 1), ({"receipt": False}, 0)):
            with mock.patch.object(full_check, "resolved_check", wraps=full_check.resolved_check) as resolved:
                full_check.run(self.repo, whole_check if count else "true", self.log, 60, **kwargs)
            self.assertEqual(count, resolved.call_count)
        (self.repo / "mod.py").write_text("x = 1\n")
        git_commit_all(self.repo, "module")
        (self.repo / "mod.py").unlink()
        (self.repo / "app.js").write_text("2\n")
        del_cmd = full_check.resolved_check(self.repo, base="HEAD").command
        self.assertTrue("pytest" in del_cmd and "npm run lint" in del_cmd)

    def test_output_reporting_failures_paths_and_timeout(self):
        c = self.check(PASSING_SUITE)
        self.assertEqual((c.returncode, self.log.read_text()), (0, "3 passed in 0.1s\n"))
        self.assertEqual(
            c.stdout.splitlines(), ["full check: passed", f"command: {PASSING_SUITE}", "summary: 3 passed in 0.1s"]
        )
        self.log = self.repo / "missing" / "nested" / "review-gate.log"
        self.assertEqual((self.check(PASSING_SUITE).returncode, self.log.read_text()), (0, "3 passed in 0.1s\n"))
        self.log = self.repo / "review-gate.log"
        unv_exp = (
            "full check: unverified (exit 0, no test result shown)\n"
            "command: echo 496 tests registered\nsummary: not found"
        )
        self.assertEqual(self.check("echo 496 tests registered").stdout.splitlines(), unv_exp.splitlines())
        self.assertTrue(full_check.is_unverified("unverified (exit 0, no test result shown)"))
        self.assertFalse(full_check.is_unverified("passed"))
        self.assertEqual(
            self.check("echo '3 passed in 0.1s'; echo '  8 passing (2ms)'").stdout.splitlines()[2],
            "summary: 3 passed in 0.1s | 8 passing (2ms)",
        )
        for name in ("review-gate-....log", "review-gate-<branch>.log", "review-gate->x.log"):
            self.log = self.repo / name
            self.assertEqual((self.check(PASSING_SUITE).returncode, self.log.exists()), (2, False))
        self.log = self.repo / "review-gate.log"
        fail = self.check("echo the rounding test failed; exit 3")
        fail_exp = (
            "full check: failed (exit 3)\ncommand: echo the rounding test failed; exit 3\nthe rounding test failed"
        )
        self.assertEqual((fail.returncode, fail.stdout.splitlines()), (1, fail_exp.splitlines()))
        lint = self.check(
            "printf 'C901 `command_asks_done` is too complex (12 > 10)\\n  --> app.py:12:5\\n'; "
            "for n in $(seq 1 60); do echo \"test_$n OK\"; done; echo '60 tests, 0 failed'; echo 'FAILED: lint'; exit 1"
        )
        lint_exp = (
            "full check: failed (exit 1)\ncommand: sh declared-check.sh\n"
            "C901 `command_asks_done` is too complex (12 > 10)\n  --> app.py:12:5\nFAILED: lint"
        )
        self.assertEqual(lint.stdout.splitlines(), lint_exp.splitlines())
        fail_line = "FAIL: test_rounding (test_money.MoneyTest)"
        self.assertIn(fail_line, self.check(f"echo '{fail_line}'; echo 'Ran 9 tests'; exit 1").stdout.splitlines())
        for command in (
            "git init -q && git diff --exit-code missing/schema.json",
            "cd missing-dir && true",
            "python3 missing/manage.py test",
            "echo 'ERROR: file or directory not found: missing/test_x.py'; exit 4",
        ):
            c = self.check(command)
            first = c.stdout.splitlines()[0]
            self.assertEqual(c.returncode, 0, c.stdout)
            self.assertTrue(first.startswith("full check: not run (check-command error: ") and "missing" in first)
        self.setUp()
        mixed_cmd = (
            f"echo '{fail_line}'; echo 'ERROR: file or directory not found: missing/test_x.py'; "
            "echo 'FAILED PARTS: package python'; exit 1"
        )
        self.check_rc(mixed_cmd, 1, "full check: failed (exit 1)")
        for marker in (
            "ERR_PNPM_NO_IMPORTER_MANIFEST_FOUND",
            "ERR_PNPM_BAD_PM_VERSION  This project is configured to use v9",
        ):
            self.check_rc(f"echo '{marker}'; exit 1", 1, "full check: setup fault (exit 1)")
        ft = "FAILED tests/test_totals.py::test_rounding"
        self.assertEqual(self.check(f"echo '{ft}'; seq 1 100; exit 1").stdout.splitlines()[2:4], ["Failing tests:", ft])
        pid_file = self.repo / "sleeper.pid"
        self.check_rc(f"sleep 30 & echo $! > {pid_file}; wait", 0, "full check: not run (timeout)", timeout=1)
        time.sleep(0.2)
        with self.assertRaises(ProcessLookupError):
            os.kill(int(pid_file.read_text()), 0)
        self.setUp()
        (self.repo / "pkg").mkdir()
        (self.repo / "pkg" / "schema.json").write_text("{}\n")
        git_commit_all(self.repo, "base", init=True)
        git(self.repo, "rm", "-q", "-r", "pkg")
        for command in ("git diff --exit-code pkg/schema.json", "cd pkg && true"):
            c = self.check(command)
            self.assertEqual(c.returncode, 1, c.stdout)
            self.assertTrue(c.stdout.startswith("full check: failed"), c.stdout)

    def test_ci_runs_caller_skip_and_suites_on_github_setting(self):
        self.check_rc(None, 0, "full check: not run (CI)", claude_md="# Repo\n\n- Full suite: CI\n")
        subprocess.run(["git", "-C", str(self.repo), "init", "-q"], check=True)
        for folder in ("frontend", "backend"):
            (self.repo / folder).mkdir()
            (self.repo / folder / "main.txt").write_text("base\n")
        fake_gh.commit_in(self.repo)
        (self.repo / "backend" / "main.txt").write_text("changed\n")
        for claude_md, in_ci in (("# Repo\n\n- Full suite: CI\n", True), ("# Repo\n", False)):
            self.declare_check("cd frontend && ruff check .", claude_md)
            res = self.run_res("cd frontend && ruff check .", base="HEAD")
            self.assertIs(res == full_check.NOT_RUN_CI, in_ci, res)
            self.assertIs(self.finished_row()["satisfied"], in_ci)
        self.setUp()
        head = self.committed_repo()
        fake_gh.patch_path(self, stdout=fake_gh.run_json(head_sha=head))
        url, touch = "https://ci.example/actions/runs/42", f"touch {self.repo}/ran"
        res = self.run_res(touch, 120, receipt=False, ci_run=url)
        self.assertEqual(res, full_check.caller_ci_result(url))
        self.assertTrue(res.startswith(full_check_base.NOT_RUN_CALLER_CI_PREFIX) and url in res)
        self.assertFalse((self.repo / "ran").exists() or full_check.is_failure(res))
        fin = self.finished_row_of_ci_run("run 7")
        self.assertTrue(fin["satisfied"] and fin["ci"] and fin["result"] == full_check.caller_ci_result("run 7"))
        for stdout, expected in (
            (fake_gh.run_json(head_sha="0" * 40), "not on HEAD"),
            (fake_gh.run_json(status="queued", conclusion="", head_sha=head), "queued"),
            (fake_gh.run_json(conclusion="failure", head_sha=head), "failure"),
            ("not json", "printed no JSON"),
        ):
            fake_gh.patch_path(self, stdout=stdout)
            f = self.finished_row_of_ci_run("run 7")
            self.assertFalse(f["satisfied"])
            self.assertTrue(
                f["result"].startswith("not run (CI gate: run 7); not verified: ") and expected in f["result"]
            )
        fake_gh.patch_path(self, stdout=fake_gh.run_json(head_sha=head))
        no_id = self.finished_row_of_ci_run("run-42")
        self.assertFalse(no_id["satisfied"])
        self.assertIn("names no CI run id", no_id["result"])
        self.assertEqual(
            self.run_res("true", 120, ci_run="run 7", setting_skipped=True), full_check.caller_ci_result("run 7")
        )
        self.assertNotIn("skipped_by", self.finished_row())
        calls = self.repo / "gh-calls"
        fake_gh.patch_path(self, args_file=calls)
        self.declare_check(PASSING_SUITE)
        self.assertEqual(self.run_res(PASSING_SUITE, 120), full_check.PASSED)
        self.assertFalse(calls.exists())
        res = self.run_res(touch, 120, skipped=True)
        self.assertEqual(res, "not run (skipped by the caller)")
        self.assertFalse((self.repo / "ran").exists() or full_check.is_failure(res))
        self.assertTrue(self.finished_row()["satisfied"])
        res = self.run_res(touch, 120, setting_skipped=True)
        self.assertEqual(res, "not run (skipped by the suites-on-GitHub setting)")
        fin = self.finished_row()
        self.assertTrue(fin["satisfied"] and fin["skipped"] and fin["skipped_by"] == "setting")
        self.assertEqual(
            self.run_res("true", 120, skipped=True, setting_skipped=True), full_check.NOT_RUN_CALLER_SKIPPED
        )
        self.assertNotIn("skipped_by", self.finished_row())

    def test_main_suites_on_github_setting_modes(self):
        head = self.committed_repo()
        self.plant_workflow()
        code, printed = self.run_main_with_setting()
        self.assertTrue(
            code == 0 and f"full check: {full_check.NOT_RUN_SETTING_SKIPPED}" in printed and "command: none" in printed
        )
        self.assertFalse((self.repo / "ran").exists())
        older = "0" * 40
        for stdout in (
            fake_gh.run_json(conclusion="failure", head_sha=head),
            fake_gh.run_json(conclusion="failure", head_sha=older),
            fake_gh.run_json(status="in_progress", conclusion="", head_sha=older),
            "not json",
        ):
            fake_gh.patch_path(self, stdout=stdout)
            self.run_main_with_setting(ci_gate="run 7")
            self.assertFalse(self.finished_row()["satisfied"])
        if shutil.which("ruff"):
            (self.repo / "ruff.toml").write_text('[lint]\nselect = ["F"]\n')
            base = fake_gh.commit_in(self.repo)
            (self.repo / "committed.py").write_text("import os\n")
            fake_gh.commit_in(self.repo)
            code, printed = self.run_main_with_setting(base=base)
            self.assertEqual(code, 1)
            self.assertIn("committed.py", printed)
            self.assertFalse(self.finished_row()["satisfied"])
        for text in ("off\n", "on\n"):
            self.setUp()
            subprocess.run(["git", "-C", str(self.repo), "init", "-q"], check=True)
            self.declare_check(f"touch {self.repo}/ran")
            self.run_main_with_setting(text)
            self.assertTrue((self.repo / "ran").exists())
        self.setUp()
        subprocess.run(["git", "-C", str(self.repo), "init", "-q"], check=True)
        self.plant_workflow()
        self.declare_check(f"ruff check . > {self.repo}/ran", "# Repo\n\n- Full suite: CI\n")
        self.run_main_with_setting()
        self.assertTrue((self.repo / "ran").exists())
        self.declare_check("bash tests/run.sh", "# Repo\n\n- Full suite: CI\n")
        code, printed = self.run_main_with_setting()
        self.assertEqual(code, 0)
        self.assertIn("full check: not run (skipped by the suites-on-GitHub setting)", printed)

    def test_no_part_discovery_local_overrides_and_ci_markers(self):
        self.commit_python_part_and_touch_a_frontend_subfolder_file()
        self.assertIsNone(full_check.configured_check_command(self.repo, "HEAD"))
        res = self.run_res(None, base="HEAD")
        self.assertEqual(
            (res, full_check.fault_note(res)), ("not run (the change touches no part of the discovered check)", "")
        )
        self.assertTrue(self.finished_row()["satisfied"])
        self.assertFalse(full_check.discovered_check_narrowed_away(self.repo, None))
        self.assertTrue(full_check.discovered_check_narrowed_away(self.repo, "HEAD"))
        left_out = [{"command": "npm run lint", "until": "2"}]
        exp_red = expected_red.not_run_result(left_out)
        self.assertEqual(full_check.no_command_result(True, [], narrowed_away=True), full_check.NOT_RUN_CI)
        self.assertEqual(full_check.no_command_result(False, left_out, narrowed_away=True), exp_red)
        self.assertEqual(full_check.no_command_result(False, [], narrowed_away=False), full_check.NOT_RUN_NO_CHECK)
        self.assertEqual(self.run_res(None, base="HEAD", left_out=left_out), exp_red)
        c = self.cli("--base", "HEAD", env=self.env_with_home())
        self.assertEqual((c.returncode, c.stdout.splitlines()[0]), (0, f"full check: {full_check.NOT_RUN_NO_PART}"))
        self.assertNotIn("Quality check", c.stdout)
        (self.repo / "CLAUDE.md").write_text("# Repo\n\n- Full suite: CI\n")
        self.assertEqual(self.run_res(None, base="HEAD"), full_check.NOT_RUN_CI)
        self.setUp()
        (self.repo / "README.md").write_text("x\n")
        git_commit_all(self.repo, "init", init=True)
        (self.repo / "app.js").write_text("1\n")
        self.assertEqual(self.run_res(None, base="HEAD"), full_check.NOT_RUN_NO_CHECK)
        self.setUp()
        home = self.env_with_home()
        no_chk = self.check_rc(None, 0, f"full check: {full_check.NOT_RUN_NO_CHECK}", claude_md="# Repo\n", env=home)
        self.assertIn(f"note: {full_check_base.NO_CHECK_NOTE}", no_chk.stdout.splitlines())
        (self.repo / "Makefile").write_text(f"check:\n\t@{PASSING_SUITE}\n")
        mk = self.check_rc(None, 0, "full check: passed", claude_md="# Repo\n", env=home)
        self.assertIn("command: make check", mk.stdout.splitlines())
        (self.repo / "Makefile").write_text("check:\n\t@exit 1\n")
        self.assertEqual(self.first(PASSING_SUITE, env=home), "full check: passed")
        self.assertEqual(self.first(None, claude_md="- Full suite: CI\n", env=home), "full check: not run (CI)")
        local = self.check(
            "exit 1", env=self.env_with_home(f"Quality check ({self.repo.name}): `echo '9 passed in 0.1s'`\n")
        )
        self.assertIn("command: echo '9 passed in 0.1s'", local.stdout.splitlines())
        self.assertEqual(
            self.first(PASSING_SUITE, env=self.env_with_home("Quality check (other): `exit 1`\n")), "full check: passed"
        )
        self.assertEqual(
            self.first(None, claude_md="# Repo\n", env=self.env_with_home(f"Full suite ({self.repo.name}): CI\n")),
            "full check: not run (CI)",
        )
        marker = self.repo / "ran"
        self.declare_check(PASSING_SUITE)
        handed = self.cli("--", f"touch {marker}")
        self.assertEqual(handed.stdout.splitlines()[0], "full check: passed")
        self.assertIn("the handed command is not run", handed.stderr)
        self.assertFalse(marker.exists())
        ci_only = "full check: passed (check only; CI runs the full suite)"
        ci_chk = self.check(f"touch {marker}", claude_md=f"- Full suite: CI\n- Quality check: `touch {marker}`\n")
        self.assertEqual([ci_only, f"command: touch {marker}"], ci_chk.stdout.splitlines())
        self.assertTrue(marker.exists())
        sec_ci = (
            "# Repo\n\n## Full test suite\n\nThe full suite runs in CI on every push.\n\n"
            "## Checks\n\nQuality check: `true`\n"
        )
        self.assertEqual(self.first("true", claude_md=sec_ci), ci_only)
        sec_loc = (
            "## Full suite\n\nRun it locally before you push.\n\n## Deploy\n\n"
            "CI deploys on merge.\n\nQuality check: `true`\n"
        )
        self.assertEqual(self.first("true", claude_md=sec_loc), "full check: unverified (exit 0, no test result shown)")
        self.check_rc(
            "exit 3", 1, "full check: failed (exit 3)", claude_md="- Full suite: CI\n- Quality check: `exit 3`\n"
        )
        for line in ("Full suite: ci", "Full-suite: CI", "Full suite CI", "Full suite: CI runs it"):
            self.assertEqual(self.first(PASSING_SUITE, claude_md=line + "\n"), "full check: passed")
        self.assertEqual(
            self.first("printf 'Ran 4 tests in 0.1s\\n\\nOK (expected failures=1)\\n'"), "full check: passed"
        )

    def test_declared_pytest_and_exit_zero_summaries(self):
        marker = self.repo / "ran"
        fake_pytest = self.repo / "bin" / "pytest"
        fake_pytest.parent.mkdir()
        fake_pytest.write_text(f"#!/bin/sh\ntouch {marker}\necho '3 passed in 0.1s'\n")
        fake_pytest.chmod(0o755)
        env = {**os.environ, "PATH": f"{fake_pytest.parent}{os.pathsep}{os.environ['PATH']}"}
        (self.repo / "CLAUDE.md").write_text(f"Quality check: `pytest tests/ && {PASSING_SUITE}`\n")
        self.assertEqual(self.run_res("pytest tests/", env=env), full_check.PASSED)
        self.assertTrue(marker.exists())
        marker.unlink()
        (self.repo / "tests").mkdir()
        declared = f"touch {marker}; pytest tests/"
        self.assertEqual(
            self.first(declared, claude_md=f"Quality check: `{declared}`\n", env=env), "full check: passed"
        )
        self.assertTrue(marker.exists())
        for command in EXIT_ZERO_FAIL_CASES:
            self.check_rc(command, 1, "full check: failed (exit 0, summary reports failures)")
        self.assertTrue(full_check.is_failure("failed (exit 0, summary reports failures)"))
        for command in EXIT_ZERO_PASS_CASES:
            self.check_rc(command, 0, "full check: passed")

    def test_phase_expected_red_and_default_limit(self):
        qc = f"{PASSING_SUITE} && exit 1"
        plan = (
            "## Phase Status\n\n- [ ] Phase 1: Totals (risk: low)\n- [ ] Phase 2: Audit (risk: low)\n\n"
            "## Phase 1: Totals\n\nExpected red: `{command}` until Phase 2\n\n## Phase 2: Audit\n"
        )

        def run_phase(*plan_args, exp="exit 1"):
            self.declare_check(qc)
            (self.repo / "plan.md").write_text(plan.format(command=exp))
            return self.cli(*plan_args)

        c = run_phase("--plan", "plan.md", "--phase", "1")
        self.assertEqual(0, c.returncode, c.stdout)
        self.assertIn("expected red: `exit 1` until Phase 2", c.stdout)
        self.assertEqual(1, run_phase().returncode)
        self.log.unlink(missing_ok=True)
        whole = run_phase("--plan", "plan.md", "--phase", "1", exp=qc)
        self.assertEqual(
            (0, "full check: not run (expected red until Phase 2)"), (whole.returncode, whole.stdout.splitlines()[0])
        )
        self.assertFalse(self.log.exists())
        self.assertEqual(2, run_phase("--plan", "plan.md").returncode)
        self.assertEqual(2, run_phase("--plan", "missing.md", "--phase", "1").returncode)
        self.declare_check(PASSING_SUITE)
        with (
            mock.patch.object(full_check, "run", return_value=("passed", "", {"tree": None})) as run,
            mock.patch.object(full_check, "print_result"),
        ):
            self.assertEqual(full_check.main([str(self.repo), "--log", str(self.log)]), 0)
        limit = run.call_args.args[3]
        self.assertEqual(limit, full_check.DEFAULT_TIMEOUT_SECONDS)
        self.assertGreaterEqual(limit, 2 * DOTFILES_SUITE_WALL_SECONDS)

    def test_capped_run_argv_and_fallback(self):
        def started_command(cap_available):
            with (
                mock.patch.object(memory_cap_scope, "cap_available", return_value=cap_available),
                mock.patch.object(full_check.subprocess, "Popen") as popen,
            ):
                popen.return_value.wait.return_value = 0
                full_check.run_check_command(str(self.repo), "echo hi", self.log, 5, None, None)
            return popen.call_args

        call = started_command(True)
        self.assertTrue("--slice=tests.slice" in call.args[0] and "MemoryMax=8G" in call.args[0])
        self.assertEqual((["/bin/sh", "-c", "echo hi"], False), (call.args[0][-3:], bool(call.kwargs.get("shell"))))
        with mock.patch.object(memory_cap_scope, "systemd_run_path", return_value="/opt/sd/bin/systemd-run"):
            abs_call = started_command(True)
        prefix = memory_cap_scope.CAPPED_PREFIX_WORDS
        self.assertEqual(["/opt/sd/bin/systemd-run", *prefix[1:]], abs_call.args[0][: len(prefix)])
        plain = started_command(False)
        self.assertEqual(("echo hi", True), (plain.args[0], plain.kwargs["shell"]))

    @unittest.skipUnless(systemd_scope_works(), "systemd-run --user --scope is not available on this machine")
    def test_capped_live_run_and_timeout_kill(self):
        self.assertEqual(
            0, full_check.run_check_command(str(self.repo), "cat /proc/self/cgroup", self.log, 60, None, None)
        )
        self.assertIn("tests.slice", self.log.read_text())
        pid_file, started = self.repo / "pid", []
        code = full_check.run_check_command(
            str(self.repo), f"sleep 30 & echo $! > {pid_file}; wait", self.log, 3, None, started.append
        )
        self.assertIsNone(code)
        self.assertEqual(1, len(started))
        time.sleep(0.5)
        self.assertFalse(
            process_group.pid_is_alive(int(pid_file.read_text())) or process_group.pid_is_alive(started[0])
        )

    def test_frontend_only_quality_check_on_backend_only_diff_is_not_run_with_note(self):
        home, repo = self.repo / "home", self.repo / "app"
        for folder in (home / ".claude", repo / "frontend", repo / "backend"):
            folder.mkdir(parents=True)
        (repo / "frontend" / "index.ts").write_text("export const x = 1;\n")
        (repo / "backend" / "views.py").write_text("def ok(): return 1\n")
        git_commit_all(repo, "base", init=True, env={**os.environ, "GIT_CONFIG_GLOBAL": "/dev/null"})
        (repo / "backend" / "views.py").write_text("def ok(): return 2\n")
        (home / ".claude" / "CLAUDE.local.md").write_text(f"Quality check (app): `cd frontend && {PASSING_SUITE}`\n")
        self.log = repo / "full-check.log"
        completed = self.cli(
            "--base",
            "HEAD",
            repo=repo,
            env={**os.environ, "HOME": str(home), "XDG_STATE_HOME": str(self.repo / "state")},
        )
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        first_line = completed.stdout.splitlines()[0]
        self.assertTrue(first_line.startswith("full check: not run (") and "backend" in first_line)
        self.assertNotIn("full check: passed", completed.stdout)
        self.assertIn("backend", completed.stdout.split("note:", 1)[1])
        self.assertFalse(self.log.exists())

    def test_tree_fingerprints_unborn_and_side_effects(self):
        def make_side_repo():
            self.setUp()
            repo = self.repo / "repo"
            repo.mkdir()
            self.log = self.repo / "review-gate.log"
            (repo / "generated.ts").write_text("generated v1\n")
            git_commit_all(repo, "files", init=True, branch="main")
            self.repo = repo
            return repo

        def result_lines(completed):
            return [line for line in completed.stdout.splitlines() if not line.startswith(("tree: ", "command: "))]

        passed = ["full check: passed", "summary: 3 passed in 0.1s"]
        repo = make_side_repo()
        before = reviewed_tree.tree_fingerprint(repo, exclude_rel=None)
        c = self.check(f"echo generated v2 > generated.ts; {PASSING_SUITE}", timeout=60)
        expected = reviewed_tree.tree_fingerprint(repo, exclude_rel=None)
        self.assertEqual([ln for ln in c.stdout.splitlines() if ln.startswith("tree: ")], [f"tree: {expected}"])
        self.assertNotEqual(expected, before)
        unborn = repo.parent / "unborn"
        unborn.mkdir()
        subprocess.run(["git", "init", "-q", "-b", "main"], cwd=unborn, check=True)
        (unborn / "staged.txt").write_text("staged\n")
        git(unborn, "add", "staged.txt")
        uc = self.cli("--timeout", "60", "--", PASSING_SUITE, repo=unborn)
        u_exp = full_check.checked_tree_fingerprint(str(unborn), str(self.log))
        self.assertIsNotNone(u_exp, uc.stderr)
        self.assertEqual([ln for ln in uc.stdout.splitlines() if ln.startswith("tree: ")], [f"tree: {u_exp}"])
        repo = make_side_repo()
        c = self.check(
            f"echo generated v2 > generated.ts; mkdir dist; echo built > dist/out.js; {PASSING_SUITE}", timeout=60
        )
        self.assertEqual(
            result_lines(c), [*passed, "changed by the check: generated.ts", "created by the check: dist/out.js"]
        )
        self.assertEqual("generated v2\n", (repo / "generated.ts").read_text())
        self.assertTrue((repo / "dist" / "out.js").is_file())
        repo = make_side_repo()
        (repo / "generated.ts").write_text("edited by the coder\n")
        c = self.check(f"echo rewritten > generated.ts; {PASSING_SUITE}", timeout=60)
        self.assertEqual(result_lines(c), [*passed, "rewrote edited files: generated.ts"])
        repo = make_side_repo()
        to = self.check("echo generated v2 > generated.ts; sleep 30", timeout=1)
        self.assertEqual(
            result_lines(to),
            [
                "full check: not run (timeout)",
                f"note: {full_check_base.TIMEOUT_NOTE}",
                "changed by the check: generated.ts",
            ],
        )
        self.assertEqual("generated v2\n", (repo / "generated.ts").read_text())
        repo = make_side_repo()
        self.log = repo / "review-gate.log"
        self.assertEqual(result_lines(self.check(PASSING_SUITE, timeout=60)), passed)


if __name__ == "__main__":
    unittest.main()
