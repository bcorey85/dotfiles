"""Checks for log_escape.py: it writes one escape row and one escape-text row per user-reported defect, tied to the
review credit the defect got past, or a pre-credit finding row when no credit qualifies.

Every case runs in a temp git repo with HOME set to a temp dir and the row files and the credit store in it, so
nothing reaches a real log.

Script location: LOG_ESCAPE_SCRIPT, defaulting to ~/.claude/scripts/telemetry/log_escape.py.
"""

import datetime
import importlib.util
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

import credit_seed
import row_files
import toolkit_paths

SCRIPT = pathlib.Path(os.environ.get("LOG_ESCAPE_SCRIPT") or toolkit_paths.TELEMETRY_DIR / "log_escape.py")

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
TITLE = "planted title zq"


def finding_item(**overrides):
    item = {
        "file": "src/a.py",
        "line": 7,
        "severity": "fix",
        "title": TITLE,
        "detail": "planted detail zq",
        "level": "must-fix",
        "rule_id": "core:M3",
        "class": "bug",
        "user_reported": True,
    }
    return {**item, **overrides}


class LogEscapeTest(unittest.TestCase):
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
        (self.repo / "kept.txt").write_text("one\n")
        self.git("add", "kept.txt")
        self.git("commit", "-q", "-m", "base")
        self.base = self.git("rev-parse", "HEAD")

    def git(self, *args):
        return subprocess.run(
            ["git", *args], cwd=self.repo, env={**os.environ, **GIT_ENV}, check=True, capture_output=True, text=True
        ).stdout.strip()

    def environment(self, **extra):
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
            **extra,
        }

    def run_writer(self, *args, env=None):
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args],
            cwd=self.repo,
            env=env or self.environment(),
            capture_output=True,
            text=True,
        )

    def write_findings(self, items, **top_level):
        findings_path = self.temp_root / "findings.json"
        findings_path.write_text(json.dumps({"findings": items, **top_level}))
        return str(findings_path)

    def seed(self, credits, rows):
        credit_seed.seed(self.gate_dir, self.row_env["REVIEW_FINDINGS_FILE"], self.repo, credits, rows)

    def run_row(self, session, date, run_id, branch, **extra):
        reviewed = {"diff_base": self.base, "head": self.base}
        return credit_seed.run_row(session, date, run_id, branch, **{**reviewed, **extra})

    def seed_standard_credit(self):
        credits = [credit_seed.credit(CREDIT_AT, SESSION, self.base)]
        self.seed(credits, [self.run_row(SESSION, RUN_DATE, "run-mine", BRANCH)])

    def escape_rows(self):
        return row_files.file_rows(self.row_env, "REVIEW_ESCAPES_FILE")

    def text_rows(self):
        return row_files.file_rows(self.row_env, "ESCAPE_TEXT_FILE")

    def test_an_escape_is_written_as_two_rows_with_desc_only_in_the_text_row(self):
        self.seed_standard_credit()
        done = self.run_writer("--findings", self.write_findings([finding_item()], stage="pr-human"))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout), {"logged": 1, "already": 0, "pre_credit": 0, "failed": []})
        (row,) = self.escape_rows()
        (text_row,) = self.text_rows()
        self.assertNotIn("desc", row)
        self.assertEqual(text_row["desc"], TITLE)
        self.assertEqual((row["schema_version"], row["branch"], row["head"]), (3, BRANCH, self.base))
        self.assertEqual((row["stage_found"], row["file"], row["line"]), ("pr-human", "src/a.py", 7))
        self.assertEqual((row["line_commit"], row["user_reported"], row["lane"]), (self.base, 1, "code"))

    def test_telemetry_off_writes_nothing(self):
        self.seed_standard_credit()
        done = self.run_writer(
            "--findings", self.write_findings([finding_item()]), env=self.environment(CLAUDE_TOOLKIT_TELEMETRY="0")
        )
        self.assertEqual((done.returncode, done.stdout), (0, "not logged: toolkit telemetry is off\n"))
        self.assertEqual((self.escape_rows(), self.text_rows()), ([], []))

    def test_telemetry_off_still_refuses_a_bad_findings_file(self):
        bad = self.temp_root / "bad.json"
        bad.write_text("not json")
        done = self.run_writer("--findings", str(bad), env=self.environment(CLAUDE_TOOLKIT_TELEMETRY="0"))
        self.assertEqual(done.returncode, 2, done.stderr)
        self.assertEqual((self.escape_rows(), self.text_rows()), ([], []))

    def test_an_unparseable_seeded_at_exits_2_naming_the_field_and_writes_nothing(self):
        self.seed_standard_credit()
        findings = self.write_findings([finding_item()], seeded_at="yesterday")
        done = self.run_writer("--findings", findings)
        self.assertEqual(done.returncode, 2, done.stderr)
        self.assertIn("seeded_at", done.stderr)
        self.assertEqual((self.escape_rows(), self.text_rows()), ([], []))

    def test_an_item_missing_user_reported_exits_2_naming_the_field_and_writes_nothing(self):
        self.seed_standard_credit()
        item = finding_item()
        del item["user_reported"]
        done = self.run_writer("--findings", self.write_findings([item]))
        self.assertEqual(done.returncode, 2, done.stderr)
        self.assertIn("user_reported", done.stderr)
        self.assertEqual((self.escape_rows(), self.text_rows()), ([], []))

    def test_a_failed_seed_snapshot_writes_the_row_with_line_commit_failed_and_exits_4(self):
        self.seed_standard_credit()
        (self.repo / "kept.txt").write_text("two\n")
        snapshot_refs = self.repo / ".git" / "refs" / "review-snapshots"
        snapshot_refs.parent.mkdir(parents=True, exist_ok=True)
        snapshot_refs.write_text("a file, not a folder\n")
        done = self.run_writer("--findings", self.write_findings([finding_item()]))
        self.assertEqual(done.returncode, 4, done.stderr)
        (row,) = self.escape_rows()
        self.assertIn("line_commit", row["failed"])

    def test_a_dirty_tree_stamps_the_line_with_a_snapshot_commit_on_head(self):
        self.seed_standard_credit()
        (self.repo / "kept.txt").write_text("two\n")
        done = self.run_writer("--findings", self.write_findings([finding_item()]))
        self.assertEqual(done.returncode, 0, done.stderr)
        (row,) = self.escape_rows()
        self.assertNotEqual(row["line_commit"], self.base)
        self.assertEqual(self.git("rev-parse", f"{row['line_commit']}^"), self.base)
        refs = self.git("for-each-ref", "refs/review-snapshots/")
        self.assertIn(row["line_commit"], refs)
        self.assertIn("refs/review-snapshots/seed-", refs)

    def test_an_unfixed_defect_with_loop_end_is_actioned_none_and_a_fixed_one_fixed(self):
        loop_end = self.temp_root / "loop-end.json"
        loop_end.write_text(
            json.dumps(
                {
                    "repo": str(self.repo),
                    "reason": "clean",
                    "blocker": None,
                    "findings": [
                        {"file": "src/a.py", "line": 7, "title": "t", "status": "fixed"},
                        {"file": "src/a.py", "line": 9, "title": "t", "status": "open"},
                    ],
                }
            )
        )
        items = [finding_item(line=7), finding_item(line=9)]
        done = self.run_writer("--findings", self.write_findings(items), "--loop-end", str(loop_end))
        self.assertEqual(done.returncode, 0, done.stderr)
        rows = row_files.local_rows(self.row_env, "review_finding")
        self.assertEqual({row["line"]: row["actioned"] for row in rows}, {7: "fixed", 9: "none"})

    def test_a_detached_head_with_tied_branches_exits_4_naming_branch(self):
        self.git("branch", "tied-branch")
        self.git("checkout", "-q", "--detach")
        done = self.run_writer("--findings", self.write_findings([finding_item()]))
        self.assertEqual(done.returncode, 4, done.stderr)
        failed = json.loads(done.stdout)["failed"]
        self.assertIn("branch", failed[0]["failed"])
        (row,) = self.escape_rows()
        self.assertEqual((row["file"], row["line"]), ("src/a.py", 7))
        self.assertIn("branch", row["failed"])
        self.assertNotIn("branch", row)

    def test_a_credited_run_with_no_diff_base_leaves_miss_reason_out_and_exits_4(self):
        credits = [credit_seed.credit(CREDIT_AT, SESSION, self.base)]
        self.seed(credits, [self.run_row(SESSION, RUN_DATE, "run-mine", BRANCH, diff_base=None)])
        done = self.run_writer("--findings", self.write_findings([finding_item()]))
        self.assertEqual(done.returncode, 4, done.stderr)
        (row,) = self.escape_rows()
        self.assertNotIn("miss_reason", row)
        self.assertIn("miss_reason", row["failed"])
        self.assertIn("miss_reason", json.loads(done.stdout)["failed"][0]["failed"])

    def test_the_same_file_and_line_on_another_branch_is_logged_again(self):
        credits = [
            credit_seed.credit("2026-01-01T10:00:20.000Z", "session-a", self.base),
            credit_seed.credit("2026-01-02T10:00:20.000Z", "session-b", self.base),
        ]
        self.seed(
            credits,
            [
                self.run_row("session-a", RUN_DATE, "run-a", "branch-a"),
                self.run_row("session-b", "2026-01-02T10:00:10Z", "run-b", "branch-b"),
            ],
        )
        on_a = self.run_writer("--findings", self.write_findings([finding_item()], branch="branch-a"))
        self.assertEqual(on_a.returncode, 0, on_a.stderr)
        on_b = self.run_writer("--findings", self.write_findings([finding_item()], branch="branch-b"))
        self.assertEqual(on_b.returncode, 0, on_b.stderr)
        summary = json.loads(on_b.stdout)
        self.assertEqual((summary["logged"], summary["already"]), (1, 0))

    def test_an_unwritable_escape_file_exits_4_with_the_reason_and_still_logs_the_text_row(self):
        self.seed_standard_credit()
        blocker = self.temp_root / "blocker"
        blocker.write_text("a file, not a folder\n")
        env = self.environment(REVIEW_ESCAPES_FILE=str(blocker / "review-escapes.jsonl"))
        done = self.run_writer("--findings", self.write_findings([finding_item()]), env=env)
        self.assertEqual(done.returncode, 4, done.stderr)
        self.assertIn("could not append review_escape row", done.stderr)
        self.assertEqual(len(self.text_rows()), 1)
        self.assertEqual(json.loads(done.stdout)["failed"][0]["file"], "src/a.py")

    def test_an_unwritable_text_file_still_logs_the_primary_escape_once(self):
        self.seed_standard_credit()
        blocker = self.temp_root / "blocker"
        blocker.write_text("a file, not a folder\n")
        env = self.environment(ESCAPE_TEXT_FILE=str(blocker / "escape-text.jsonl"))
        findings = self.write_findings([finding_item(), finding_item()])

        done = self.run_writer("--findings", findings, env=env)

        (row,) = self.escape_rows()
        self.assertEqual((row["file"], row["line"]), ("src/a.py", 7))
        self.assertEqual(done.returncode, 4, done.stderr)
        summary = json.loads(done.stdout)
        self.assertEqual((summary["logged"], summary["already"]), (1, 1))
        (failure,) = summary["failed"]
        self.assertEqual((failure["file"], failure["line"], failure["failed"]), ("src/a.py", 7, ["append"]))
        self.assertIn("escape_text", failure["reason"])

    def test_retract_withdraws_the_row_of_a_file_and_line_in_both_files(self):
        self.seed_standard_credit()
        logged = self.run_writer("--findings", self.write_findings([finding_item()]))
        self.assertEqual(logged.returncode, 0, logged.stderr)
        retracted = self.run_writer("--retract", "--file", "src/a.py", "--line", "7", "--reason", "user reversed")
        self.assertEqual(retracted.returncode, 0, retracted.stderr)
        for rows in (self.escape_rows(), self.text_rows()):
            self.assertEqual(len(rows), 2)
            marker = rows[-1]
            self.assertEqual((marker["withdrawn"], marker["reason"]), (1, "user reversed"))
            self.assertEqual((marker["retract_of"], marker["file"], marker["line"]), (rows[0]["date"], "src/a.py", 7))

    def test_a_credit_from_another_branch_in_the_same_worktree_is_skipped(self):
        credits = [
            credit_seed.credit("2026-01-02T10:00:20.000Z", "session-other", self.base),
            credit_seed.credit(CREDIT_AT, SESSION, self.base),
        ]
        rows = [
            self.run_row("session-other", "2026-01-02T10:00:10Z", "run-other", "other-branch"),
            self.run_row(SESSION, RUN_DATE, "run-mine", BRANCH),
        ]
        self.seed(credits, rows)
        done = self.run_writer("--findings", self.write_findings([finding_item()]))
        self.assertEqual(done.returncode, 0, done.stderr)
        (row,) = self.escape_rows()
        self.assertEqual((row["credit_at"], row["run_id"]), (CREDIT_AT, ["run-mine"]))

    def test_the_credit_before_the_stamp_names_its_session_run_rows_on_this_branch(self):
        credits = [
            credit_seed.credit("2026-01-01T10:00:05.500Z", SESSION, self.base),
            credit_seed.credit(CREDIT_AT, SESSION, self.base),
            credit_seed.credit("2026-01-01T10:01:00.000Z", SESSION, self.base),
        ]
        rows = [
            self.run_row(SESSION, "2026-01-01T10:00:05Z", "run-same-second", BRANCH),
            self.run_row(SESSION, "2026-01-01T10:00:12Z", "run-second", BRANCH),
            self.run_row("session-other", "2026-01-01T10:00:09Z", "run-other-session", BRANCH),
            self.run_row(SESSION, "2026-01-01T10:00:08Z", "run-first", BRANCH),
            self.run_row(SESSION, "2026-01-01T10:00:30Z", "run-after", BRANCH),
        ]
        self.seed(credits, rows)
        findings = self.write_findings([finding_item()], seeded_at="2026-01-01T10:00:40.000Z")
        done = self.run_writer("--findings", findings)
        self.assertEqual(done.returncode, 0, done.stderr)
        (row,) = self.escape_rows()
        self.assertEqual((row["credit_at"], row["run_id"]), (CREDIT_AT, ["run-first", "run-second"]))

    def commit_dated(self, moment):
        (self.repo / "kept.txt").write_text("merged\n")
        self.git("add", "kept.txt")
        dated = {**os.environ, **GIT_ENV, "GIT_COMMITTER_DATE": moment, "GIT_AUTHOR_DATE": moment}
        subprocess.run(["git", "commit", "-q", "-m", "merge"], cwd=self.repo, env=dated, check=True)
        return self.git("rev-parse", "HEAD")

    def test_a_prod_escape_skips_a_credit_written_after_the_merge(self):
        merge = self.commit_dated("2026-01-02T10:00:00Z")
        credits = [
            credit_seed.credit(CREDIT_AT, SESSION, self.base),
            credit_seed.credit("2026-01-03T10:00:20.000Z", "session-late", self.base),
        ]
        rows = [
            self.run_row(SESSION, RUN_DATE, "run-before", BRANCH),
            self.run_row("session-late", "2026-01-03T10:00:10Z", "run-after", BRANCH),
        ]
        self.seed(credits, rows)
        findings = self.write_findings([finding_item()], stage="prod", line_commit=merge, branch=BRANCH)
        done = self.run_writer("--findings", findings)
        self.assertEqual(done.returncode, 0, done.stderr)
        (row,) = self.escape_rows()
        self.assertEqual((row["credit_at"], row["run_id"]), (CREDIT_AT, ["run-before"]))

    def test_a_branchless_prod_item_does_not_claim_the_checkout_branch_or_credit(self):
        merge = self.commit_dated("2026-01-02T10:00:00Z")
        self.seed_standard_credit()
        findings = self.write_findings([finding_item(stage="prod")], stage="cc", line_commit=merge)

        done = self.run_writer("--findings", findings)

        (row,) = self.escape_rows()
        self.assertNotIn("branch", row)
        self.assertNotIn("credit_at", row)
        self.assertIn("branch", row["failed"])
        self.assertEqual(done.returncode, 4, done.stderr)

    def test_a_prod_escape_with_an_unreadable_merge_time_falls_back_to_now_and_names_line_commit_failed(self):
        spec = importlib.util.spec_from_file_location("log_escape_under_test", SCRIPT)
        log_escape = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(log_escape)
        findings = log_escape.escape_findings.load(self.write_findings([finding_item()]))
        failed = []
        before = datetime.datetime.now(datetime.timezone.utc)
        edge = log_escape.credit_edge(self.repo, findings, "prod", "e" * 40, failed)
        self.assertEqual(failed, ["line_commit"])
        self.assertGreaterEqual(edge, before)

    def test_a_pr_comment_on_an_unavailable_commit_keeps_the_sha_without_claiming_pre_credit(self):
        self.seed_standard_credit()
        missing = "e" * 40
        findings = self.write_findings([finding_item(line_commit=missing)], stage="pr-human")

        done = self.run_writer("--findings", findings)

        self.assertEqual(done.returncode, 4, done.stderr)
        (row,) = self.escape_rows()
        self.assertEqual(row["line_commit"], missing)
        self.assertIn("credit", row["failed"])
        self.assertEqual(json.loads(done.stdout)["pre_credit"], 0)

    def test_a_credit_whose_merge_base_is_not_in_the_repo_is_not_claimed(self):
        credits = [credit_seed.credit(CREDIT_AT, SESSION, "f" * 40)]
        self.seed(credits, [self.run_row(SESSION, RUN_DATE, "run-mine", BRANCH)])
        done = self.run_writer("--findings", self.write_findings([finding_item()]))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout)["pre_credit"], 1)
        self.assertEqual(self.escape_rows(), [])

    def test_a_credit_whose_merge_base_is_not_an_ancestor_is_not_claimed(self):
        self.git("checkout", "-q", "-b", "diverged")
        (self.repo / "kept.txt").write_text("diverged\n")
        self.git("commit", "-q", "-am", "diverged")
        diverged = self.git("rev-parse", "HEAD")
        self.git("checkout", "-q", BRANCH)
        credits = [credit_seed.credit(CREDIT_AT, SESSION, diverged)]
        self.seed(credits, [self.run_row(SESSION, RUN_DATE, "run-mine", BRANCH)])
        done = self.run_writer("--findings", self.write_findings([finding_item()]))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout)["pre_credit"], 1)
        self.assertEqual(self.escape_rows(), [])

    def test_no_credit_writes_a_pre_credit_finding_and_no_escape(self):
        done = self.run_writer("--findings", self.write_findings([finding_item()], stage="pr-human"))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout)["pre_credit"], 1)
        self.assertEqual((self.escape_rows(), self.text_rows()), ([], []))
        (row,) = row_files.local_rows(self.row_env, "review_finding")
        self.assertEqual(
            (row["gate"], row["scope"], row["iter"], row["disposition"], row["actioned"]),
            ("pr-human", "standalone", 0, "fix", "none"),
        )
        self.assertEqual((row["file"], row["line"], row["branch"]), ("src/a.py", 7, BRANCH))

    def test_a_credit_with_no_run_rows_writes_the_row_with_failed_and_exits_4(self):
        credits = [
            credit_seed.credit("2026-01-01T10:00:05.100Z", SESSION, self.base),
            credit_seed.credit(CREDIT_AT, SESSION, self.base),
        ]
        self.seed(credits, [self.run_row(SESSION, "2026-01-01T10:00:05Z", "run-same-second", BRANCH)])
        done = self.run_writer("--findings", self.write_findings([finding_item()]))
        self.assertEqual(done.returncode, 4, done.stderr)
        (row,) = self.escape_rows()
        self.assertEqual(row["credit_at"], CREDIT_AT)
        self.assertNotIn("run_id", row)
        self.assertIn("run_id", row["failed"])

    def test_a_repeat_report_of_one_file_line_from_a_later_run_is_not_logged_twice(self):
        self.seed_standard_credit()
        findings = self.write_findings([finding_item()])
        self.assertEqual(self.run_writer("--findings", findings).returncode, 0)
        again = self.run_writer("--findings", findings)
        self.assertEqual(again.returncode, 0, again.stderr)
        self.assertEqual(json.loads(again.stdout)["already"], 1)
        self.assertEqual((len(self.escape_rows()), len(self.text_rows())), (1, 1))

    def test_miss_reason_takes_the_first_matching_bucket(self):
        for name in ("reviewed.py", "dismissed.py", "elsewhere.py", "overlooked.py"):
            (self.repo / name).write_text("x = 1\n")
        self.git("add", ".")
        self.git("commit", "-q", "-m", "reviewed files")
        head = self.git("rev-parse", "HEAD")
        credits = [credit_seed.credit(CREDIT_AT, SESSION, self.base)]
        run = self.run_row(SESSION, RUN_DATE, "run-1", BRANCH, diff_base=self.base, head=head)
        seen = "2026-01-01T10:00:11Z"
        rows = [
            run,
            credit_seed.finding_row(SESSION, seen, "f1", BRANCH, "reviewed.py", 12, actioned="fixed"),
            credit_seed.finding_row(SESSION, seen, "f2", BRANCH, "dismissed.py", 4, actioned="skipped_fp"),
            credit_seed.finding_row(SESSION, seen, "f3", BRANCH, "elsewhere.py", 1, actioned="fixed"),
        ]
        self.seed(credits, rows)
        reported = [
            ("reviewed.py", 10),
            ("dismissed.py", 3),
            ("elsewhere.py", 100),
            ("not_in_diff.py", 1),
            ("overlooked.py", 1),
        ]
        items = [finding_item(file=file_name, line=line) for file_name, line in reported]
        done = self.run_writer("--findings", self.write_findings(items))
        self.assertEqual(done.returncode, 0, done.stderr)
        buckets = {row["file"]: row["miss_reason"] for row in self.escape_rows()}
        self.assertEqual(
            buckets,
            {
                "reviewed.py": "seen-fixed-wrong",
                "dismissed.py": "seen-dismissed",
                "elsewhere.py": "seen-elsewhere",
                "not_in_diff.py": "not-reviewed",
                "overlooked.py": "overlooked",
            },
        )


if __name__ == "__main__":
    unittest.main()
