"""Shared fixtures for the review_driver test files: a throwaway repo, a fake `claude`, driver runs, state reads."""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from toolkit_paths import LIB_DIR, REVIEW_DIR, TOOLS_DIR

sys.path.insert(0, str(LIB_DIR))
import receipt_repo

SCRIPT = os.environ.get("REVIEW_DRIVER_SCRIPT", str(REVIEW_DIR / "review_driver.py"))
CORE = Path(SCRIPT).with_name("review_core.py")

SCRIPTED_CLAUDE = """#!/usr/bin/env python3
import json, os, sys
args = sys.argv[1:]
if "--json-schema" not in args:
    print(json.dumps({"result": os.environ.get("FAKE_CODER_REPLY", "done")}))
    sys.exit(0)
print(json.dumps({"structured_output": {"findings": json.loads(os.environ.get("FAKE_FINDINGS", "[]"))}}))
"""


def write_text(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


def write_executable(path, text):
    write_text(path, text)
    os.chmod(path, 0o755)


def graded(finding):
    """The finding with the level, rule_id and class the findings schema requires."""
    grade = {"level": "should-fix", "rule_id": "core:S4", "class": "bug"}
    return {**grade, **finding}


class ReviewDriverHelpers:
    def make_repo(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        repo = os.path.join(tmp.name, "repo")
        os.makedirs(repo)
        self.git(repo, "init", "-q")
        self.git(repo, "config", "user.email", "test@example.com")
        self.git(repo, "config", "user.name", "Test")
        self.commit_file(repo, "app.py", "def add(a, b):\n    return a + b\n", "init")
        self.git(repo, "update-ref", "refs/remotes/origin/master", "HEAD")
        return tmp.name, repo

    def claude_env(self, root, script, **extra):
        """The process env with a fake `claude` running `script` first on PATH."""
        bin_dir = os.path.join(root, "bin")
        write_executable(os.path.join(bin_dir, "claude"), script)
        return {**os.environ, "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}", **extra}

    def scripted_env(self, root, **extra):
        return self.claude_env(
            root, SCRIPTED_CLAUDE, HOME=os.path.join(root, "home"), CLAUDE_CODE_SESSION_ID="driver-test", **extra
        )

    def run_driver(self, root, repo, env, *extra_args):
        return subprocess.run(
            [
                sys.executable,
                SCRIPT,
                "--harness",
                "claude",
                "--repo",
                repo,
                "--state",
                os.path.join(root, "state.json"),
                "--agents-dir",
                os.path.join(root, "agents"),
                *extra_args,
            ],
            capture_output=True,
            text=True,
            env=env,
        )

    def fake_full_check(self, root, repo, skipped_by_setting=False):
        """A --check command that writes the receipt full_check.py writes, with no receipt planted beforehand."""
        script = os.path.join(root, "fake_full_check.py")
        result = "not run (skipped by the suites-on-GitHub setting)" if skipped_by_setting else "passed"
        write_text(
            script,
            "import sys\n"
            f"sys.path.insert(0, {str(LIB_DIR)!r})\n"
            "import full_check_receipt\n"
            f"repo = {repo!r}\n"
            "run_id = full_check_receipt.write_started_row(repo, 'make test', 'make test')\n"
            "tree = full_check_receipt.current_tree(repo)\n"
            f"full_check_receipt.write_finished_row(repo, run_id, {result!r}, 0, False, False, True, tree, '',"
            f" skipped={skipped_by_setting!r}, skipped_by={'setting' if skipped_by_setting else ''!r})\n",
        )
        return f"python3 {script}"

    def git(self, repo, *args):
        done = subprocess.run(["git", "-C", repo, *args], check=True, capture_output=True, text=True)
        return done.stdout.strip()

    def commit_file(self, repo, name, text, message):
        write_text(os.path.join(repo, name), text)
        self.git(repo, "add", ".")
        self.git(repo, "commit", "-q", "-m", message)
        return self.git(repo, "rev-parse", "HEAD")

    def read_state(self, root, state_name="state.json"):
        with open(os.path.join(root, state_name), encoding="utf-8") as handle:
            return json.load(handle)

    def subtract_repo(self, **env_extra):
        """(root, repo, env) of a repo whose app.py is edited and whose reviewer finds nothing."""
        root, repo = self.make_repo()
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a - b\n")
        return root, repo, self.scripted_env(root, **{"FAKE_FINDINGS": "[]", **env_extra})

    def credited_subtract_run(self):
        """(root, repo, env) after a driver run on an edited app.py that recorded credit."""
        root, repo, env = self.subtract_repo()
        receipt_repo.plant_receipt(repo)
        proc = self.run_driver(root, repo, env)
        self.assertEqual(json.loads(proc.stdout)["credit"], "recorded", proc.stderr)
        return root, repo, env

    def assert_merge_gate_gives_no_branch_credit(self, repo, env):
        sys.path.insert(0, str(TOOLS_DIR))
        import merge_gate

        head = self.git(repo, "rev-parse", "HEAD")
        with mock.patch.dict(os.environ, {"HOME": env["HOME"]}):
            credit = merge_gate.read_branch_credit(repo)
        checked = merge_gate.check_verify_branch(credit, head, repo, "origin/master", head)
        self.assertEqual(len(checked.details), 1)
        self.assertIn("does not contain", checked.details[0])

    def credited_run_then_commit(self, root, repo, env, name, text, message):
        """Edits the tree, runs the driver to a recorded credit on it, then commits it; returns the commit sha."""
        write_text(os.path.join(repo, name), text)
        receipt_repo.plant_receipt(repo)
        proc = self.run_driver(root, repo, env)
        self.assertEqual(json.loads(proc.stdout)["credit"], "recorded", proc.stderr)
        return self.commit_file(repo, name, text, message)

    def state_of_run(self, root, repo, env, state_name):
        self.run_driver(root, repo, env, "--state", os.path.join(root, state_name))
        return self.read_state(root, state_name)
