"""Failure-class fixture suite for scripts/review_driver.py.

Each test reproduces a failure class that lowers planted-bug recall against live /review.
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = os.environ.get("REVIEW_DRIVER_SCRIPT", str(ROOT / "scripts" / "review_driver.py"))
CORE = Path(SCRIPT).with_name("review_core.py")

PROSE_CLAUDE = """#!/bin/sh
printf '%s' '{"result": "I looked at the diff and it seems fine overall."}'
"""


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


if __name__ == "__main__":
    unittest.main()
