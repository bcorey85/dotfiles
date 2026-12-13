"""Tests for review/fix_loop_end.py: seeding escape findings, logging them after the loop ends, Aikido replies."""

import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import credit_seed
import row_files
from toolkit_paths import REVIEW_DIR, TELEMETRY_DIR

SCRIPT = os.environ.get("FIX_LOOP_END_SCRIPT", str(REVIEW_DIR / "fix_loop_end.py"))
LOG_ESCAPE = os.environ.get("LOG_ESCAPE_SCRIPT", str(TELEMETRY_DIR / "log_escape.py"))

GIT_ENV = {
    "GIT_AUTHOR_NAME": "t",
    "GIT_AUTHOR_EMAIL": "t@example.com",
    "GIT_COMMITTER_NAME": "t",
    "GIT_COMMITTER_EMAIL": "t@example.com",
    "GIT_CONFIG_GLOBAL": "/dev/null",
    "GIT_CONFIG_SYSTEM": "/dev/null",
}
BRANCH = "planted-branch-zq"
SESSION = "session-credited"
CREDIT_AT = "2026-01-01T10:00:20.000Z"
RUN_DATE = "2026-01-01T10:00:10Z"


def write_text(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


def finding_item(**overrides):
    item = {
        "file": "app.py",
        "line": 2,
        "severity": "fix",
        "title": "Wrong op",
        "detail": "planted detail",
        "level": "must-fix",
        "rule_id": "core:M3",
        "class": "bug",
        "user_reported": True,
    }
    return {**item, **overrides}


class FixFollowUpTest(unittest.TestCase):
    """The Aikido replies, each written once however often the step reruns."""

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

    def test_reply_posts_each_aikido_comment_once_across_reruns(self):
        root, state = self.fixed_state()
        calls = os.path.join(root, "gh-calls.txt")
        fake_gh = os.path.join(root, "gh")
        write_text(fake_gh, f'#!/bin/sh\necho "$*" >> {calls}\necho owner/repo\n')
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
        write_text(fake_gh, f'#!/bin/sh\necho "$*" >> {calls}\necho owner/repo\n')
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


class SeedAndEscapeTest(unittest.TestCase):
    """The seed stamps the findings file; the escape step logs the seeded defects through the writer."""

    def setUp(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        self.temp_root = pathlib.Path(temp_dir.name).resolve()
        self.home = self.temp_root / "home"
        (self.home / ".claude").mkdir(parents=True)
        self.gate_dir = self.temp_root / "gate"
        self.row_env = row_files.install(self.temp_root)
        self.repo = self.temp_root / "repo"
        self.repo.mkdir()
        self.git("init", "-q", "-b", BRANCH)
        (self.repo / "app.py").write_text("def add(a, b):\n    return a + b\n")
        self.git("add", "app.py")
        self.git("commit", "-q", "-m", "base")
        self.base = self.git("rev-parse", "HEAD")
        credits = [credit_seed.credit(CREDIT_AT, SESSION, self.base)]
        run_row = credit_seed.run_row(SESSION, RUN_DATE, "run-mine", BRANCH, diff_base=self.base, head=self.base)
        credit_seed.seed(self.gate_dir, self.row_env["REVIEW_FINDINGS_FILE"], self.repo, credits, [run_row])
        self.findings_path = self.temp_root / "seeded-findings-1.json"
        self.state_path = self.temp_root / "loop-end-1.json"

    def git(self, *args):
        return subprocess.run(
            ["git", *args], cwd=self.repo, env={**os.environ, **GIT_ENV}, check=True, capture_output=True, text=True
        ).stdout.strip()

    def environment(self):
        caller_env = {
            key: value
            for key, value in os.environ.items()
            if key not in ("CLAUDE_TOOLKIT_TELEMETRY", "CLAUDE_CODE_SESSION_ID")
        }
        return {
            **caller_env,
            **GIT_ENV,
            **self.row_env,
            "HOME": str(self.home),
            "REVIEW_GATE_DIR": str(self.gate_dir),
            "CLAUDE_TOOLKIT_TELEMETRY": "1",
        }

    def run_script(self, *args):
        return subprocess.run(
            [sys.executable, SCRIPT, *args], cwd=self.repo, env=self.environment(), capture_output=True, text=True
        )

    def write_findings(self, items):
        self.findings_path.write_text(json.dumps({"findings": items}))

    def write_state(self, findings, blocker=None):
        loop_end = {"repo": str(self.repo), "reason": "max_rounds_reached", "blocker": blocker, "findings": findings}
        self.state_path.write_text(json.dumps(loop_end))

    def seed(self):
        return self.run_script("seed", "--findings", str(self.findings_path))

    def escape(self):
        return self.run_script("escape", "--state", str(self.state_path))

    def escape_rows(self):
        return row_files.file_rows(self.row_env, "REVIEW_ESCAPES_FILE")

    def test_two_defects_in_one_file_log_two_rows_filled_from_the_seeded_findings(self):
        self.write_findings(
            [
                finding_item(line=1, title="First defect", rule_id="core:M3"),
                finding_item(line=2, title="Second defect", rule_id="core:M4"),
            ]
        )
        self.write_state(
            [
                {"file": "app.py", "line": 1, "title": "First defect", "status": "fixed"},
                {"file": "app.py", "line": 2, "title": "Second defect", "status": "fixed"},
            ]
        )
        seeded = self.seed()
        self.assertEqual(seeded.returncode, 0, seeded.stderr)
        done = self.escape()
        self.assertEqual(done.returncode, 0, done.stderr)
        rows = sorted(self.escape_rows(), key=lambda row: row["line"])
        self.assertEqual(
            [(row["file"], row["line"], row["rule_id"], row["class"], row["level"]) for row in rows],
            [("app.py", 1, "core:M3", "bug", "must-fix"), ("app.py", 2, "core:M4", "bug", "must-fix")],
        )

    def test_seed_refuses_a_finding_without_a_line_and_writes_nothing(self):
        item = finding_item()
        del item["line"]
        self.write_findings([item])
        before = self.findings_path.read_text()
        done = self.seed()
        self.assertEqual(done.returncode, 2, done.stderr)
        self.assertEqual(self.findings_path.read_text(), before)
        self.assertEqual(self.git("for-each-ref", "refs/review-snapshots"), "")

    def test_an_unfixed_or_blocked_user_reported_defect_is_still_logged(self):
        self.write_findings([finding_item()])
        self.write_state(
            [{"file": "app.py", "line": 2, "title": "Wrong op", "status": "open"}],
            blocker="the fixer could not apply a change",
        )
        self.assertEqual(self.seed().returncode, 0)
        done = self.escape()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(len(self.escape_rows()), 1)

    def test_seed_on_a_dirty_tree_stamps_a_snapshot_commit_holding_the_line(self):
        (self.repo / "app.py").write_text("def add(a, b):\n    return a - b  # planted dirty line\n")
        self.write_findings([finding_item()])
        done = self.seed()
        self.assertEqual(done.returncode, 0, done.stderr)
        stamped = json.loads(self.findings_path.read_text())
        self.assertNotEqual(stamped["line_commit"], self.base)
        self.assertIn("planted dirty line", self.git("show", f"{stamped['line_commit']}:app.py"))
        self.assertIn(stamped["line_commit"], self.git("for-each-ref", "refs/review-snapshots"))
        self.assertEqual(stamped["findings"][0]["stage"], "cc")

    def test_seed_keeps_the_stage_a_finding_names_and_stamps_cc_only_when_it_names_none(self):
        self.write_findings([{**finding_item(line=1), "stage": "pr-human"}, finding_item(line=2)])
        done = self.seed()
        self.assertEqual(done.returncode, 0, done.stderr)
        stamped = json.loads(self.findings_path.read_text())
        self.assertEqual([item["stage"] for item in stamped["findings"]], ["pr-human", "cc"])

    def test_a_replaced_credit_still_counts_if_it_qualified_at_seed(self):
        self.write_findings([finding_item()])
        self.write_state([])
        self.assertEqual(self.seed().returncode, 0)
        store = self.gate_dir / "credits.json"
        credits = json.loads(store.read_text())
        credits[str(self.repo)][0]["at"] = "2099-01-01T00:00:00.000Z"
        store.write_text(json.dumps(credits))

        done = self.escape()

        self.assertEqual(done.returncode, 0, done.stderr)
        (row,) = self.escape_rows()
        self.assertEqual((row["credit_at"], row["run_id"]), (CREDIT_AT, ["run-mine"]))

    def test_pr_triage_and_fix_share_one_pre_credit_finding(self):
        (self.gate_dir / "credits.json").unlink()
        self.write_findings([finding_item(review_id=123)])
        comments = self.temp_root / "comments.json"
        comments.write_text(json.dumps({"reviews": [{"id": 123, "commit_id": self.base, "user_type": "Bot"}]}))
        seeded = self.run_script("seed", "--findings", str(self.findings_path), "--pr-comments", str(comments))
        self.assertEqual(seeded.returncode, 0, seeded.stderr)
        triage = subprocess.run(
            [sys.executable, LOG_ESCAPE, "--findings", str(self.findings_path)],
            cwd=self.repo,
            env=self.environment(),
            capture_output=True,
            text=True,
        )
        self.assertEqual(triage.returncode, 0, triage.stderr)
        self.write_state([{"file": "app.py", "line": 2, "title": "Wrong op", "status": "fixed"}])

        fixed = self.escape()

        self.assertEqual(fixed.returncode, 0, fixed.stderr)
        rows = row_files.file_rows(self.row_env, "REVIEW_FINDINGS_FILE")
        before, after = [row for row in rows if row["kind"] == "finding"]
        self.assertEqual((after["finding_id"], after["actioned"]), (before["finding_id"], "fixed"))


if __name__ == "__main__":
    unittest.main()
