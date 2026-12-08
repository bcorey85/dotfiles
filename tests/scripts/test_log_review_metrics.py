import json
import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest

import fake_ledger

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
REAL_CLAUDE = REPO_ROOT / "claude" / ".claude"
SCRIPT = pathlib.Path(
    os.environ.get("LOG_REVIEW_METRICS_SCRIPT") or REAL_CLAUDE / "skills" / "review" / "log-review-metrics"
)
TELEMETRY_ENABLED_SCRIPT = pathlib.Path(
    os.environ.get("TELEMETRY_ENABLED_SCRIPT") or REAL_CLAUDE / "scripts" / "telemetry" / "telemetry_enabled.sh"
)
KV_SCRIPT = REAL_CLAUDE / "scripts" / "lib" / "_kv.sh"
LEDGER_LIB_SCRIPT = REAL_CLAUDE / "scripts" / "lib" / "_ledger.sh"
LEDGER_WRITE_SCRIPT = REAL_CLAUDE / "scripts" / "telemetry" / "ledger-write"
REPO_NAME_SCRIPT = REAL_CLAUDE / "scripts" / "tools" / "repo-name"

GIT_ENV = {
    "GIT_AUTHOR_NAME": "t",
    "GIT_AUTHOR_EMAIL": "t@example.com",
    "GIT_COMMITTER_NAME": "t",
    "GIT_COMMITTER_EMAIL": "t@example.com",
    "GIT_CONFIG_GLOBAL": "/dev/null",
    "GIT_CONFIG_SYSTEM": "/dev/null",
}


class LogReviewMetricsRepoTest(unittest.TestCase):
    def setUp(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        self.root = pathlib.Path(temp_dir.name)
        self.home = self.root / "home"
        (self.home / ".claude").mkdir(parents=True)
        review_dir = self.root / "claude" / "skills" / "review"
        self.scripts_dir = self.root / "claude" / "scripts"
        review_dir.mkdir(parents=True)
        telemetry_dir = self.scripts_dir / "telemetry"
        telemetry_dir.mkdir(parents=True)
        (self.scripts_dir / "lib").mkdir()
        (self.scripts_dir / "tools").mkdir()
        shutil.copy2(REPO_NAME_SCRIPT, self.scripts_dir / "tools" / "repo-name")
        self.script = review_dir / "log-review-metrics"
        shutil.copy2(SCRIPT, self.script)
        shutil.copy2(TELEMETRY_ENABLED_SCRIPT, telemetry_dir / "telemetry_enabled.sh")
        shutil.copy2(KV_SCRIPT, self.scripts_dir / "lib" / "_kv.sh")
        shutil.copy2(LEDGER_LIB_SCRIPT, self.scripts_dir / "lib" / "_ledger.sh")
        shutil.copy2(LEDGER_WRITE_SCRIPT, telemetry_dir / "ledger-write")
        self.ledger_env = fake_ledger.install(self.root)

        self.main_repo = self.root / "mainrepo"
        self.main_repo.mkdir()
        self.git(self.main_repo, "init", "-q")
        (self.main_repo / "README.md").write_text("hello\n", encoding="utf-8")
        self.git(self.main_repo, "add", "README.md")
        self.git(self.main_repo, "commit", "-q", "-m", "init")
        self.worktree = self.root / "wt-some-branch"
        self.git(self.main_repo, "worktree", "add", "-q", "-b", "some-branch", str(self.worktree))

    def git(self, cwd, *args):
        env = {**os.environ, **GIT_ENV}
        return subprocess.run(["git", *args], cwd=cwd, env=env, check=True, capture_output=True, text=True).stdout

    def run_metrics(self, *args, telemetry="1", cwd=None):
        env = {**os.environ, **GIT_ENV, "HOME": str(self.home), "CLAUDE_TOOLKIT_TELEMETRY": telemetry,
               **self.ledger_env}
        return subprocess.run([str(self.script), *args], env=env, cwd=cwd or self.worktree, capture_output=True,
                              text=True)

    def logged_metrics_row_at(self, out_value, expected_log_path, *args):
        metrics_run = self.run_metrics(f"out={out_value}", "iter=7", *args)
        self.assertEqual(metrics_run.returncode, 0, metrics_run.stderr)

        logged_lines = expected_log_path.read_text().splitlines()
        self.assertEqual(len(logged_lines), 1)

        metrics_row = json.loads(logged_lines[0])
        self.assertEqual(metrics_row["iter"], "7")
        return metrics_row

    def ledger_row(self, *args):
        metrics_run = self.run_metrics("iter=7", "result=PASS", *args)
        self.assertEqual(metrics_run.returncode, 0, metrics_run.stderr)
        rows = fake_ledger.local_rows(self.ledger_env, "review_metrics")
        self.assertEqual(len(rows), 1)
        return rows[0]

    def test_the_writer_runs_in_the_callers_checkout_and_names_the_main_repo(self):
        row = self.ledger_row()
        self.assertEqual(row["branch"], "some-branch")
        self.assertEqual(row["repo"], "mainrepo")

    def test_root_runs_the_writer_in_that_checkout_from_another_folder(self):
        metrics_run = self.run_metrics("iter=7", "result=PASS", f"root={self.worktree}", cwd=self.root)
        self.assertEqual(metrics_run.returncode, 0, metrics_run.stderr)

        (row,) = fake_ledger.local_rows(self.ledger_env, "review_metrics")
        self.assertEqual(row["branch"], "some-branch")
        self.assertNotIn("root", row)

    def test_a_caller_repo_is_never_sent(self):
        self.assertEqual(self.ledger_row("repo=wt-some-branch")["repo"], "mainrepo")

    def test_the_branch_is_stored_as_branch_and_the_result_with_spaces(self):
        row = self.ledger_row("result=PASS WITH WARNINGS")
        self.assertEqual((row["branch"], row["result"]), ("some-branch", "PASS WITH WARNINGS"))
        self.assertNotIn("branch_key", row)

    def test_findings_and_not_dispatched_results_are_accepted_and_stored(self):
        for sent, stored in (("findings", "findings"), ("NOT DISPATCHED", "NOT DISPATCHED")):
            with self.subTest(result=sent):
                pathlib.Path(self.ledger_env["REVIEW_METRICS_FILE"]).unlink(missing_ok=True)

                row = self.ledger_row(f"result={sent}")

                self.assertEqual(row["result"], stored)

    def test_diff_base_is_accepted_and_never_stored(self):
        self.assertNotIn("diff_base", self.ledger_row("diff_base=origin/master"))

    def test_an_unquoted_spaced_result_is_refused_and_writes_no_row(self):
        metrics_run = self.run_metrics("iter=7", "result=PASS", "WITH", "WARNINGS")

        self.assertEqual(metrics_run.returncode, 2)
        self.assertIn("'WITH' is not key=value", metrics_run.stderr)
        self.assertEqual(fake_ledger.local_rows(self.ledger_env, "review_metrics"), [])

    def test_a_result_outside_the_verdict_set_or_missing_is_refused(self):
        for args, telemetry in ((["result=plan impact"], "1"), ([], "1"), (["result=plan impact"], "0")):
            with self.subTest(args=args, telemetry=telemetry):
                metrics_run = self.run_metrics("iter=7", *args, telemetry=telemetry)

                self.assertEqual(metrics_run.returncode, 2)
                self.assertIn("is not one of PASS", metrics_run.stderr)
                self.assertEqual(fake_ledger.local_rows(self.ledger_env, "review_metrics"), [])

    def test_out_path_expands_only_a_leading_tilde_slash(self):
        tilde_user_dir = self.worktree / "~user"
        tilde_user_dir.mkdir()
        tilde_in_name_log_path = self.root / "a~b.jsonl"
        cases = [
            ("leading tilde slash expands to home", "~/x", self.home / "x"),
            ("tilde user is not expanded", "~user/x", tilde_user_dir / "x"),
            ("tilde inside a path is literal", tilde_in_name_log_path, tilde_in_name_log_path),
        ]
        for name, out_value, expected_log_path in cases:
            with self.subTest(name):
                self.logged_metrics_row_at(out_value, expected_log_path)
        with self.subTest("bare tilde expands to the home directory and exits nonzero"):
            metrics_run = self.run_metrics("out=~", "iter=7")
            self.assertNotEqual(metrics_run.returncode, 0)

    def test_help_prints_usage_and_writes_nothing(self):
        for flag in ("--help", "-h"):
            with self.subTest(flag=flag):
                metrics_run = self.run_metrics(flag)
                self.assertEqual((metrics_run.returncode, metrics_run.stderr), (0, ""))
                self.assertIn("usage: log-review-metrics key=value", metrics_run.stdout)
                self.assertEqual(fake_ledger.local_rows(self.ledger_env), [])


if __name__ == "__main__":
    unittest.main()
