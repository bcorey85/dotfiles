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
GATE = (
    "cargo fmt && (cargo fmt --check && cargo clippy --all-targets -- -D warnings && "
    "cargo test --all-targets --no-fail-fast && python3 -m unittest x) > log"
)
CAPPED_CHECKS = (
    "python3 -m pytest\ncargo nextest run\ncargo test -p core\ncargo test --tests\nnpm test update\n"
    "cargo test\ncargo test --workspace\ncargo test --workspace --lib\ncargo test --all-targets\n"
    "cargo test -- --nocapture\nnpm run lint\npnpm test\nyarn typecheck\nbun run build\njest\nvitest run\n"
    "tsc --noEmit\neslint .\nmypy src\ngo test ./...\ngo vet\ngolangci-lint run\ncargo clippy\nmake check\n"
    "bundle exec rspec\nrspec\nphpunit\ndotnet test\nmvn test\ngradle test\nshellcheck a.sh\nluacheck .\nstylua ."
)
UNCAPPED_CHECKS = (
    "cargo test --lib\ncargo test --doc\ncargo test --test api\ncargo test --test=api\ncargo test --bin tool\n"
    "cargo test parses_header\ncargo test -p core --lib\ncargo test --lib -- --nocapture\n"
    "cargo fmt --check && cargo test --lib\ncargo test empty_input\ncargo test --test integration\n"
    "cargo fmt --check\nnpm install\necho pytest\ngo build\nmake all\npytestx"
)
GIT_TREE_REWRITES = (
    "merge --ff-only topic\npull\ncheckout topic\nreset HEAD~1\n-C . merge --ff-only topic\nswitch topic\n"
    "rebase main\n-c rebase.autostash=true pull\n--git-dir /x merge topic\nrestore .\ncherry-pick abc\n"
    "revert abc\nam p.patch\napply p.diff\nclean -fd\nrm f\nmv a b"
)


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

    def fail(self, command, error, **options):
        return self.fire("PostToolUseFailure", command=command, error=error, **options)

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

    def git(self, repo, *args):
        subprocess.run(
            ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", *args],
            check=True,
            capture_output=True,
        )

    def make_repo(self, name="repo"):
        repo = self.tmp / name
        repo.mkdir()
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        (repo / "tracked.py").write_text("a\n")
        subprocess.run(["git", "-C", str(repo), "add", "tracked.py"], check=True)
        return repo

    def make_committed_repo(self, name="repo"):
        repo = self.make_repo(name)
        self.git(repo, "commit", "-q", "-m", "first")
        return repo

    def test_first_run_deny_message_and_chain_advice(self):
        self.assert_allowed(self.pre("pytest -q"))
        self.assert_allowed(self.post("pytest -q"))
        reason = self.assert_denied(self.pre("pytest -q"))
        self.assertTrue(
            reason.startswith(DENY_START + "pytest -q' already ran this session and nothing has been edited since."),
            reason,
        )
        self.assertNotIn("#skip-quality-cap", reason)
        self.post("cargo fmt --check && cargo test && cargo clippy")
        chain_reason = self.assert_denied(self.pre("cargo fmt --check && cargo test && cargo clippy"))
        self.assertTrue(chain_reason.startswith(DENY_START + "cargo test' already ran this session"), chain_reason)
        self.assertIn("none of its other steps ran", chain_reason)
        self.assertIn("Send the other steps again without it, as their own call.", chain_reason)
        for command in ("pytest 2>&1 | tail -30", "cargo test"):
            with self.subTest(command=command):
                self.post(command)
                self.assertNotIn("other steps", self.assert_denied(self.pre(command)))

    def test_capped_and_uncapped_check_commands(self):
        for command in CAPPED_CHECKS.splitlines():
            with self.subTest(capped=command):
                self.post(command)
                self.assert_denied(self.pre(command))
        for command in UNCAPPED_CHECKS.splitlines():
            with self.subTest(uncapped=command):
                self.post(command)
                self.assert_allowed(self.pre(command))

    def test_subagent_isolation_and_agent_id_safety(self):
        self.post("cargo test", agent_id="coder-1", agent_type="coder")
        self.assert_denied(self.pre("cargo test", agent_id="coder-1", agent_type="coder"))
        self.assert_allowed(self.pre("cargo test", agent_id="reviewer-1", agent_type="test-reviewer"))
        self.assert_allowed(self.pre("cargo test"))
        self.assert_allowed(self.pre("cargo test", agent_id="reviewer-2", agent_type="test-reviewer"))
        self.post("cargo test", agent_id="reviewer-1")
        self.assert_denied(self.pre("cargo test", agent_id="reviewer-1"))
        self.assert_denied(self.pre("cargo test", agent_id="coder-1"))
        self.post("cargo test")
        self.assert_denied(self.pre("cargo test"))
        self.assert_allowed(self.pre("cargo test", agent_id="reviewer-2"))
        self.post("pytest -q", agent_id="coder-1")
        self.assert_allowed(self.pre("pytest -q"))
        self.post("pytest -q")
        self.assert_denied(self.pre("pytest -q"))
        self.assert_denied(self.pre("pytest -q", agent_id="coder-1"))
        self.assert_allowed(self.edit(agent_id="coder-2"))
        self.assert_allowed(self.pre("cargo test", agent_id="coder-1"))
        self.assert_allowed(self.pre("cargo test", agent_id="reviewer-1"))
        self.setUp()
        self.post("cargo test", agent_id="../../escape/x y")
        self.assert_denied(self.pre("cargo test", agent_id="../../escape/x y"))
        self.assertFalse((self.state_root.parent / "escape").exists())
        files = self.state_files()
        self.assertEqual(len(files), 1)
        self.assertRegex(files[0], r"^run-\d+-[0-9a-f]{16}$")
        self.post("cargo test", agent_id="coder/1")
        self.assert_allowed(self.pre("cargo test", agent_id="coder_1"))
        self.assert_denied(self.pre("cargo test", agent_id="coder/1"))

    def test_edits_reset_cap_and_unrelated_commands_pass(self):
        self.assert_allowed(self.fire("PreToolUse", tool="Read"))
        self.assert_allowed(self.pre("ls -la"))
        self.assert_allowed(self.post("ls -la"))
        self.assert_allowed(self.pre(""))
        self.assertEqual(self.state_files(), [])
        for agent in ({}, {"agent_id": "sub-1", "agent_type": "coder"}):
            self.post("cargo test")
            self.assert_denied(self.pre("cargo test"))
            self.assert_allowed(self.edit(**agent))
            self.assert_allowed(self.pre("cargo test"))
        for tool in ("Write", "Edit", "MultiEdit", "NotebookEdit"):
            self.post("pytest")
            self.assert_denied(self.pre("pytest"))
            self.assert_allowed(self.edit(tool=tool))
            self.assertIn("edits", self.state_files())
            self.assert_allowed(self.pre("pytest"))

    def test_command_key_normalisation_and_env_prefixes(self):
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
        self.post("pytest x")
        for command in ("FOO=1 pytest x", "env FOO=1 pytest x", "FOO=1 BAR=2 pytest x"):
            with self.subTest(command=command):
                self.assert_allowed(self.pre(command))
        self.post("FOO=1 pytest x")
        self.assert_allowed(self.pre("FOO=2 pytest x"))
        self.assert_denied(self.pre("FOO=1 pytest x"))
        self.assert_denied(self.pre("env FOO=1 pytest x"))
        self.setUp()
        self.post("FOO=1 pytest x")
        self.assert_allowed(self.pre("pytest x"))
        capped = "systemd-run --user --scope --quiet -p MemoryMax=8G -p MemorySwapMax=0"
        self.post(f"{capped} pytest tests/x.py")
        self.assert_denied(self.pre("pytest tests/x.py"))
        self.edit()
        self.post("pytest tests/y.py")
        self.assert_denied(self.pre(f"{capped} pytest tests/y.py"))
        for prefix in (
            'systemd-run --user --scope -p "Description=unit tests"',
            "systemd-run --user --scope -p 'MemoryMax=8G' -p MemorySwapMax=0",
        ):
            with self.subTest(prefix=prefix):
                self.edit()
                self.post(f"{prefix} pytest tests/x.py")
                self.assert_denied(self.pre("pytest tests/x.py"))
        named_module, full_suite = memory_cap_scope.EXAMPLE_COMMANDS
        for command in (named_module, full_suite):
            self.assert_allowed(self.pre(command))
            self.post(command)
        self.assert_denied(self.pre(named_module))
        self.assert_allowed(self.pre(full_suite))
        self.edit()
        self.post("pytest x")
        self.assert_allowed(self.pre(f"cd {self.work} && FOO=1 pytest x"))
        self.post(f"cd {self.work} && FOO=1 pytest x")
        self.assert_denied(self.pre(f"cd {self.work} && FOO=1 pytest x"))
        self.assert_allowed(self.pre(f"cd {self.work} && FOO=2 pytest x"))

    def test_cwd_chains_skip_comment_and_sessions(self):
        other = self.tmp / "other"
        other.mkdir()
        self.post("pytest")
        self.assert_allowed(self.pre("pytest", cwd=other))
        self.assert_allowed(self.pre(f"cd {other} && pytest"))
        self.post(f"cd {other} && pytest")
        self.assert_denied(self.pre("pytest", cwd=other))
        self.assert_denied(self.pre(f"cd {self.work}; pytest"))
        (self.home / "proj").mkdir()
        self.post("cd ~/proj && pytest")
        self.assert_denied(self.pre("pytest", cwd=self.home / "proj"))
        self.post("pytest a.py && eslint .")
        self.assert_denied(self.pre("eslint . || true"))
        self.assert_denied(self.pre("ls; pytest a.py"))
        self.setUp()
        self.post("pytest tests/test_x.py")
        pr_create = "gh pr create --title t --body \"$(cat <<'EOF'\n## Test plan\npytest tests/test_x.py\nEOF\n)\""
        self.assert_allowed(self.pre(pr_create))
        self.post(pr_create)
        self.assertEqual(len(self.state_files()), 1)
        search = "rg -n -i 'typecheck|tsc|lint' a b | head -20"
        self.post("tsc --noEmit")
        self.assert_allowed(self.pre(search))
        self.assert_allowed(self.post(search))
        self.assert_allowed(self.pre(search))
        self.post("pytest")
        self.assert_allowed(self.pre("pytest #skip-quality-cap"))
        self.post("mypy . #skip-quality-cap")
        self.assert_denied(self.pre("mypy ."))
        self.post("pytest", session="a")
        self.assert_denied(self.pre("pytest", session="a"))
        self.assert_allowed(self.pre("pytest", session="b"))
        payload = {"hook_event_name": "PostToolUse", "tool_name": "Edit", "tool_input": {}, "cwd": str(self.work)}
        self.assert_allowed(self.fire_raw(json.dumps(payload)))
        self.assertEqual(self.state_files("unknown"), ["edits"])

    def test_redirect_and_missing_path_failures(self):
        ruff = "ruff check a.py"
        self.fail(ruff + " > gone/ruff.log 2>&1", "Exit code 1\nzsh: no such file or directory: gone/ruff.log")
        self.post(ruff + " &> " + str(self.tmp / "gone" / "ruff.log") + "; true")
        self.assertEqual(self.run_records(), [])
        self.assert_allowed(self.pre(ruff + " > /tmp/check.log 2>&1"))
        self.assert_allowed(self.pre(ruff))
        for command in ("ruff check . >> gone/x.log", "ruff check . 2> gone/x.log"):
            with self.subTest(command=command):
                self.post(command)
                self.assertEqual(self.run_records(), [])
        missing_errors = {
            "ruff check $FILES": "Exit code 1\nE902 No such file or directory (os error 2)\n"
            "--> a.py b.py:1:1\n\nFound 1 error.",
            "ruff check $PY_FILES": "Exit code 1\na.py b.py:1:1: E902 No such file or directory (os error 2)",
            "pytest $TESTS": "Exit code 4\nERROR: file or directory not found: t1.py t2.py",
            "mypy $SRC": "Exit code 2\nmypy: can't read file 'a.py b.py': No such file or directory",
        }
        for command, error in missing_errors.items():
            with self.subTest(command=command):
                self.fail(command, error)
                self.assert_allowed(self.pre(command))
        (self.work / "logs").mkdir()
        (self.work / "logs" / "ruff.log").write_text("")
        for command in (
            "ruff check a.py > logs/ruff.log 2>&1",
            "ruff check b.py > $LOG_DIR/ruff.log",
            "ruff check c.py 2>/dev/null",
        ):
            with self.subTest(command=command):
                self.fail(command, "Exit code 1")
                self.assert_denied(self.pre(command))
        (self.work / "my log.txt").write_text("")
        for command in (
            'pytest -k "a > b"',
            'ruff check . > "my log.txt" 2>&1',
            "ruff check . > /tmp/x.log; cat /tmp/x.log; rm /tmp/x.log",
        ):
            with self.subTest(command=command):
                self.post(command)
                self.assert_denied(self.pre(command))

    def test_repo_writes_and_edits_during_run(self):
        repo = self.make_committed_repo("repo1")
        for command, output in (("ruff check . > check.log 2>&1", "check.log"), ("pytest -q", ".coverage")):
            with self.subTest(command=command):
                self.assert_allowed(self.pre(command, cwd=repo))
                (repo / output).write_text("out\n")
                self.post(command, cwd=repo)
                self.assert_denied(self.pre(command, cwd=repo))
        repo2 = self.make_committed_repo("repo2")
        self.assert_allowed(self.pre("pytest -q", cwd=repo2))
        (repo2 / "check.log").write_text("out\n")
        self.assert_allowed(self.edit())
        self.post("pytest -q", cwd=repo2)
        self.assert_allowed(self.pre("pytest -q", cwd=repo2))
        self.assert_allowed(self.pre("cargo fmt; cargo clippy"))
        self.post("cargo fmt; cargo clippy")
        self.assert_denied(self.pre("cargo fmt; cargo clippy"))
        for exempt in ("pytest -q #skip-quality-cap", "prettier --write . && pytest -q"):
            with self.subTest(exempt=exempt):
                self.setUp()
                self.assert_allowed(self.pre("pytest -q"))
                self.assert_allowed(self.edit())
                self.assert_allowed(self.pre(exempt))
                self.assertEqual(self.state_files(), ["edits"])
                self.post("pytest -q")
                self.assert_denied(self.pre("pytest -q"))
        self.setUp()
        self.assert_allowed(self.pre("pytest -q"))
        self.assert_allowed(self.edit(agent_id="coder-1"))
        self.post("pytest -q")
        self.assert_allowed(self.pre("pytest -q"))
        self.post("pytest -q")
        self.assert_denied(self.pre("pytest -q"))
        for agent_id in ("coder-1", None):
            with self.subTest(agent_id=agent_id):
                agent = {"agent_id": agent_id} if agent_id else {}
                self.assert_allowed(self.pre("make test"))
                self.post("make test")
                self.assert_allowed(self.edit(**agent))
                self.assert_allowed(self.pre("make test", **agent))
                self.post("make test", **agent)
                self.assert_denied(self.pre("make test", **agent))

    def test_unrecorded_failure_modes(self):
        cases = (
            (
                "pytest",
                "Exit code 143\n\nCommand timed out after 2m 0s",
                {"is_interrupt": False, "tool_use_id": "toolu_01", "duration_ms": 120000},
            ),
            ("ruff check src", "Exit code 126\nzsh: command not found: ruff", {"is_interrupt": False}),
            ("ruff check src", "Exit code 127\nzsh: command not found: ruff", {"is_interrupt": False}),
            ("ruff check src", "zsh: command not found: ruff", {"is_interrupt": False}),
            ("ruff check src", "Exit code 127\n", {"is_interrupt": False}),
            ('pytest "tests/test_x.py', 'Exit code 1\n(eval):1: unmatched "', {}),
            ('pytest "tests/test_x.py', "(eval):1: unmatched '", {}),
            (
                "pytest tests/test_x.py",
                'Exit code 2\nTraceback (most recent call last):\n  File "tests/test_x.py", line 1, in <module>\n'
                "    import requests_missing_dep\nModuleNotFoundError: No module named 'requests_missing_dep'",
                {},
            ),
            ("pytest", "Exit code 1\n[Request interrupted by user for tool use]", {"is_interrupt": True}),
            *(("pytest", f"Exit code {c}\nTerminated", {}) for c in (129, 137, 144, 192)),
        )
        for command, error, extra in cases:
            with self.subTest(command=command, error=error[:40]):
                self.setUp()
                self.fail(command, error, **extra)
                self.assertEqual(self.run_records(), [])
                self.assert_allowed(self.pre(command))
        self.fail("pytest", "Exit code 1")
        self.assert_denied(self.pre("pytest"))
        self.fail("eslint .", "Exit code 144")
        self.assert_allowed(self.pre("eslint ."))
        self.assert_denied(self.pre("pytest"))

    def test_recorded_failure_modes(self):
        cases = (
            (
                "pytest",
                "Exit code 1\nFAILED test_runner.py::test_timeout - AssertionError: 'Command timed out after 5s'",
                {"is_interrupt": False, "tool_use_id": "toolu_01", "duration_ms": 900},
            ),
            ("ruff check src", "Exit code 1\nsrc/a.py:3:80: E501 Line too long (120 > 100)\nFound 1 error.", {}),
            (
                "pytest tests/test_x.py",
                "Exit code 1\nModuleNotFoundError: No module named 'requests_missing_dep'\n"
                "FAILED tests/test_x.py::test_a - AssertionError\n== 1 failed in 0.10s ==",
                {},
            ),
            (
                f"cd {self.work} &&\nsource env &&\nmake test",
                "Exit code 2\nFAILED tests/test_x.py::test_a - AssertionError\n== 1 failed in 0.10s ==",
                {},
            ),
            (
                f"cd {self.work} && \\\npytest tests/test_x.py",
                "Exit code 1\nFAILED tests/test_x.py::test_a - AssertionError\n== 1 failed in 0.10s ==",
                {},
            ),
            ("pytest", "Exit code 1\n[Request interrupted by user for tool use]", {"is_interrupt": False}),
            ("pytest", "FAILED\nworker ended: Exit code 144", {}),
            *(("pytest", f"Exit code {code}\nFAILED", {}) for code in (1, 2, 125, 128, 193, 255)),
        )
        for command, error, extra in cases:
            with self.subTest(command=command, error=error[:40]):
                self.fail(command, error, **extra)
                self.assert_denied(self.pre(command))
                self.assert_allowed(self.edit())
        self.setUp()
        repo = self.make_repo()
        (repo / "localpkg").mkdir()
        (repo / "sub").mkdir()
        local_err = (
            'Exit code 2\nTraceback (most recent call last):\n  File "tests/test_x.py", line 1, in <module>\n'
            "    import localpkg.core\nModuleNotFoundError: No module named 'localpkg.core'"
        )
        self.fail("pytest tests/test_x.py", local_err, cwd=repo / "sub")
        self.assertEqual(len(self.run_records()), 1)
        self.assert_denied(self.pre("pytest tests/test_x.py", cwd=repo / "sub"))
        self.setUp()
        self.fail("pytest tests && uv run mypy", "Exit code 2\n== 3 passed in 0.10s ==\nerror: Failed to spawn: `mypy`")
        self.assertEqual(len(self.run_records()), 1)
        self.assert_denied(self.pre("pytest tests"))

    def test_chain_recording_and_formatter_ordering(self):
        self.fail(GATE, "Exit code 1")
        self.assert_allowed(self.pre("cargo clippy --all-targets -- -D warnings"))
        self.assert_allowed(self.pre("cargo test --all-targets --no-fail-fast"))
        self.fail("pytest -q && eslint .", "Exit code 1")
        self.assert_denied(self.pre("pytest -q"))
        self.assert_allowed(self.pre("eslint ."))
        for command in (
            f"cd {self.work} && pytest -q",
            "source .venv/bin/activate && pytest -q",
            ". .venv/bin/activate && pytest -q",
            "FOO=1 && pytest -q",
            f"cd {self.work} && source .venv/bin/activate && pytest -q",
        ):
            self.fail(command, "Exit code 1")
            self.assert_denied(self.pre(command))
            self.assert_allowed(self.edit())
        self.fail("cd /x && make build && pytest -q", "Exit code 1")
        self.assert_allowed(self.pre("pytest -q"))
        self.post("npm test; prettier --write x")
        self.assert_denied(self.pre("npm test; prettier --write x"))
        self.assert_denied(self.pre("npm test"))
        self.assert_allowed(self.pre("prettier --write x && npm test"))
        for command in (
            "prettier --write x; npm test",
            "prettier --write x\nnpm test",
            "prettier --write x || npm test",
            "prettier --write x && echo done; npm test",
            "cargo fmt && cargo clippy; npm test",
            "prettier --write x | cat && npm test",
            "prettier --write x | npm test",
            "cargo fmt && prettier --write .; npm test",
            "true || prettier --write . && npm test",
            "make build && echo x || prettier --write . && npm test",
            "prettier --write x & npm test",
            "prettier --write x && echo x & npm test",
        ):
            with self.subTest(denied=command):
                self.assert_denied(self.pre(command))
        for command in (
            "cargo fmt; prettier --write . && npm test",
            "prettier --write . && cargo fmt; prettier --write . && npm test",
            "true || echo x; prettier --write . && npm test",
            "true || echo x\nprettier --write . && npm test",
        ):
            with self.subTest(allowed=command):
                self.assert_allowed(self.pre(command))
        self.post("cargo clippy && cargo test")
        for command in (
            "cargo fmt && cargo clippy 2>&1 | tail -50 && cargo test 2>&1 | tail -50",
            "cargo fmt && { cargo clippy; cargo test; }",
            "cargo fmt && (cargo clippy; cargo test)",
        ):
            self.assert_allowed(self.pre(command))
        for command in (
            "cargo fmt | cat && cargo clippy",
            "cargo fmt && cargo clippy | tail -5; cargo test",
            "cargo fmt && { cargo clippy; }; cargo test",
            "cargo fmt; { cargo clippy; cargo test; }",
        ):
            self.assert_denied(self.pre(command))

    def test_background_redirects_and_compound_recording(self):
        self.post("npm test &")
        self.assert_allowed(self.pre("npm test"))
        self.post("pytest -q && eslint . &")
        self.assert_allowed(self.pre("pytest -q"))
        self.post("pytest -q & eslint .")
        self.assert_allowed(self.pre("pytest -q"))
        self.assert_denied(self.pre("eslint ."))
        self.post("pytest -q 2>&1 | tail -5")
        self.assert_denied(self.pre("pytest -q"))
        (self.work / "c.log").write_text("")
        for command in ("eslint . &> c.log", "mypy src |& tail -5"):
            self.post(command)
            self.assert_denied(self.pre(command))
        self.edit()
        self.post("pytest -q && eslint . && mypy src")
        for command in ("pytest -q", "eslint .", "mypy src"):
            self.assert_denied(self.pre(command))
        self.post(GATE)
        reason = self.assert_denied(self.pre("cargo clippy --all-targets -- -D warnings"))
        self.assertTrue(reason.startswith(DENY_START + "cargo clippy --all-targets -- -D warnings' already ran"))
        self.assert_denied(self.pre("cargo test --all-targets --no-fail-fast"))
        self.edit()
        self.post("pytest -q || eslint .")
        self.assert_denied(self.pre("pytest -q"))
        self.assert_allowed(self.pre("eslint ."))
        self.setUp()
        self.fail("pytest -q; eslint . | tail -3", "Exit code 1")
        self.assert_denied(self.pre("pytest -q"))
        self.assert_denied(self.pre("eslint ."))

    def test_git_and_filesystem_tree_changes_allow_rerun(self):
        repo = self.make_committed_repo("r1")
        self.post("cargo test", cwd=repo)
        self.assert_denied(self.pre("cargo test", cwd=repo))
        time.sleep(0.05)
        (repo / "tracked.py").write_text("merged\n")
        self.git(repo, "commit", "-q", "-am", "merge-like change")
        self.assert_allowed(self.pre("cargo test", cwd=repo))
        repo2 = self.make_committed_repo("r2")
        self.git(repo2, "checkout", "-q", "-b", "other")
        (repo2 / "tracked.py").write_text("other\n")
        self.git(repo2, "commit", "-q", "-am", "other")
        self.git(repo2, "checkout", "-q", "-")
        self.post("cargo test", cwd=repo2)
        time.sleep(0.05)
        self.git(repo2, "merge", "-q", "--no-ff", "-m", "merge", "other")
        self.assert_allowed(self.pre("cargo test", cwd=repo2))
        repo3 = self.make_committed_repo("r3")
        (repo3 / "tracked.py").write_text("dirty\n")
        (repo3 / "new.py").write_text("n\n")
        self.post("cargo test", cwd=repo3)
        self.assert_denied(self.pre("cargo test", cwd=repo3))
        self.assert_denied(self.pre("cargo test", cwd=repo3))
        (repo3 / "tracked.py").write_text("changed before the next run\n")
        time.sleep(0.05)
        self.post("pytest", cwd=repo3)
        self.assert_denied(self.pre("pytest", cwd=repo3))
        shutil.rmtree(repo3 / ".git")
        self.assert_allowed(self.pre("cargo test", cwd=repo3))
        for idx, mutate in enumerate(
            (
                lambda r: (r / "tracked.py").write_text("b\n"),
                lambda r: (r / "fresh.py").write_text("b\n"),
                lambda r: (r / "tracked.py").unlink(),
            )
        ):
            r = self.make_repo(f"fs{idx}")
            self.post("pytest", cwd=r)
            self.assert_denied(self.pre("pytest", cwd=r))
            time.sleep(0.05)
            mutate(r)
            self.assert_allowed(self.pre("pytest", cwd=r))

    def test_help_probes_and_loop_repeats(self):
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
        self.post("cargo test")
        self.post("pytest")
        self.assert_allowed(self.pre("cargo test --help"))
        self.assert_allowed(self.pre("pytest -h"))
        self.assert_denied(self.pre("cargo test"))
        self.assert_denied(self.pre("pytest"))
        self.setUp()
        self.post("pytest tests")
        self.assert_denied(self.pre("pytest tests && grep -h x f"))
        self.assert_denied(self.pre("grep -h x f; pytest tests"))
        self.post("pytest tests && grep -h x f")
        self.assertEqual(len(self.state_files()), 1)
        for command in ("pytest --headed", "pytest -rh", "pytest -k 'a -h'"):
            self.post(command)
            self.assert_denied(self.pre(command))
        self.post("pytest tests/x.py")
        self.assert_allowed(self.pre("for i in 1 2 3; do pytest tests/x.py; done"))
        self.post("for i in 1 2 3; do pytest tests/x.py; done")
        self.assert_denied(self.pre("pytest tests/x.py"))
        self.assert_allowed(self.pre("for i in 1 2 3; do pytest tests/x.py; done"))
        for command in (
            "while true; do pytest tests/x.py; done",
            "until false; do pytest tests/x.py; done",
            "true; pytest tests/x.py",
            "if true; then pytest tests/x.py; fi",
            "for i in 1 2; do echo $i; done; pytest tests/x.py",
            "for i in 1 2; do while true; do pytest tests/x.py; done; done",
            *(f"for i in {v}; do pytest tests/x.py; done" for v in ("1", "$(seq 1)", "{1..1}", "$(seq 3 3)")),
        ):
            self.assert_denied(self.pre(command))
        for v in ("{1..3}", "$(seq 1 3)"):
            self.assert_allowed(self.pre(f"for i in {v}; do pytest tests/x.py; done"))
        self.setUp()
        self.post("for i in $(seq 3); do cargo test; done")
        self.assert_denied(self.pre("cargo test"))
        for command in (
            "for i in $(seq 3); do cargo test; done",
            "for i in 1 2\ndo\n  cargo test\ndone",
            "for i in 1 2; do cargo test 2>&1 | tail -3; done",
        ):
            self.assert_allowed(self.pre(command))

    def test_cut_output_and_deny_suggestions(self):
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
        for index, cut in enumerate(("| head -20", "| grep -c error", "2>&1 | grep -E 'E[0-9]+'")):
            command = f"pytest tests/t{index}.py"
            self.post(f"{command} {cut}")
            self.assert_allowed(self.pre(f"{command} > /tmp/check.log 2>&1"))
        for command, cut in (
            ("pytest tests/r0.py", "| rg '^(Ran|OK|FAILED)'"),
            ("pytest tests/r1.py", "2>&1 | rg -A 3 FAILED"),
            ("pytest tests/r2.py", "| rg"),
            ("python3 -m unittest discover -s tests", "2>&1 | rg '^(Ran|OK|FAILED)'"),
        ):
            with self.subTest(command=command, cut=cut):
                self.post(f"{command} {cut}")
                self.assert_allowed(self.pre(f"{command} > /tmp/check.log 2>&1"))
                reason = self.assert_denied(self.pre(command))
                self.assertIn("tail, head, grep or rg", reason)
                self.assertIn("no tail, head, grep or rg after it", reason)
        self.post("pytest -q | tail -3")
        for command in (
            "pytest -q",
            "pytest -q | tail -50",
            "pytest -q 2> err.log",
            "pytest -q > /dev/null",
            "pytest -q >&2",
        ):
            self.assert_denied(self.pre(command))
        self.edit()
        self.post("pytest -q 2>&1 | tee /tmp/check.log | tail -3")
        self.assert_denied(self.pre("pytest -q > /tmp/check.log 2>&1"))
        (self.work / "sub").mkdir()
        self.post("cd sub && npm test 2>&1 | tail -2", cwd=self.work)
        self.assertIn(
            "`<check> > /tmp/check.log 2>&1`", self.assert_denied(self.pre("cd sub && npm test", cwd=self.work))
        )
        for typed in ("cd sub && npm test", "npx eslint .", "FOO=1 pytest -q"):
            self.post(typed + " 2>&1 | tail -3", cwd=self.work)
            self.assert_allowed(self.pre(typed + " > /tmp/check.log 2>&1", cwd=self.work))
        cut_run = "ruff check $(git diff --name-only | grep py) | grep -c E"
        self.post(cut_run)
        cut_reason = self.assert_denied(self.pre(cut_run))
        self.assertNotIn("--name-only > /tmp/check.log", cut_reason)
        self.assertIn("rather than built by a `$( )` substitution", cut_reason)
        self.edit()
        self.post("pytest -q")
        plain = self.assert_denied(self.pre("pytest -q"))
        self.assertIn(
            "fix every failure in one batch, then run it once more with its output redirected to /tmp/check.log", plain
        )
        self.assertIn("one loop over two or more values, `for i in 1 2 3; do <check>; done`", plain)
        self.assert_allowed(self.pre("for i in 1 2 3; do pytest -q; done"))
        self.edit()
        self.assert_allowed(self.pre("pytest -q > /tmp/check.log 2>&1"))

    def test_writing_formatters_and_git_tree_rewrites(self):
        self.post("cargo clippy && cargo test")
        for command in (
            "cargo fmt && cargo clippy",
            "prettier --write . && eslint . && cargo test",
            "ruff format . && cargo test",
            "cargo fmt && cargo clippy && cargo test",
        ):
            self.assert_allowed(self.pre(command))
        for command in (
            "cargo fmt --check && cargo clippy",
            "prettier --check . && cargo clippy",
            "ruff format --check . && cargo clippy",
        ):
            self.assert_denied(self.pre(command))
        self.post("ruff check .")
        for git_cmd in GIT_TREE_REWRITES.splitlines():
            with self.subTest(git_cmd=git_cmd):
                self.assert_allowed(self.pre(f"git {git_cmd} && ruff check ."))
        self.post("git merge --ff-only topic")
        self.assert_allowed(self.pre("ruff check ."))
        self.post("ruff check .")
        self.assert_denied(self.pre("git status && ruff check ."))
        self.assert_denied(self.pre("git log --merges && ruff check ."))
        self.post("pytest")
        self.post("cargo fmt && cargo clippy")
        self.assert_allowed(self.pre("pytest"))
        self.assert_denied(self.pre("cargo clippy"))
        self.fail(GATE, "Exit code 1")
        self.assert_allowed(self.pre(GATE))
        self.assert_allowed(self.pre("ruff check x"))
        self.post("ruff check x")
        self.assert_allowed(self.pre("ruff check --fix x && ruff check x"))

    def test_environment_pruning_and_error_handling(self):
        self.assert_allowed(self.fire("PostToolUse", command="pytest", env_extra={"CLAUDE_SKIP_HOOKS": "1"}))
        self.assertFalse(self.state_root.exists())
        for stdin in ("not json", "[1]", "{", ""):
            self.assert_allowed(self.fire_raw(stdin))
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
        self.setUp()
        (self.home / ".claude").write_text("a file, not a directory")
        self.assert_allowed(self.pre("pytest"))


if __name__ == "__main__":
    unittest.main()
