import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
SCRIPT_DIR = pathlib.Path(
    os.environ.get("VERIFY_BRANCH_SCRIPT_DIR") or REPO_ROOT / "claude" / ".claude" / "scripts" / "review"
)
PREP = SCRIPT_DIR / "verify-prep"
LOG = SCRIPT_DIR / "verify-log"

GIT_ENV = {
    "GIT_AUTHOR_NAME": "t",
    "GIT_AUTHOR_EMAIL": "t@example.com",
    "GIT_COMMITTER_NAME": "t",
    "GIT_COMMITTER_EMAIL": "t@example.com",
    "GIT_CONFIG_GLOBAL": "/dev/null",
    "GIT_CONFIG_SYSTEM": "/dev/null",
}

STUB_LOGGER = "#!/usr/bin/env bash\nexit 0\n"

TICKET_TEXT = """# LED-99: Scope test

## Acceptance

- First behavior in a.py works
- Second behavior in b.py works
"""


class VerifyPrepScopeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = pathlib.Path(tmp.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.state_dir = self.root / "state"
        self.home = self.root / "home"
        self.home.mkdir()
        self.stub_logger = self.root / "stub-logger.sh"
        self.stub_logger.write_text(STUB_LOGGER)
        self.stub_logger.chmod(0o755)

        self.env = {
            **os.environ,
            **GIT_ENV,
            "HOME": str(self.home),
            "VERIFY_STATE_DIR": str(self.state_dir),
            "LOG_REVIEW_FINDING_SCRIPT": str(self.stub_logger),
            "LOG_ESCAPE_SCRIPT": str(self.stub_logger),
            "PATH": f"{self.root / 'empty-bin'}:{os.environ.get('PATH', '')}",
        }
        (self.root / "empty-bin").mkdir()

        self._git("init", "-b", "master")
        (self.repo / "shared.py").write_text("header = 0\n\n\n\n\nbase = 1\n")
        (self.repo / "other.py").write_text("other = 1\n")
        self._git("add", ".")
        self._git("commit", "-m", "base")

        self._git("checkout", "-b", "feat/scope")
        self.task_dir = self.repo / "docs" / "plans" / "LED-99"
        self.task_dir.mkdir(parents=True)
        (self.task_dir / "00-ticket.md").write_text(TICKET_TEXT)
        (self.task_dir / "spec.md").write_text("# Plan\n\n## Automated Verification\n- `pytest`\n")
        (self.repo / "a.py").write_text("a = 1\n")
        (self.repo / "b.py").write_text("b = 1\n")
        (self.repo / "shared.py").write_text("header = 0\n\n\n\n\nbase = 1\nbranch = 2\n")
        self._git("add", ".")
        self._git("commit", "-m", "feature")

    def _git(self, *args, check=True):
        return subprocess.run(
            ["git", *args],
            cwd=self.repo,
            env=self.env,
            text=True,
            capture_output=True,
            check=check,
        )

    def _run_script(self, script, *args, stdin_text=None):
        return subprocess.run(
            [sys.executable, str(script), *args],
            cwd=self.repo,
            env=self.env,
            input=stdin_text,
            text=True,
            capture_output=True,
            check=False,
        )

    def test_large_plan_file_and_diff_sizes_listed_for_sliced_reading(self):
        big_notes = self.task_dir / "01-research.md"
        big_notes.write_text("# Research\n" + ("x" * 30_000) + "\n")
        self._git("add", str(big_notes))
        self._git("commit", "-m", "add large research doc")

        res = self._run_script(PREP, str(self.task_dir), "--base", "master")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn(str(big_notes.resolve()), res.stdout)
        self.assertIn("KB", res.stdout)
        self.assertIn("read in slices", res.stdout)
        self.assertIn("diff (`git diff", res.stdout)

    def test_clean_base_merge_scopes_review_and_extra_commit_reverts_to_full(self):
        prep1 = self._run_script(PREP, str(self.task_dir), "--base", "master")
        self.assertEqual(prep1.returncode, 0, prep1.stderr)
        log1 = self._run_script(LOG, "review", "--result", "PASS", "--rows", "-", stdin_text="[]")
        self.assertEqual(log1.returncode, 0, log1.stderr)

        # Advance master on a non-conflicting line of shared.py and merge cleanly into feat/scope.
        self._git("checkout", "master")
        (self.repo / "shared.py").write_text("header = 1\n\n\n\n\nbase = 1\n")
        (self.repo / "other.py").write_text("other = 2\n")
        self._git("add", "shared.py", "other.py")
        self._git("commit", "-m", "master update")
        self._git("checkout", "feat/scope")
        self._git("merge", "--no-edit", "master")

        prep_clean_merge = self._run_script(PREP, str(self.task_dir), "--base", "master")
        self.assertEqual(prep_clean_merge.returncode, 0, prep_clean_merge.stderr)
        self.assertIn("Scoped merge peer review", prep_clean_merge.stdout)
        self.assertIn("Files changed on both sides: shared.py", prep_clean_merge.stdout)
        self.assertIn("other.py", prep_clean_merge.stdout)
        self.assertNotIn("Branch-wide peer review", prep_clean_merge.stdout)

        # Add a normal commit on top: must fall back to full branch-wide review.
        (self.repo / "a.py").write_text("a = 2\n")
        self._git("add", "a.py")
        self._git("commit", "-m", "follow-up edit")
        prep_after_commit = self._run_script(PREP, str(self.task_dir), "--base", "master")
        self.assertEqual(prep_after_commit.returncode, 0, prep_after_commit.stderr)
        self.assertIn("Branch-wide peer review", prep_after_commit.stdout)
        self.assertNotIn("Scoped merge peer review", prep_after_commit.stdout)

    def test_incremental_verifier_narrows_to_touched_criterion_and_falls_back_on_unmapped_file(self):
        prep1 = self._run_script(PREP, str(self.task_dir), "--base", "master")
        self.assertEqual(prep1.returncode, 0, prep1.stderr)
        log_rev = self._run_script(LOG, "review", "--result", "PASS", "--rows", "-", stdin_text="[]")
        self.assertEqual(log_rev.returncode, 0, log_rev.stderr)

        prep2 = self._run_script(PREP, str(self.task_dir), "--base", "master")
        self.assertEqual(prep2.returncode, 0, prep2.stderr)
        verified_sha = self._git("rev-parse", "HEAD").stdout.strip()[:10]
        rows = [
            {
                "item": "Ticket #1: First behavior in a.py works",
                "verdict": "done",
                "file": "a.py",
                "line": 1,
                "evidence": "ok",
            },
            {
                "item": "Ticket #2: Second behavior in b.py works",
                "verdict": "done",
                "file": "b.py",
                "line": 1,
                "evidence": "ok",
            },
        ]
        log_rows = self._run_script(LOG, "--rows", "-", stdin_text=json.dumps(rows))
        self.assertEqual(log_rows.returncode, 0, log_rows.stderr)

        # Edit only a.py -> narrows to Ticket #1, carries over Ticket #2 with verified_sha.
        (self.repo / "a.py").write_text("a = 99\n")
        self._git("add", "a.py")
        self._git("commit", "-m", "touch a.py")
        prep_narrow = self._run_script(PREP, str(self.task_dir), "--base", "master")
        self.assertEqual(prep_narrow.returncode, 0, prep_narrow.stderr)
        self.assertIn("incremental regrade", prep_narrow.stdout)
        self.assertIn("Ticket #1: First behavior in a.py works", prep_narrow.stdout)
        self.assertIn(f"carried over from {verified_sha}", prep_narrow.stdout)

        # Edit unmapped file shared.py -> cannot map to criteria, prints full payload.
        (self.repo / "shared.py").write_text("base = 1\nbranch = 3\n")
        self._git("add", "shared.py")
        self._git("commit", "-m", "touch unmapped file")
        prep_full = self._run_script(PREP, str(self.task_dir), "--base", "master")
        self.assertEqual(prep_full.returncode, 0, prep_full.stderr)
        self.assertNotIn("incremental regrade", prep_full.stdout)
        self.assertIn("Ticket #1: First behavior in a.py works", prep_full.stdout)
        self.assertIn("Ticket #2: Second behavior in b.py works", prep_full.stdout)


if __name__ == "__main__":
    unittest.main()
