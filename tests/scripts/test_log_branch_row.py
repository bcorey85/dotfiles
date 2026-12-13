"""Checks for log_branch_row.py: it appends one branch row summed from the branch's facts file, its review rows and
git, and names a fact it could not get in `failed`.

Every case runs in a temp git repo with HOME set to a temp dir and the row files in it, so nothing reaches a real log.

Script location: LOG_BRANCH_ROW_SCRIPT, defaulting to the script in the tree these tests sit in.
"""

import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest
import urllib.parse

import credit_seed
import row_files
import toolkit_paths

SCRIPT = pathlib.Path(os.environ.get("LOG_BRANCH_ROW_SCRIPT") or toolkit_paths.TELEMETRY_DIR / "log_branch_row.py")

GIT_ENV = {
    "GIT_AUTHOR_NAME": "t",
    "GIT_AUTHOR_EMAIL": "t@example.com",
    "GIT_COMMITTER_NAME": "t",
    "GIT_COMMITTER_EMAIL": "t@example.com",
    "GIT_CONFIG_GLOBAL": "/dev/null",
    "GIT_CONFIG_SYSTEM": "/dev/null",
}

BRANCH = "planted-branch-zq"
SESSION = "session-branch"
FACT_TIME = "2026-01-01T10:00:00.000Z"


class LogBranchRowTest(unittest.TestCase):
    def setUp(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        self.temp_root = pathlib.Path(temp_dir.name).resolve()
        self.home = self.temp_root / "home"
        (self.home / ".claude").mkdir(parents=True)
        self.row_env = row_files.install(self.temp_root)
        self.repo = self.temp_root / "repo"
        self.repo.mkdir()
        self.git("init", "-q", "-b", BRANCH)
        self.commit_file("kept.txt")
        self.base = self.git("rev-parse", "HEAD")

    def git(self, *args, stdin=None):
        return subprocess.run(
            ["git", *args],
            cwd=self.repo,
            env={**os.environ, **GIT_ENV},
            check=True,
            capture_output=True,
            text=True,
            input=stdin,
        ).stdout.strip()

    def commit_file(self, name):
        (self.repo / name).write_text(f"{name}\n")
        self.git("add", name)
        self.git("commit", "-q", "-m", name)
        return self.git("rev-parse", "HEAD")

    def patch_id(self, sha):
        diff = self.git("diff-tree", "-p", "--root", sha)
        return self.git("patch-id", "--stable", stdin=diff + "\n").split()[0]

    def environment(self):
        caller_env = {
            key: value
            for key, value in os.environ.items()
            if key not in ("CLAUDE_TOOLKIT_TELEMETRY", "CLAUDE_CODE_SESSION_ID")
        }
        return {**caller_env, **GIT_ENV, **self.row_env, "HOME": str(self.home), "CLAUDE_TOOLKIT_TELEMETRY": "1"}

    def run_writer(self):
        return subprocess.run(
            [sys.executable, str(SCRIPT), "--repo", str(self.repo), "--base", self.base],
            cwd=self.repo,
            env=self.environment(),
            capture_output=True,
            text=True,
        )

    def write_facts(self, branch, facts):
        facts_file = self.repo / ".git" / "branch-facts" / (urllib.parse.quote(branch, safe="") + ".jsonl")
        facts_file.parent.mkdir(parents=True, exist_ok=True)
        facts_file.write_text("".join(json.dumps(fact) + "\n" for fact in facts))

    def turn_fact(self):
        usage = {"claude-sonnet-4": {"input": 1, "cache_write": 2, "cache_read": 3, "output": 4}}
        return {
            "at": FACT_TIME,
            "kind": "turn",
            "session": SESSION,
            "agent": "main",
            "start": FACT_TIME,
            "end": "2026-01-01T10:00:30.000Z",
            "usage": usage,
            "version": "2.1.0",
        }

    def commit_fact(self, sha, patch_id):
        return {"at": FACT_TIME, "kind": "commit", "session": SESSION, "sha": sha, "patch_id": patch_id}

    def branch_rows(self):
        return row_files.file_rows(self.row_env, "BRANCH_RECAP_FILE")

    def test_a_rebased_agent_commit_still_counts_as_an_agent_commit(self):
        agent_sha = self.commit_file("agent.txt")
        self.commit_file("user.txt")
        rebased_sha = "0" * 40
        self.write_facts(BRANCH, [self.turn_fact(), self.commit_fact(rebased_sha, self.patch_id(agent_sha))])
        self.run_writer()
        (row,) = self.branch_rows()
        self.assertEqual((row["agent_commits"], row["user_commits"]), (1, 1))

    def test_facts_recorded_under_a_renamed_branchs_old_name_are_counted(self):
        self.git("checkout", "-q", "-b", "old-name")
        agent_sha = self.commit_file("agent.txt")
        self.write_facts("old-name", [self.turn_fact(), self.commit_fact(agent_sha, self.patch_id(agent_sha))])
        self.git("branch", "-m", "new-name")
        self.run_writer()
        (row,) = self.branch_rows()
        self.assertEqual((row["branch"], row["agent_commits"]), ("new-name", 1))
        self.assertNotIn("session", row.get("failed", []))

    def test_review_counts_by_level_come_from_the_branch_rows_only(self):
        own = [
            credit_seed.run_row(SESSION, "2026-01-01T10:00:10Z", "run-own", BRANCH, scope="phase", iter=1),
            credit_seed.finding_row(
                SESSION, "2026-01-01T10:00:11Z", "f1", BRANCH, "a.py", 1, level="must-fix", actioned="fixed"
            ),
            credit_seed.finding_row(SESSION, "2026-01-01T10:00:11Z", "f2", BRANCH, "a.py", 2, level="must-fix"),
            credit_seed.finding_row(SESSION, "2026-01-01T10:00:11Z", "f3", BRANCH, "a.py", 3, level="nit"),
        ]
        other = [
            credit_seed.run_row(
                "session-other", "2026-01-01T10:00:10Z", "run-other", "other-branch", scope="phase", iter=1
            ),
            credit_seed.run_row(
                "session-other", "2026-01-01T10:00:12Z", "run-other-2", "other-branch", scope="phase", iter=2
            ),
        ]
        other += [
            credit_seed.finding_row(
                "session-other", "2026-01-01T10:00:11Z", f"g{number}", "other-branch", "b.py", number, level="must-fix"
            )
            for number in range(3)
        ]
        findings_file = pathlib.Path(self.row_env["REVIEW_FINDINGS_FILE"])
        findings_file.write_text("".join(json.dumps(row) + "\n" for row in own + other))
        self.run_writer()
        (row,) = self.branch_rows()
        self.assertEqual((row["found_must_fix"], row["fixed_must_fix"], row["found_nit"]), (2, 1, 1))
        self.assertEqual(row["review_rounds"], 1)

    def test_no_facts_file_writes_the_row_with_failed_session_and_exits_4(self):
        done = self.run_writer()
        self.assertEqual(done.returncode, 4, done.stderr)
        (row,) = self.branch_rows()
        self.assertEqual(row["branch"], BRANCH)
        self.assertIn("session", row["failed"])

    def test_a_moving_base_ref_is_resolved_to_the_merge_base(self):
        common = self.base
        self.git("checkout", "-qb", "trunk")
        self.commit_file("upstream.txt")
        self.git("checkout", "-q", BRANCH)
        self.commit_file("branch.txt")
        self.base = "trunk"

        self.run_writer()

        (row,) = self.branch_rows()
        self.assertEqual(row["base"], common)

    def test_an_unresolvable_base_records_size_and_commit_failures(self):
        self.base = "missing-base"

        self.run_writer()

        (row,) = self.branch_rows()
        base_failures = [label for label in row["failed"] if label in ("size", "commits")]
        self.assertEqual(base_failures, ["size", "commits"])

    def test_a_rerun_with_no_plan_folder_keeps_the_phases_of_the_branchs_earlier_row(self):
        plan_folder = self.repo / "docs" / "plans" / "t"
        plan_folder.mkdir(parents=True)
        (plan_folder / "spec.md").write_text("# Plan\n\n## Phase 1: One\n\n## Phase 2: Two\n")
        self.write_facts(BRANCH, [self.turn_fact()])
        subprocess.run(
            [sys.executable, str(SCRIPT), "--repo", str(self.repo), "--base", self.base, "--task-dir", "docs/plans/t"],
            cwd=self.repo,
            env=self.environment(),
            capture_output=True,
            text=True,
        )

        self.run_writer()

        first, rerun = self.branch_rows()
        self.assertEqual((first["phases"], rerun["phases"]), (2, 2))

    def test_a_refresh_preserves_ticket_source_failure_until_the_ticket_is_read(self):
        folder = self.repo / "plan"
        folder.mkdir()
        ticket = folder / "00-ticket.md"
        ticket.write_bytes(b"\xff")
        argv = [sys.executable, str(SCRIPT), "--repo", str(self.repo), "--base", self.base, "--task-dir", "plan"]
        subprocess.run(argv, cwd=self.repo, env=self.environment(), capture_output=True, text=True)

        refreshed = self.run_writer()
        self.assertIn("ticket", self.branch_rows()[-1]["failed"])
        self.assertIn("ticket:", refreshed.stderr)

        ticket.write_text("Issue type: Bug\n")
        subprocess.run(argv, cwd=self.repo, env=self.environment(), capture_output=True, text=True)
        self.run_writer()
        self.assertNotIn("ticket", self.branch_rows()[-1].get("failed", []))


if __name__ == "__main__":
    unittest.main()
