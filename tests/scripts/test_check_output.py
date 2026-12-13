"""Tests for check_output.py: which check failures are setup faults, and which lines name a failed test."""

import importlib.util
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import toolkit_paths

sys.path.insert(0, str(toolkit_paths.LIB_DIR))
sys.path.insert(0, str(toolkit_paths.REVIEW_DIR))
sys.path.insert(0, str(toolkit_paths.CODE_DIR))
import check_output
import check_scope
import criteria_verdict
import full_check
import gate_commands
import script_utils
import test_run_output

CROSS = chr(0xD7)
PASS, NOT_PASS, NOT_RUN = "pass", "not pass", "not run"
NO_TESTS_RAN_FLAG = criteria_verdict.NO_TEST_MATCHED_FLAG
P, F, FZ, NT, NR = (
    check_output.PASSED,
    check_output.FAILED,
    check_output.FAILED_EXIT_ZERO,
    check_output.NO_TESTS_RAN,
    check_output.NOT_RUN,
)
FP, FFZ, FU, FTO = full_check.PASSED, full_check.FAILED_EXIT_ZERO, full_check.UNVERIFIED, full_check.NOT_RUN_TIMEOUT

# (name, command, exit code, output, verdict, full_check result or None, coder_gate result)
VERDICT_ROWS = (
    ("pass", "pytest tests/", 0, "===== 3 passed in 0.10s =====", P, FP, "pass"),
    (
        "plain fail",
        "pytest tests/",
        1,
        "FAILED tests/a.py::t - boom\n===== 1 failed, 2 passed in 0.1s =====",
        F,
        None,
        "failed",
    ),
    (
        "exit 0 fail",
        "npm test",
        0,
        " Test Files  1 failed (1)\n      Tests  1 failed | 2 passed (3)",
        FZ,
        FFZ,
        "failed",
    ),
    ("piped tail", "pytest tests/ | tail -5", 0, "1 failed, 2 passed in 0.1s", FZ, FFZ, "failed"),
    (
        "django 0",
        "python manage.py test app",
        0,
        "Found 0 test(s).\nRan 0 tests in 0.000s\n\nNO TESTS RAN",
        NT,
        FU,
        "setup-fault",
    ),
    ("pytest 0", "pytest tests/ -k nothing", 0, "===== 42 deselected in 0.20s =====", NT, FU, "failed"),
    (
        "vitest 0",
        "npx vitest run -t totals",
        0,
        " Test Files  1 skipped (1)\n      Tests  7 skipped (7)",
        NT,
        FU,
        "failed",
    ),
    (
        "cargo 0",
        "cargo test fault_codes",
        0,
        "test result: ok. 0 passed; 0 failed; 0 ignored; 0 measured; 11 filtered out",
        NT,
        FU,
        "failed",
    ),
    (
        "chained 0",
        "python manage.py test app && pytest tests/",
        0,
        "Ran 0 tests in 0.000s\n\nOK\n===== 3 passed in 0.10s =====",
        NT,
        FU,
        "setup-fault",
    ),
    ("logs phrase", "pytest tests/", 0, "no tests ran\n===== 3 passed in 0.10s =====", NT, FU, "setup-fault"),
    ("jest passNo", "npx jest --passWithNoTests", 0, "No tests found, exiting with code 0", NT, FU, "setup-fault"),
    ("jest 0 total", "npm test", 0, "Test Suites: 0 total\nTests:       0 total\n", NT, FU, "setup-fault"),
    ("non-test log", "cat ci.log", 0, "no tests ran\n===== 3 passed in 0.10s =====", P, FP, "pass"),
    ("filtered fail", "pytest tests/ -k totals", 0, "===== 1 failed in 0.10s =====", FZ, FFZ, "failed"),
    ("cat fail", "cat run.log", 0, "1 failed, 2 passed in 0.1s", FZ, FFZ, "failed"),
    ("bash fail", "bash tests/run.sh", 0, "1 failed, 2 passed in 0.1s", FZ, FFZ, "failed"),
    ("negated fail", "! pytest new_test.py", 0, "1 failed, 2 passed in 0.1s", FZ, FFZ, "failed"),
    ("negated filt", "! pytest t.py::test_new", 0, "1 failed in 0.10s", FZ, FFZ, "failed"),
    ("tail fail", "tail -5 run.log", 0, "1 failed, 2 passed in 0.1s", FZ, FFZ, "failed"),
    ("tail -n fail", "tail -n 50 run.log", 0, "1 failed, 2 passed in 0.1s", FZ, FFZ, "failed"),
    ("unreadable", "npm test; ls *(.)", 0, "no tests ran", NT, FU, "setup-fault"),
    ("timeout", "pytest tests/", None, "", NR, FTO, "timeout"),
)
COARSE_OUTCOME = {P: PASS, F: NOT_PASS, FZ: NOT_PASS, NT: NOT_PASS, NR: NOT_RUN}

COMMAND_ROWS = (
    ("pytest", True, {"python"}, True, "whole"),
    ("vitest", True, {"js"}, True, "whole"),
    ("jest", True, {"js"}, True, "whole"),
    ("npm test", True, {"js"}, True, "whole"),
    ("npm run lint", False, set(), True, "whole"),
    ("cargo test", True, {"cargo"}, True, "none"),
    ("cargo test -p x", True, {"cargo"}, True, "targeted"),
    ("cargo nextest run", True, {"cargo"}, True, "none"),
    ("go test ./...", True, set(), True, "none"),
    ("manage.py test app", True, {"python"}, True, "targeted"),
    ("ruff check", False, set(), True, "whole"),
    ("tsc", False, set(), True, "none"),
    ("bash tests/run.sh", False, set(), False, "none"),
    ("cat run.log", False, set(), False, "none"),
    ("! pytest x", True, {"python"}, True, "targeted"),
    ("cd a && pytest b.py", True, {"python"}, True, "targeted"),
    ("npm test && git diff", True, {"js"}, True, "whole"),
    ("mocha", True, {"js"}, True, "none"),
    ("npx mocha", True, {"js"}, True, "none"),
    ("make test-unit", True, set(), True, "unresolved"),
    ("make -C x test", True, set(), True, "unresolved"),
    ("just test", True, set(), True, "none"),
    ("deno test", True, set(), True, "none"),
    ("pnpm --filter api test", True, {"js"}, True, "none"),
)

NOT_RUNS_TESTS = (
    "git grep -n test -- src\nruff check tests/\ntest -f out.txt\nnpm run lint\ncd tests && ls\nruff check test\n"
    "npx eslint test\nmypy test-utils\nnpm install test-x\nnpm i test-utils\npnpm add test-helpers\n"
    "npm -D install test-x\n[ -f pytest ]"
)
RUNS_TESTS = (
    "npm run test:unit\ngo test ./pkg/...\nFOO=1 vitest run a.test.ts\nnpx mocha a.js\nnpm run typecheck && npm test\n"
    "cd pkg && npm test\n(cd pkg && pytest)\na&&pytest\npipenv run python backend/manage.py test app.tests\n"
    "make test-consistency ARGS=a.test.ts\npnpm --filter api test\nmake install test\nmake update test\n"
    "just install test\npnpm --filter add test\npython -m unittest tests.test_a\nuv run python3 -m unittest discover\n"
    "python3 tests/parallel_tests.py test_a.py\npython3 tests/parallel_tests.py\n"
    "nice -n 19 env CARGO_BUILD_JOBS=4 cargo nextest run --lib -E 'test(widget_sorts)'"
)
QUOTES_SUMMARY = (
    "cat a.log\ncd tests && ls\n! pytest x\nFOO=1 cat a.log\ntail -5 run.log\nhead run.log\nsed -n 1p run.log\n"
    "cat run.log | tail\nless run.log\nsort run.log | uniq\nawk 1 run.log\nwc -l run.log\nexport FOO=1; rg x\n"
    "[ -f run.log ] && cat run.log\nunset FOO; ls"
)
PRINTS_SUMMARY = 'bash tests/run.sh\ncd pkg && bash tests/run.sh\ncat a.log; pytest\ncat "a\npytest x | tail -5'
CHECKS = (
    "python3 -m pytest\nuv run pytest\ntime npx vitest run\nenv A=1 cargo +nightly clippy\ncargo nextest run\n"
    "bundle exec rspec\npnpm exec jest\nnpm run test:unit\nyarn lint\nmake typecheck\ngo vet ./...\n"
    "./node_modules/.bin/jest\nruff format --check\nbats\nbats tests/a.bats\npyright\npyright src\nmocha\njust test\n"
    "yarn jest\npnpm vitest\ndocker exec c pytest\nnpm exec jest\nbun x vitest\nvim pytest\npython -c jest\n"
    "yarn test list\nbun test add\npnpm test update\nnpm test list\nnpm test update\nbun test list\npnpm test add\n"
    "yarn test info\nyarn exec tsc\nyarn exec eslint"
)
NOT_CHECKS = (
    "git status\ncargo fmt\nnpm install\nmake deploy\ncargo build\nls tests\nnpm install jest\nnpm i -D vitest\n"
    "pip install pytest\nuv add pytest\nwhich pytest\npython -m pip install pytest\npython3 -m pip show pytest\n"
    "uv pip install pytest\ncargo install nextest\nnpm i test-utils\nnpm install -D jest\ncommand -v pytest\n"
    "pip show pytest\npip3 install pytest\nyarn add test-utils\npnpm add test-helpers\nnpm uninstall test-x\n"
    "cargo add nextest\nnpm ls jest\nnpm ci jest\npipx install pytest\npip download pytest\nbrew install jest\n"
    "apt install pytest\npnpm --filter api add jest\nnpm --prefix x install jest\npnpm -w add jest\n"
    "npm -w api install jest\nnpm -D install test-x\npnpm -F api add jest\npnpm --dir x add jest\n"
    "apt-get install pytest\ndnf install pytest\nyum install pytest\napk add pytest\nnpm upgrade jest\n"
    "npm search jest\nyarn upgrade test-x\nnpm up jest\nnpm un jest\nnpm why jest\nnpm outdated jest\n"
    'yarn global add jest\nyarn workspace api add jest\npytest "a'
)
CARGO_NAMED = (
    "cargo test --lib\ncargo test --doc\ncargo test --test integration\ncargo test --bin=app\n"
    "cargo test --example demo\ncargo test --bench parse\ncargo test empty_input\n"
    "cargo test --release --features a empty_input\ncargo +nightly test empty_input\ncargo test -p core empty_input"
)
CARGO_FULL = (
    "cargo test\ncargo test -p core\ncargo test --package=core\ncargo test --workspace\n"
    "cargo test --all-targets empty_input\ncargo test --workspace --lib\ncargo test --tests\ncargo test --exclude x\n"
    "cargo test -- empty_input\ncargo test -- --ignored\ncargo test --features a --color always\n"
    "cargo test --retries 2\ncargo test --test-threads 4\ncargo nextest run empty_input\npytest tests/a.py"
)

VITEST_ENV_GUARD = (
    "Error: Refusing to run the test suite — the environment does not look disposable:\n"
    "  - DATABASE_URL is not set\n\n Test Files  1 failed (1)\n      Tests  no tests\n"
)
PRISMA_UNSET = "error: Environment variable not found: DATABASE_URL.\n"
DJANGO_REFUSED = (
    'django.db.utils.OperationalError: connection to server at "127.0.0.1", port 5432 failed: Connection refused\n'
)


def load_coder_gate():
    spec = importlib.util.spec_from_file_location("coder_gate_for_verdict", toolkit_paths.CODE_DIR / "coder_gate.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class CheckOutputTest(unittest.TestCase):
    def setUp(self):
        temp_directory = tempfile.TemporaryDirectory()
        self.addCleanup(temp_directory.cleanup)
        self.repo = pathlib.Path(temp_directory.name)

    def test_setup_fault_classification(self):
        not_faults_no_missing = (
            "FAIL: test_nested (test_memory_cap_scope.NestedCappedRunTest.test_nested)\n"
            "AssertionError: 0 != 1 : Failed to start transient scope unit: Unit run-p1-i2.scope was already "
            "loaded or has a fragment file.\n"
            "Failed to start transient scope unit: Unit run-p1-i2.scope was already loaded.\n"
            "Ran 19 tests in 2.1s\n\nFAILED (failures=1)\n",
            "FAIL: test_x (m.T)\nCommand not found: uv\n",
            "FAILED t.py::x - boom\nFailed to start transient scope unit: Unit run-p1-i2.scope was already loaded.\n",
        )
        for output in not_faults_no_missing:
            with self.subTest(output=output[:35]):
                self.assertFalse(check_output.is_setup_fault(1, output, self.repo, include_missing_modules=False))
        cannot_start = (
            "error: Failed to spawn: `pytest`\n  Caused by: No such file or directory (os error 2)",
            "Command not found: pytest",
            "Error: the command pytest could not be found within PATH or Pipfile's [scripts].",
            "Failed to start transient scope unit: Unit run-p123-i456.scope was already loaded or has a fragment file.",
        )
        for output in cannot_start:
            with self.subTest(cannot_start=output[:30]):
                self.assertTrue(check_output.is_setup_fault(2, output, self.repo))
        manifest_faults = (
            "ERR_PNPM_NO_IMPORTER_MANIFEST_FOUND  No package.json (or package.yaml) was found in /repo.",
            "npm error enoent Could not read package.json: Error: ENOENT: no such file or directory, "
            "open '/repo/package.json'",
            'error Couldn\'t find a package.json file in "/repo"',
        )
        for output in manifest_faults:
            with self.subTest(manifest=output[:30]):
                self.assertTrue(check_output.is_setup_fault(1, output, self.repo))
        pm_mismatches = (
            "ERR_PNPM_BAD_PM_VERSION  This project is configured to use v9 of pnpm. Your v8 is installed",
            "ERR_PNPM_UNSUPPORTED_ENGINE  Unsupported environment (bad pnpm and/or Node.js version)",
            "npm ERR! code EBADENGINE\nnpm ERR! engine Unsupported engine",
            "npm error code EBADENGINE\nnpm error engine Unsupported engine",
            "Usage Error: This project is configured to use yarn@4.1.0 because of packageManager",
            'error eslint@9: The engine "node" is incompatible with this module. Expected version ">=20".',
        )
        for output in pm_mismatches:
            for include_missing_modules in (True, False):
                with self.subTest(pm=output[:25], include_missing_modules=include_missing_modules):
                    self.assertTrue(
                        check_output.is_setup_fault(
                            1, output, self.repo, include_missing_modules=include_missing_modules
                        )
                    )
        rows = (
            (5, "collected 0 items", True),
            (1, "No tests found, exiting with code 1\nFAIL: test_x (app.tests.T)", False),
            (1, "ImproperlyConfigured: settings are not configured", False),
            (1, "No tests found, exiting with code 0\nerror TS2322: type mismatch", False),
            (1, "No test files found, exiting with code 0\nerror TS2322: type mismatch", False),
            (1, "No tests found, exiting with code 1", True),
            (1, "No test files found, exiting with code 1", True),
            (1, "NO TESTS RAN", True),
            (1, "no tests ran in 0.01s", True),
            (1, "Tests: 3 failed\nENOENT: no such file or directory, open '/tmp/fixture/package.json'", False),
            (2, "ERROR collecting tests/test_a.py\nModuleNotFoundError: No module named 'requests'", True),
        )
        for code, output, is_fault in rows:
            with self.subTest(output=output[:35]):
                self.assertEqual(is_fault, check_output.is_setup_fault(code, output, self.repo))
        (self.repo / "backend/app").mkdir(parents=True)
        self.assertTrue(
            check_output.is_setup_fault(
                2, "ERROR collecting tests/test_a.py\nModuleNotFoundError: No module named 'app'", self.repo
            )
        )

    def test_failing_test_lines_and_tail_formatting(self):
        cargo_out = "\n".join(
            (
                "     Running tests/worker.rs (target/debug/deps/worker-1f2e)",
                "test worker_drains_the_queue ... ok",
                "       FAIL [  30.645s] (1890/1890) ledger::worker worker_exits_after_three_cache_busy_passes",
                "    test worker_exits_after_three_cache_busy_passes ... FAILED",
                "    thread 'worker_exits_after_three_cache_busy_passes' (2641884) panicked at tests/worker.rs:936:5:",
                "    assertion `left == right` failed: the worker kept running",
                "      left: 4\n     right: 3",
                "    note: run with `RUST_BACKTRACE=1` environment variable to display a backtrace",
                "\ntest result: FAILED. 1889 passed; 1 failed; 0 ignored",
            )
        )
        self.assertEqual(
            [
                "FAIL [  30.645s] (1890/1890) ledger::worker worker_exits_after_three_cache_busy_passes",
                "test worker_exits_after_three_cache_busy_passes ... FAILED",
                "thread 'worker_exits_after_three_cache_busy_passes' (2641884) panicked at tests/worker.rs:936:5:",
            ],
            check_output.failing_test_lines(cargo_out),
        )
        self.assertEqual(
            ["thread 'tests::x_total' panicked at src/lib.rs:8:9:"],
            check_output.failing_test_lines(
                "thread 'tests::x_total' panicked at src/lib.rs:8:9:\n"
                "assertion `left == right` failed\n  left: 3\n right: 4"
            ),
        )
        multi = "\n".join(
            (
                "FAILED tests/test_a.py::test_one - assert 1 == 2",
                "ERROR tests/test_b.py - ImportError",
                "FAIL: test_x (app.tests.T)",
                "ERROR: test_y (app.tests.T)",
                " FAIL  src/a.test.ts > suite > case",
                f"   {CROSS} case 2",
                "FAILED tests/test_a.py::test_one - assert 1 == 2",
                "plain line",
            )
        )
        self.assertEqual(
            [
                "FAILED tests/test_a.py::test_one - assert 1 == 2",
                "ERROR tests/test_b.py - ImportError",
                "FAIL: test_x (app.tests.T)",
                "ERROR: test_y (app.tests.T)",
                "FAIL  src/a.test.ts > suite > case",
                f"{CROSS} case 2",
            ],
            check_output.failing_test_lines(multi),
        )
        logger_lines = "\n".join(
            (
                "ERROR django.request Internal Server Error: /api/export",
                "ERROR: some message from a logger",
                "ERROR something went wrong",
                "FAIL: test_x (a.B)",
                "FAILED tests/x.py::t - assert 1 == 2",
                "FAILED tests/y.py - collection error",
                "ERROR tests/z.py - ImportError",
                "ERROR: tests.test_broken (unittest.loader._FailedTest.tests.test_broken)",
                "ERROR: test_x (app.tests.T.test_x) (i=1)",
                "ERROR tests/test_a.py::test_b[param one] - x",
                "ERROR tests/x.py::T::t[x y]",
                "ERROR tests/a.py::t[a][b]",
            )
        )
        self.assertEqual(
            [
                "FAIL: test_x (a.B)",
                "FAILED tests/x.py::t - assert 1 == 2",
                "FAILED tests/y.py - collection error",
                "ERROR tests/z.py - ImportError",
                "ERROR: tests.test_broken (unittest.loader._FailedTest.tests.test_broken)",
                "ERROR: test_x (app.tests.T.test_x) (i=1)",
                "ERROR tests/test_a.py::test_b[param one] - x",
                "ERROR tests/x.py::T::t[x y]",
                "ERROR tests/a.py::t[a][b]",
            ],
            check_output.failing_test_lines(logger_lines),
        )
        capped_out = "\n".join(f"FAILED tests/test_a.py::test_{n}" for n in range(30)) + "\n" + "x\n" * 50
        tail = "x\n" * 5
        report = check_output.tail_with_failing_tests(capped_out, tail)
        self.assertTrue(report.startswith("Failing tests:\nFAILED tests/test_a.py::test_0\n"))
        self.assertEqual(20, report.count("FAILED "))
        self.assertTrue(report.endswith(tail))
        unittest_out = (
            "FAIL: test_totals (orders.tests.OrderTest)\n" + "-" * 70 + "\nTraceback (most recent call last):\n"
            '  File "orders/tests.py", line 9, in test_totals\n    self.assertEqual(1, 2)\n'
            "AssertionError: 1 != 2\n\nRan 2 tests in 0.001s\n\nFAILED (failures=1)"
        )
        self.assertEqual(["FAIL: test_totals (orders.tests.OrderTest)"], check_output.failing_test_lines(unittest_out))
        already = "noise\nFAIL: test_x (app.tests.T)\n"
        self.assertEqual(already, check_output.tail_with_failing_tests(already, already))

    def test_ansi_coloured_output_and_missing_paths(self):
        self.assertEqual(
            ["FAIL: test_x"], check_output.failing_test_lines("\x1b[31mFAIL: test_x\x1b[0m\nAssertionError: boom\n")
        )
        quoted = check_output.tail_with_failing_tests("\x1b[31mFAIL: test_x\x1b[0m\nfiller\n", "filler\n")
        self.assertTrue(quoted.startswith(check_output.FAILING_TESTS_HEADER + "FAIL: test_x\n"), quoted)
        coloured_tail = "\x1b[31mFAIL: test_x\x1b[0m\n"
        self.assertEqual(coloured_tail, check_output.tail_with_failing_tests(coloured_tail, coloured_tail))
        self.assertNotIn(
            check_output.FAILING_TESTS_HEADER, check_output.tail_with_failing_tests(coloured_tail, coloured_tail)
        )
        self.assertEqual(
            "Command not found: uv", check_output.cannot_start_line(1, "\x1b[31mCommand not found: uv\x1b[0m\n")
        )
        self.assertFalse(check_output.is_setup_fault(1, "\x1b[1m3\x1b[22m failed\nno tests ran\n", "/nonexistent"))
        self.assertFalse(
            check_output.is_django_settings_fault("pytest", "ImproperlyConfigured: x\n\x1b[1m2\x1b[22m failed\n", [])
        )
        line = "\x1b[31mfatal: ambiguous argument 'x': unknown revision or path not in the working tree\x1b[0m"
        self.assertTrue(check_output.stopped_on_missing_path(line + "\n"))
        self.assertEqual(
            ("fatal: ambiguous argument 'x': unknown revision or path not in the working tree", "x"),
            check_output.missing_path([line]),
        )
        mac_line = (
            "/Library/Frameworks/Python.framework/Versions/3.12/Resources/Python.app/Contents/MacOS/Python: "
            "can't open file '/x/missing/manage.py': [Errno 2] No such file or directory"
        )
        self.assertEqual((mac_line, "/x/missing/manage.py"), check_output.missing_path([mac_line]))
        log_lines = [
            "\x1b[31mFAIL: test_x\x1b[0m",
            "\x1b[1m\x1b[91mE501\x1b[0m line too long",
            "  \x1b[34m--> a.py:1:2\x1b[0m",
            "\x1b[31mFAILED: lint x\x1b[0m",
        ]
        self.assertEqual(
            ["FAIL: test_x", "E501 line too long", "  --> a.py:1:2", "FAILED: lint x"],
            full_check.failing_step_lines(log_lines),
        )
        coder_gate = load_coder_gate()
        with tempfile.TemporaryDirectory() as tmp:
            run = coder_gate.run_commands(
                {"repoRoot": tmp, "commands": ["printf '\\033[1mNO TESTS RAN\\033[0m\\n'; : manage.py test app"]}
            )
        self.assertEqual(len(run.failures), 1)
        self.assertEqual(run.failures[0].outcome, "exit 0")
        self.assertIn("NO TESTS RAN", run.failures[0].output)


class EnvironmentGapTest(unittest.TestCase):
    def test_environment_gap_and_sh_missing_tool(self):
        rows = (
            ("vitest env guard", VITEST_ENV_GUARD, "- DATABASE_URL is not set"),
            ("prisma unset variable", PRISMA_UNSET, "error: Environment variable not found: DATABASE_URL."),
            ("django refused connection", DJANGO_REFUSED, DJANGO_REFUSED.strip()),
            (
                "node refused",
                "Error: connect ECONNREFUSED 127.0.0.1:5432\n",
                "Error: connect ECONNREFUSED 127.0.0.1:5432",
            ),
            (
                "prisma unreachable",
                "Can't reach database server at `localhost:5432`\n",
                "Can't reach database server at `localhost:5432`",
            ),
        )
        for name, output, expected in rows:
            with self.subTest(name):
                self.assertEqual(expected, check_output.environment_gap_line(1, output))
        self.assertIsNone(
            check_output.environment_gap_line(1, '4 |     raise RuntimeError("DATABASE_URL is not set; ...")\n')
        )
        self.assertIsNone(
            check_output.environment_gap_line(1, "  - DATABASE_URL is not set\n Tests  2 failed | 3 passed (5)\n")
        )
        self.assertIsNone(check_output.environment_gap_line(0, PRISMA_UNSET))
        self.assertEqual("tsc", check_output.missing_tool(127, "sh: line 1: tsc: command not found\n"))


class CheckVerdictTest(unittest.TestCase):
    """check_verdict and the three pass rules that call it read every row the same way."""

    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.repo = pathlib.Path(scratch.name)
        self.log = self.repo / "check.log"
        self.coder_gate = load_coder_gate()

    def full_check_outcome(self, command, code, output):
        def fake_check_command(_repo, _command, log, _timeout, _env, _on_start):
            pathlib.Path(log).write_text(output)
            return code

        with mock.patch.object(full_check, "run_check_command", fake_check_command):
            result, _tail, _details = full_check.run(self.repo, command, self.log, 60, receipt=False)
        if result == full_check.PASSED:
            return PASS, result
        if result == full_check.NOT_RUN_TIMEOUT:
            return NOT_RUN, result
        return NOT_PASS, result

    def coder_gate_outcome(self, command, code, output):
        with mock.patch.object(script_utils, "run_process", return_value=(code, output, "")):
            failures, _skipped, timed_out, _not_started = self.coder_gate.run_commands(
                {"repoRoot": str(self.repo), "commands": [command]}
            )
        with mock.patch.object(self.coder_gate, "changed_files", return_value=[]):
            real_failures, setup_faults, command_errors = self.coder_gate.sort_failures(failures, str(self.repo))
        gate_result = self.coder_gate.gate_outcome(real_failures, command_errors, setup_faults, timed_out)
        if timed_out:
            return NOT_RUN, gate_result, failures
        return (NOT_PASS if failures else PASS), gate_result, failures

    def criteria_outcome(self, command, code, output):
        verdict = criteria_verdict.judge_item(command, f"`{command}` exits 0", code, output)
        return (PASS if verdict.outcome == "GREEN" else NOT_PASS), verdict

    def test_verdict_edge_cases(self):
        command, output = "! pytest t.py -k nothing", "===== 42 deselected in 0.20s ====="
        self.assertEqual(P, check_output.check_verdict(command, 0, output))
        self.assertEqual("RED", criteria_verdict.judge_item(command, f"`{command}` exits 0", 0, output).outcome)
        self.assertEqual(P, check_output.check_verdict("rg -t py pytest scripts/", 0, "no tests ran"))
        self.assertEqual(
            NT,
            check_output.check_verdict(
                "npm test", 0, "\x1b[1mTest Suites:\x1b[22m 0 total\n\x1b[1mTests:\x1b[22m       0 total\n"
            ),
        )

    def test_check_verdict_and_every_pass_rule_agree_on_each_command_and_output(self):
        for name, command, code, output, verdict, full_check_result, gate_result in VERDICT_ROWS:
            with self.subTest(name):
                expected = COARSE_OUTCOME[verdict]
                self.assertEqual(verdict, check_output.check_verdict(command, code, output))
                full_check_outcome, result = self.full_check_outcome(command, code, output)
                self.assertEqual(expected, full_check_outcome)
                if full_check_result is not None:
                    self.assertEqual(full_check_result, result)
                gate_coarse, gate_actual, gate_failures = self.coder_gate_outcome(command, code, output)
                self.assertEqual(expected, gate_coarse)
                self.assertEqual(gate_result, gate_actual)
                if verdict == FZ:
                    self.assertIn(check_output.SUMMARY_FAILURE_NOTE, gate_failures[0][2])
                    self.assertIn(check_output.SUMMARY_FAILURE_NOTE, self.coder_gate.denial(gate_failures))
                if verdict == NT:
                    self.assertIn(check_output.NO_TEST_MATCHED_NOTE, gate_failures[0][2])
                    self.assertIn(check_output.NO_TEST_MATCHED_NOTE, self.coder_gate.denial(gate_failures))
                if code is None:
                    continue
                criteria_result, item = self.criteria_outcome(command, code, output)
                self.assertEqual(expected, criteria_result)
                if verdict == NT:
                    self.assertEqual(NO_TESTS_RAN_FLAG, item.flag)
                    self.assertIn(criteria_verdict.NO_TEST_MATCHED_NOTE, item.output)
                if verdict == FZ:
                    self.assertIsNone(item.flag)
                    self.assertIn(criteria_verdict.SUMMARY_FAILURE_NOTE, item.output)


class CommandClassificationTest(unittest.TestCase):
    """check_scope answers every command question once; each former decider reads its answer."""

    def setUp(self):
        temp_directory = tempfile.TemporaryDirectory()
        self.addCleanup(temp_directory.cleanup)
        self.repo = pathlib.Path(temp_directory.name)

    def test_each_command_gets_one_answer_from_check_scope_and_every_former_decider_agrees(self):
        for command, runs_tests, families, is_check, scope in COMMAND_ROWS:
            with self.subTest(command=command):
                self.assertEqual(runs_tests, check_scope.runs_tests(command))
                self.assertEqual(families, check_scope.runner_family(command))
                self.assertEqual(is_check, check_scope.is_check(command))
                self.assertEqual(scope, check_scope.command_check_scope(command, self.repo))
                runs_whole = scope == "whole"
                self.assertEqual(runs_whole, check_scope.runs_whole_check(command, self.repo))
                self.assertEqual(
                    runs_tests and not runs_whole, gate_commands.takes_listed_test_command(command, self.repo)
                )
                self.assertEqual(
                    families or {gate_commands.UNKNOWN_FAMILY}, gate_commands.test_command_families(command)
                )
                self.assertEqual(
                    command != "cat run.log" and command != "! pytest x",
                    check_output.prints_own_runner_summary(command),
                )

    def test_runs_tests_repo_runner_scope_and_summary_printing(self):
        runs = set(RUNS_TESTS.splitlines())
        for command in NOT_RUNS_TESTS.splitlines() + RUNS_TESTS.splitlines():
            with self.subTest(runs_tests=command):
                self.assertEqual(command in runs, check_scope.runs_tests(command))
        for command, scope in (
            ("python3 tests/parallel_tests.py test_a.py", "targeted"),
            ("python3 tests/parallel_tests.py test_a.py test_b.py", "targeted"),
            ("python3 tests/parallel_tests.py", "whole"),
        ):
            with self.subTest(scope=command):
                self.assertEqual(scope, check_scope.command_check_scope(command, self.repo))
        prints = set(PRINTS_SUMMARY.splitlines())
        for command in QUOTES_SUMMARY.splitlines() + PRINTS_SUMMARY.splitlines():
            with self.subTest(prints=command):
                self.assertEqual(command in prints, check_scope.prints_own_runner_summary(command))

    def test_filtered_runs_cargo_clippy_checks_and_targets(self):
        no_pass = "test result: ok. 0 passed; 0 failed; 0 ignored; 0 measured; 11 filtered out"
        filtered = (
            "cargo test fault_codes",
            "cargo test -- fault_codes",
            "cargo +nightly test fault_codes",
            "pytest -k fault",
            "make test -k fault",
            "cargo test --skip foo",
        )
        whole = (
            "cargo test",
            "cargo test -p core",
            "cargo test --lib",
            "cargo test --features a --color always",
            "pytest",
            "cargo test --retries 2",
            'echo "cargo test x"',
            "cargo test --",
            "cargo test 2>&1",
            "cargo test > log",
            "cargo test --lib 2>&1",
            "cargo test -E x",
            "cargo test -A warnings",
            "cargo test -W unused",
            "cargo test -D warnings",
            "cargo test --test-threads 4",
        )
        for command in filtered:
            with self.subTest(filtered=command):
                self.assertTrue(check_scope.names_test_filter(command))
                self.assertTrue(test_run_output.matches_no_test(command, 0, no_pass))
        for command in whole:
            with self.subTest(whole=command):
                self.assertFalse(check_scope.names_test_filter(command))
                self.assertFalse(test_run_output.matches_no_test(command, 0, no_pass))
        quoted = 'echo "cargo test x"'
        self.assertFalse(check_scope.runs_tests(quoted))
        self.assertEqual("none", check_scope.command_check_scope(quoted, self.repo))
        self.assertFalse(check_scope.runs_whole_check(quoted, self.repo))
        self.assertFalse(check_scope.names_test_filter(quoted))
        for command in ("echo 'cargo clippy' && cargo test --test orders", "git grep -n 'cargo clippy' -- crate"):
            self.assertFalse(check_scope.runs_cargo_clippy(command))
        for command in (
            "cd crate && nice -n 19 cargo +nightly clippy --lib",
            "cargo --locked clippy --lib",
            "cargo --manifest-path crate/Cargo.toml clippy",
        ):
            self.assertTrue(check_scope.runs_cargo_clippy(command))
        for command in CHECKS.splitlines():
            with self.subTest(check=command):
                self.assertTrue(check_scope.is_check(command))
        for command in NOT_CHECKS.splitlines():
            with self.subTest(not_check=command):
                self.assertFalse(check_scope.is_check(command))
        for command in CARGO_NAMED.splitlines():
            with self.subTest(named=command):
                self.assertTrue(check_scope.names_cargo_test_target(command))
        for command in CARGO_FULL.splitlines():
            with self.subTest(full=command):
                self.assertFalse(check_scope.names_cargo_test_target(command))


class CheckOutputMissingToolTest(unittest.TestCase):
    def test_missing_tool_and_failed_without_result(self):
        found = (
            ("bash", "bash: pipenv: command not found", "pipenv"),
            ("sh", "/bin/sh: line 1: uv: command not found", "uv"),
            ("dash", "sh: 1: poetry: not found", "poetry"),
            ("zsh", "zsh: command not found: pdm", "pdm"),
            ("pyenv", "pyenv: pipenv: command not found", "pipenv"),
            ("after output", "collecting\nbash: ruff: command not found\n", "ruff"),
            ("ansi", "\x1b[31mbash: ruff: command not found\x1b[0m", "ruff"),
        )
        for msg, output, tool in found:
            with self.subTest(msg):
                self.assertEqual(tool, check_output.missing_tool(127, output))
        none_cases = (
            "",
            "bash: line 1: pipenv: command not found",
            "sh: 1: ./scripts/foo.sh: not found",
            "/bin/sh: 1: /opt/run/foo.sh: not found",
            "AssertionError: uv: command not found",
            "bash: ./run.sh: No such file or directory",
            "bash: ./scripts/foo.sh: command not found",
            "pyenv: version `3.12.4' is not installed",
        )
        for output in none_cases:
            with self.subTest(output=output):
                self.assertIsNone(check_output.missing_tool(127, output))
        for msg, code, output, wanted in (
            ("summary present", 1, "bash: ruff: command not found\n1 failed, 2 passed in 0.1s", False),
            ("missing tool", 127, "bash: ruff: command not found", True),
            ("setup fault", 5, "collected 0 items", True),
            ("plain failure", 1, "AssertionError: x != y", False),
        ):
            with self.subTest(msg):
                self.assertEqual(wanted, check_output.failed_without_a_result(code, output, pathlib.Path(".")), msg)
        repo = pathlib.Path(self.enterContext(tempfile.TemporaryDirectory()))
        (repo / "localpkg").mkdir()
        for module, wanted in (("localpkg.core", False), ("absentpkg.core", True)):
            self.assertEqual(
                wanted,
                check_output.failed_without_a_result(2, f"ModuleNotFoundError: No module named '{module}'", repo),
            )
        self.assertIsNone(check_output.missing_tool(1, "bash: pipenv: command not found"))
        self.assertEqual(
            "pipenv not found on PATH", check_output.missing_tool_text(127, "bash: pipenv: command not found")
        )
        self.assertIsNone(check_output.missing_tool_text(1, "bash: pipenv: command not found"))
        self.assertEqual(
            "sh: 1: ./scripts/foo.sh: not found",
            check_output.cannot_start_line(127, "sh: 1: ./scripts/foo.sh: not found"),
        )


class ShellParseErrorAndDbCollisionTest(unittest.TestCase):
    def test_shell_parse_error_lines(self):
        matches = (
            ('(eval):1: unmatched "', '(eval):1: unmatched "'),
            ('Exit code 1\n(eval):1: unmatched "', '(eval):1: unmatched "'),
            ("(eval):1: unmatched '", "(eval):1: unmatched '"),
            ("zsh:1: parse error near `)'", "zsh:1: parse error near `)'"),
            ("(eval):1: parse error: condition expected: -f", "(eval):1: parse error: condition expected: -f"),
            (
                "bash: line 1: unexpected EOF while looking for matching `\"'",
                "bash: line 1: unexpected EOF while looking for matching `\"'",
            ),
            (
                "Exit code 2\nbash: -c: line 1: syntax error near unexpected token `)'",
                "bash: -c: line 1: syntax error near unexpected token `)'",
            ),
        )
        for output, wanted in matches:
            with self.subTest(output=output):
                self.assertEqual(wanted, check_output.shell_parse_error_line(output))
        non_matches = (
            "Exit code 1\nzsh:1: no matches found: tests/*.nope",
            "(eval):1: bad substitution",
            "Exit code 1\nSyntaxError: invalid syntax",
            'FAILED t.py::test_a\n(eval):1: unmatched "',
            "bash: line 2: unexpected EOF while looking for matching `\"'",
            'zsh:3: unmatched "',
            "",
        )
        for output in non_matches:
            with self.subTest(output=output):
                self.assertIsNone(check_output.shell_parse_error_line(output))

    def test_db_collision_detection_and_lazy_import(self):
        collisions = (
            'Got an error recreating the test database: database "test_app" already exists',
            'django.db.utils.OperationalError: database "test_app" is being accessed by other users\n'
            "DETAIL:  There is 1 other session using the database.",
            'psycopg2.OperationalError: database "test_app" does not exist',
            'psycopg2.errors.InvalidCatalogName: database "test_app" does not exist',
            'database "\x1b[1mtest_app\x1b[0m" is being accessed by other users',
            "======================================================================\n"
            "ERROR: setUpClass (app.tests.T)\n"
            "----------------------------------------------------------------------\n"
            "Traceback (most recent call last):\n"
            'django.db.utils.OperationalError: database "test_app" does not exist\n\n'
            "----------------------------------------------------------------------\n"
            "Ran 0 tests in 0.001s\n\nFAILED (errors=1)",
        )
        for output in collisions:
            with self.subTest(collision=output[:40]):
                self.assertTrue(check_output.is_test_db_collision(output))
        not_collisions = (
            "FAIL: test_database_query (app.tests.T)\nAssertionError: 1 != 2",
            'psycopg2.OperationalError: database "prod" does not exist',
            "FAILED tests/test_db.py::test_database_rows - assert 0 == 1",
            'psycopg2.errors.InvalidCatalogName: database "prod" does not exist',
            "django.db.utils.InvalidCatalogName",
            'Got an error creating the test database: database "test_app" already exists\n'
            "Destroying old test database for alias 'default'...\nFAILED (failures=1)",
            "FAIL: test_x (app.tests.T)\nFAILED (failures=1)\n"
            'django.db.utils.OperationalError: database "test_app" is being accessed by other users',
        )
        for output in not_collisions:
            with self.subTest(not_collision=output[:40]):
                self.assertFalse(check_output.is_test_db_collision(output))
        probe = "import sys, check_output; print(sorted({'makefile_text', 'pytest_config'} & set(sys.modules)))"
        env = {**os.environ, "PYTHONPATH": str(toolkit_paths.LIB_DIR)}
        loaded = subprocess.run([sys.executable, "-c", probe], env=env, capture_output=True, text=True, check=True)
        self.assertEqual(loaded.stdout.strip(), "[]")
