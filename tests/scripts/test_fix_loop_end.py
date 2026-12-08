"""Tests for review/fix_loop_end.py: /fix's escape rows and Aikido replies after the loop ends."""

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

CORE_SCRIPT = os.environ.get("REVIEW_CORE_SCRIPT", str(REVIEW_DIR / "review_core.py"))
SCRIPT = os.environ.get("FIX_LOOP_END_SCRIPT", str(REVIEW_DIR / "fix_loop_end.py"))


def run_core(*args):
    proc = subprocess.run([sys.executable, CORE_SCRIPT, *args], capture_output=True, text=True)
    payload = json.loads(proc.stdout) if proc.stdout.strip() else None
    return proc.returncode, payload, proc.stderr


def write_text(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


GRADES = {"advisory": ("nit", "core:N", "other")}
DEFAULT_GRADE = ("should-fix", "core:S4", "bug")


def graded(finding):
    level, rule_id, finding_class = GRADES.get(finding["severity"], DEFAULT_GRADE)
    return {"level": level, "rule_id": rule_id, "class": finding_class, **finding}


def write_findings(path, findings):
    write_text(path, json.dumps({"findings": [graded(finding) for finding in findings]}))


class FixFollowUpTest(unittest.TestCase):
    """/fix's escape rows and Aikido replies after the loop ends, each written once however often the step reruns."""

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
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a - b\n")
        state = os.path.join(root, "state.json")
        run_core("start", "--repo", repo, "--base", "HEAD", "--state", state, "--max-rounds", "1")
        fpath = os.path.join(root, "f.json")
        write_findings(fpath, [{"file": "app.py", "line": 2, "severity": "fix", "title": "Wrong op", "detail": "+"}])
        run_core("record", "--state", state, "--in", fpath)
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return b + a\n")
        _, ver, _ = run_core("verify", "--state", state)
        self.assertEqual([item["file"] for item in ver["next"]["fixed"]], ["app.py"])
        return root, state

    def run_core_env(self, env, *args):
        proc = subprocess.run([sys.executable, SCRIPT, *args], capture_output=True, text=True, env=env)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads(proc.stdout)

    def test_escape_logs_one_row_for_a_fixed_file_across_reruns(self):
        import fake_ledger

        root, state = self.fixed_state()
        home = os.path.join(root, "home")
        os.makedirs(os.path.join(home, ".claude"))
        ledger_env = fake_ledger.install(pathlib.Path(root))
        caller_env = {key: value for key, value in os.environ.items() if key != "CLAUDE_CODE_SESSION_ID"}
        env = {**caller_env, **ledger_env, "HOME": home, "CLAUDE_TOOLKIT_TELEMETRY": "1"}
        spec = "file=app.py|class=bug|level=must-fix|rule_id=core:M3|gate_missed=review|guard=none|desc=wrong operator"
        for _ in range(2):
            self.run_core_env(env, "escape", "--state", state, "--escape", spec)
        rows = fake_ledger.recorded_rows(ledger_env, "review_escape")
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]["level"], rows[0]["rule_id"]), ("must-fix", "core:M3"))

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


if __name__ == "__main__":
    unittest.main()
