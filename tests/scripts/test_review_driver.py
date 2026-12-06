"""Failure-class fixture suite for review/review_driver.py.

Each test reproduces a failure class that lowers planted-bug recall against live /review.
"""

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from toolkit_paths import LIB_DIR, REVIEW_DIR

sys.path.insert(0, str(LIB_DIR))
import reviewed_tree

SCRIPT = os.environ.get("REVIEW_DRIVER_SCRIPT", str(REVIEW_DIR / "review_driver.py"))
CORE = Path(SCRIPT).with_name("review_core.py")

PROSE_CLAUDE = """#!/bin/sh
printf '%s' '{"result": "I looked at the diff and it seems fine overall."}'
"""

COMMENT_FINDING_CLAUDE = """#!/usr/bin/env python3
import json, os, sys
args = sys.argv[1:]
prompt = args[args.index("-p") + 1]
if "--json-schema" in args:
    finding = {"file": "app.py", "line": 2, "severity": "fix", "title": "Stale comment",
               "detail": "The comment says add subtracts b; that claim does not hold."}
    print(json.dumps({"structured_output": {"findings": [finding]}}))
else:
    with open(os.environ["CODER_PROMPT_FILE"], "w", encoding="utf-8") as handle:
        handle.write(prompt)
    print(json.dumps({"result": "Edited the comment."}))
"""

SCRIPTED_CLAUDE = """#!/usr/bin/env python3
import json, os, sys
args = sys.argv[1:]
if "--json-schema" not in args:
    print(json.dumps({"result": "done"}))
    sys.exit(0)
print(json.dumps({"structured_output": {"findings": json.loads(os.environ.get("FAKE_FINDINGS", "[]"))}}))
"""


def driver_module():
    sys.path.insert(0, str(Path(SCRIPT).parent))
    spec = importlib.util.spec_from_file_location("review_driver_under_test", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def write_text(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


class ReviewDriverFailureClassesTest(unittest.TestCase):
    def make_repo(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        repo = os.path.join(tmp.name, "repo")
        os.makedirs(repo)
        subprocess.run(["git", "-C", repo, "init", "-q"], check=True)
        subprocess.run(["git", "-C", repo, "config", "user.email", "test@example.com"], check=True)
        subprocess.run(["git", "-C", repo, "config", "user.name", "Test"], check=True)
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a + b\n")
        subprocess.run(["git", "-C", repo, "add", "."], check=True)
        subprocess.run(["git", "-C", repo, "commit", "-q", "-m", "init"], check=True)
        return tmp.name, repo

    def test_prose_reviewer_reply_fails_the_step_and_is_not_recorded_clean(self):
        root, repo = self.make_repo()
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a - b\n")
        bin_dir = os.path.join(root, "bin")
        fake = os.path.join(bin_dir, "claude")
        write_text(fake, PROSE_CLAUDE)
        os.chmod(fake, 0o755)
        state = os.path.join(root, "state.json")
        env = {**os.environ, "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}"}

        proc = subprocess.run(
            [
                sys.executable,
                SCRIPT,
                "--harness",
                "claude",
                "--repo",
                repo,
                "--state",
                state,
                "--agents-dir",
                os.path.join(root, "agents"),
            ],
            capture_output=True,
            text=True,
            env=env,
        )

        self.assertNotEqual(proc.returncode, 0)
        status = subprocess.run(
            [sys.executable, str(CORE), "status", "--state", state], capture_output=True, text=True
        )
        self.assertEqual(json.loads(status.stdout)["next"]["action"], "review")

    def test_comment_finding_gives_the_fixer_the_comment_rule(self):
        root, repo = self.make_repo()
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    # subtracts b\n    return a + b\n")
        bin_dir = os.path.join(root, "bin")
        fake = os.path.join(bin_dir, "claude")
        write_text(fake, COMMENT_FINDING_CLAUDE)
        os.chmod(fake, 0o755)
        prompt_file = os.path.join(root, "coder-prompt.txt")
        env = {**os.environ, "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}", "CODER_PROMPT_FILE": prompt_file}

        subprocess.run(
            [sys.executable, SCRIPT, "--harness", "claude", "--repo", repo, "--max-rounds", "1",
             "--state", os.path.join(root, "state.json"), "--agents-dir", os.path.join(root, "agents")],
            capture_output=True,
            text=True,
            env=env,
        )

        with open(prompt_file, encoding="utf-8") as handle:
            self.assertIn(driver_module().COMMENT_FINDING_RULE, handle.read())

    def test_loop_ending_with_an_open_finding_records_no_review_credit(self):
        root, repo = self.make_repo()
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    # subtracts b\n    return a + b\n")
        bin_dir = os.path.join(root, "bin")
        fake = os.path.join(bin_dir, "claude")
        write_text(fake, COMMENT_FINDING_CLAUDE)
        os.chmod(fake, 0o755)
        home = os.path.join(root, "home")
        env = {
            **os.environ,
            "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
            "CODER_PROMPT_FILE": os.path.join(root, "coder-prompt.txt"),
            "HOME": home,
            "CLAUDE_CODE_SESSION_ID": "credit-test",
        }

        proc = subprocess.run(
            [sys.executable, SCRIPT, "--harness", "claude", "--repo", repo, "--max-rounds", "1",
             "--state", os.path.join(root, "state.json"), "--agents-dir", os.path.join(root, "agents")],
            capture_output=True,
            text=True,
            env=env,
        )

        result = json.loads(proc.stdout)
        self.assertTrue(result["open"])
        self.assertFalse(os.path.exists(os.path.join(home, ".claude", "state", "review-gate")))

    def scripted_env(self, root, **extra):
        bin_dir = os.path.join(root, "bin")
        fake = os.path.join(bin_dir, "claude")
        write_text(fake, SCRIPTED_CLAUDE)
        os.chmod(fake, 0o755)
        return {
            **os.environ,
            "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
            "HOME": os.path.join(root, "home"),
            "CLAUDE_CODE_SESSION_ID": "driver-test",
            **extra,
        }

    def run_driver(self, root, repo, env, *extra_args):
        return subprocess.run(
            [sys.executable, SCRIPT, "--harness", "claude", "--repo", repo, "--state", os.path.join(root, "state.json"),
             "--agents-dir", os.path.join(root, "agents"), *extra_args],
            capture_output=True,
            text=True,
            env=env,
        )

    def test_clean_end_records_review_credit_the_push_check_reads(self):
        root, repo = self.make_repo()
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a - b\n")
        env = self.scripted_env(root, FAKE_FINDINGS="[]")

        proc = self.run_driver(root, repo, env)

        self.assertEqual(json.loads(proc.stdout)["credit"], "recorded")
        with mock.patch.dict(os.environ, {"HOME": env["HOME"]}):
            self.assertTrue(reviewed_tree.is_reviewed("driver-test", repo))

if __name__ == "__main__":
    unittest.main()
