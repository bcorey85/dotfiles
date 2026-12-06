import os
import pathlib
import subprocess
import tempfile
import unittest

HOOK = os.environ.get("PRE_PUSH_HOOK", str(pathlib.Path(__file__).resolve().parents[2] / ".githooks" / "pre-push"))
ZERO_SHA = "0" * 40


class PrePushHookTests(unittest.TestCase):
    def setUp(self):
        repo = tempfile.TemporaryDirectory()
        evals = tempfile.TemporaryDirectory()
        self.addCleanup(repo.cleanup)
        self.addCleanup(evals.cleanup)
        self.repo = pathlib.Path(repo.name)
        self.evals = pathlib.Path(evals.name)
        self.git("init", "-q", "-b", "master")
        self.git("config", "user.name", "test")
        self.git("config", "user.email", "test@example.com")

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.repo, check=True, capture_output=True, text=True).stdout.strip()

    def write(self, relative_path, text="x\n"):
        target = self.repo / relative_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")

    def commit_all(self, message="commit"):
        self.git("add", "-A")
        self.git("commit", "-q", "--no-verify", "-m", message)
        return self.git("rev-parse", "HEAD")

    def install_build_changes(self, exit_code):
        script = self.evals / "bin" / "build_changes.py"
        script.parent.mkdir(parents=True, exist_ok=True)
        script.write_text(
            f"import pathlib, sys\n"
            f"log = pathlib.Path({str(self.evals / 'changes.log')!r})\n"
            f"log.write_text(' '.join(sys.argv[1:]) + '\\n')\n"
            f"sys.exit({exit_code})\n",
            encoding="utf-8",
        )

    def install_runner(self, exit_code):
        log_path = self.evals / "runner.log"
        self.write(
            "tests/parallel_tests.py",
            f"import pathlib, sys\n"
            f"pathlib.Path({str(log_path)!r}).write_text('\\n'.join(sys.argv[1:]) + '\\n')\n"
            f"sys.exit({exit_code})\n",
        )
        return log_path

    def run_hook(self, stdin_lines):
        env = {**os.environ, "AGENT_EVALS_DIR": str(self.evals)}
        return subprocess.run(
            [HOOK, "origin", "git@example.com:repo.git"],
            cwd=self.repo,
            env=env,
            input=stdin_lines,
            capture_output=True,
            text=True,
        )

    def test_non_master_push_and_delete_skip_checks(self):
        self.install_build_changes(1)
        log_path = self.install_runner(1)
        self.write("docs/changes/notes/2026-12-06-a.md", "bad\n")
        self.write("claude/.claude/scripts/gates/demo_gate.py", "x = 1\n")
        self.write("tests/scripts/test_demo_gate.py", "import demo_gate\n")
        sha = self.commit_all("seed")

        branch_push = self.run_hook(f"refs/heads/feat {sha} refs/heads/feat {ZERO_SHA}\n")
        self.assertEqual(branch_push.returncode, 0, branch_push.stderr)
        delete_push = self.run_hook(f"(delete) {ZERO_SHA} refs/heads/master {sha}\n")
        self.assertEqual(delete_push.returncode, 0, delete_push.stderr)
        self.assertFalse(log_path.exists())

    def test_master_push_refuses_failing_change_ledger_at_pushed_commit(self):
        self.install_build_changes(1)
        self.write("docs/changes/notes/2026-12-06-a.md", "bad\n")
        base_sha = self.commit_all("base")
        self.write("docs/changes/notes/2026-12-06-a.md", "still bad\n")
        bad_sha = self.commit_all("bad note")

        refused = self.run_hook(f"refs/heads/master {bad_sha} refs/heads/master {base_sha}\n")
        self.assertEqual(refused.returncode, 1)

        self.install_build_changes(0)
        passed = self.run_hook(f"refs/heads/master {bad_sha} refs/heads/master {base_sha}\n")
        self.assertEqual(passed.returncode, 0, passed.stderr)

    def test_master_push_runs_matching_and_referencing_tests_and_refuses_failure(self):
        self.install_build_changes(0)
        log_path = self.install_runner(1)
        self.write("claude/.claude/scripts/gates/comment_gate.py", "CAP = 2\n")
        self.write("tests/scripts/test_comment_gate.py", "import unittest\n")
        self.write("tests/scripts/test_review_fixes.py", "TARGET = 'comment_gate'\n")
        self.write("tests/scripts/test_unrelated.py", "import unittest\n")
        base_sha = self.commit_all("base")

        self.write("claude/.claude/scripts/gates/comment_gate.py", "CAP = 3\n")
        head_sha = self.commit_all("raise cap")

        refused = self.run_hook(f"refs/heads/master {head_sha} refs/heads/master {base_sha}\n")
        self.assertEqual(refused.returncode, 1)
        ran = log_path.read_text(encoding="utf-8").splitlines()
        self.assertEqual(ran, ["test_comment_gate.py", "test_review_fixes.py"])

        self.install_runner(0)
        fixed_sha = self.commit_all("fix tests")
        passed = self.run_hook(f"refs/heads/master {fixed_sha} refs/heads/master {base_sha}\n")
        self.assertEqual(passed.returncode, 0, passed.stderr)

    def test_master_push_skips_tests_when_suite_receipt_covers_commit(self):
        self.install_build_changes(0)
        log_path = self.install_runner(1)
        self.write("claude/.claude/scripts/tools/suite_receipt.py", "import sys\nsys.exit(0)\n")
        self.write("claude/.claude/scripts/gates/demo_gate.py", "x = 1\n")
        self.write("tests/scripts/test_demo_gate.py", "import demo_gate\n")
        base_sha = self.commit_all("base")

        self.write("claude/.claude/scripts/gates/demo_gate.py", "x = 2\n")
        head_sha = self.commit_all("edit")

        passed = self.run_hook(f"refs/heads/master {head_sha} refs/heads/master {base_sha}\n")
        self.assertEqual(passed.returncode, 0, passed.stderr)
        self.assertFalse(log_path.exists())

    def test_master_push_strips_git_env_before_running_tests(self):
        self.install_build_changes(0)
        env_log = self.evals / "git_env.log"
        self.write(
            "tests/parallel_tests.py",
            f"import os, pathlib, sys\n"
            f"leaked = sorted(k for k in os.environ if k.startswith('GIT_'))\n"
            f"pathlib.Path({str(env_log)!r}).write_text('\\n'.join(leaked))\n"
            f"sys.exit(1 if leaked else 0)\n",
        )
        self.write("claude/.claude/scripts/gates/demo_gate.py", "x = 1\n")
        self.write("tests/scripts/test_demo_gate.py", "import demo_gate\n")
        base_sha = self.commit_all("base")

        self.write("claude/.claude/scripts/gates/demo_gate.py", "x = 2\n")
        head_sha = self.commit_all("edit")

        env = {**os.environ, "AGENT_EVALS_DIR": str(self.evals), "GIT_DIR": str(self.repo / ".git")}
        passed = subprocess.run(
            [HOOK, "origin", "git@example.com:repo.git"],
            cwd=self.repo,
            env=env,
            input=f"refs/heads/master {head_sha} refs/heads/master {base_sha}\n",
            capture_output=True,
            text=True,
        )
        self.assertEqual(passed.returncode, 0, passed.stderr)
        self.assertEqual(env_log.read_text(encoding="utf-8"), "")


if __name__ == "__main__":
    unittest.main()
