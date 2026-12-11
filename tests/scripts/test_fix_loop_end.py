"""Tests for review/fix_loop_end.py: the seeded review's escape rows and Aikido replies after the loop ends."""

import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from toolkit_paths import REVIEW_DIR

SCRIPT = os.environ.get("FIX_LOOP_END_SCRIPT", str(REVIEW_DIR / "fix_loop_end.py"))


def write_text(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


class FixFollowUpTest(unittest.TestCase):
    """The seeded review's escape rows and Aikido replies, each written once however often the step reruns."""

    def make_repo(self, extra_files=None):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        repo = os.path.join(tmp.name, "repo")
        os.makedirs(repo)
        subprocess.run(["git", "-C", repo, "init", "-q"], check=True)
        subprocess.run(["git", "-C", repo, "config", "user.email", "test@example.com"], check=True)
        subprocess.run(["git", "-C", repo, "config", "user.name", "Test"], check=True)
        files = {"app.py": "def add(a, b):\n    return a + b\n", "other.py": "VALUE = 1\n"}
        if extra_files:
            files.update(extra_files)
        for rel_path, content in files.items():
            write_text(os.path.join(repo, rel_path), content)
        subprocess.run(["git", "-C", repo, "add", "."], check=True)
        subprocess.run(["git", "-C", repo, "commit", "-q", "-m", "init"], check=True)
        return tmp.name, repo

    def fixed_state(self):
        root, repo = self.make_repo()
        state = os.path.join(root, "fix-loop-end.json")
        fixed = {"file": "app.py", "line": 2, "title": "Wrong op", "status": "fixed"}
        loop_end = {"repo": repo, "reason": "max_rounds_reached", "blocker": None, "findings": [fixed]}
        write_text(state, json.dumps(loop_end))
        return root, state

    def run_core_env(self, env, *args):
        proc = subprocess.run([sys.executable, SCRIPT, *args], capture_output=True, text=True, env=env)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads(proc.stdout)

    def test_escape_logs_one_row_for_a_fixed_file_across_reruns(self):
        import row_files

        root, state = self.fixed_state()
        home = os.path.join(root, "home")
        os.makedirs(os.path.join(home, ".claude"))
        row_env = row_files.install(pathlib.Path(root))
        caller_env = {key: value for key, value in os.environ.items() if key != "CLAUDE_CODE_SESSION_ID"}
        env = {**caller_env, **row_env, "HOME": home, "CLAUDE_TOOLKIT_TELEMETRY": "1"}
        spec = "file=app.py|class=bug|level=must-fix|rule_id=core:M3|gate_missed=review|guard=none|desc=wrong operator"
        for _ in range(2):
            self.run_core_env(env, "escape", "--state", state, "--escape", spec)
        rows = row_files.file_rows(row_env, "REVIEW_ESCAPES_FILE")
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]["level"], rows[0]["rule_id"]), ("must-fix", "core:M3"))

    def test_escape_reads_a_none_blocker_string_as_no_blocker(self):
        import row_files

        root, state = self.fixed_state()
        with open(state, encoding="utf-8") as handle:
            loop_end = json.load(handle)
        loop_end["blocker"] = "none"
        write_text(state, json.dumps(loop_end))
        home = os.path.join(root, "home")
        os.makedirs(os.path.join(home, ".claude"))
        row_env = row_files.install(pathlib.Path(root))
        caller_env = {key: value for key, value in os.environ.items() if key != "CLAUDE_CODE_SESSION_ID"}
        env = {**caller_env, **row_env, "HOME": home, "CLAUDE_TOOLKIT_TELEMETRY": "1"}
        spec = "file=app.py|class=bug|level=must-fix|rule_id=core:M3|gate_missed=review|guard=none|desc=wrong operator"
        self.run_core_env(env, "escape", "--state", state, "--escape", spec)
        rows = row_files.file_rows(row_env, "REVIEW_ESCAPES_FILE")
        self.assertEqual(len(rows), 1)

    def test_reply_posts_each_aikido_comment_once_across_reruns(self):
        root, state = self.fixed_state()
        calls = os.path.join(root, "gh-calls.txt")
        fake_gh = os.path.join(root, "gh")
        write_text(fake_gh, f"#!/bin/sh\necho \"$*\" >> {calls}\necho owner/repo\n")
        os.chmod(fake_gh, 0o755)
        env = {**os.environ, "REVIEW_CORE_GH": fake_gh}
        for _ in range(2):
            out = self.run_core_env(env, "reply", "--state", state, "--aikido", "app.py:2=123", "--pr", "7")
        self.assertEqual(out["failures"], [])
        with open(calls, encoding="utf-8") as handle:
            posts = [line for line in handle if line.startswith("api --method POST")]
        self.assertEqual(len(posts), 1)
        self.assertIn("repos/owner/repo/pulls/7/comments/123/replies", posts[0])
        self.assertIn("body=Fixed", posts[0])

    def test_reply_ignores_rejected_and_skipped_findings_and_reports_open_ones(self):
        root, repo = self.make_repo()
        state = os.path.join(root, "fix-loop-end.json")
        findings = [
            {"file": "app.py", "line": 2, "title": "Wrong op", "status": "rejected", "reason": "false positive"},
            {"file": "other.py", "line": 1, "title": "Magic value", "status": "skipped"},
            {"file": "app.py", "line": 1, "title": "Missing docstring", "status": "open"},
        ]
        loop_end = {"repo": repo, "reason": "max_rounds_reached", "blocker": None, "findings": findings}
        write_text(state, json.dumps(loop_end))
        calls = os.path.join(root, "gh-calls.txt")
        fake_gh = os.path.join(root, "gh")
        write_text(fake_gh, f"#!/bin/sh\necho \"$*\" >> {calls}\necho owner/repo\n")
        os.chmod(fake_gh, 0o755)
        env = {**os.environ, "REVIEW_CORE_GH": fake_gh}
        args = ["reply", "--state", state, "--pr", "7"]
        for target in ("app.py:2=1", "other.py:1=2", "app.py:1=3"):
            args += ["--aikido", target]
        self.run_core_env(env, *args)
        with open(calls, encoding="utf-8") as handle:
            posts = [line for line in handle if line.startswith("api --method POST")]
        self.assertEqual(len(posts), 3)
        self.assertIn("body=@AikidoSec ignore: false positive\n", posts[0])
        self.assertIn("body=@AikidoSec ignore: skipped in review\n", posts[1])
        self.assertIn("body=Not fixed in this pass: max_rounds_reached", posts[2])


if __name__ == "__main__":
    unittest.main()
