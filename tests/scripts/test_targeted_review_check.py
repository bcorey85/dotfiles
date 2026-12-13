"""Publication regressions for the changed-path review check."""

import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

import toolkit_paths

SCRIPT = os.environ.get("FULL_CHECK_SCRIPT") or toolkit_paths.REVIEW_DIR / "full_check.py"


class TargetedReviewCheckTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.repo = pathlib.Path(scratch.name)
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)
        self.commit("--allow-empty", "-m", "base")
        tests = self.repo / "tests"
        (tests / "scripts").mkdir(parents=True)
        (tests / "scripts/test_changed.py").touch()
        subprocess.run(["git", "-C", str(self.repo), "add", "tests/scripts/test_changed.py"], check=True)
        self.commit("-m", "changed test")
        (tests / "parallel_tests.py").write_text(
            "import sys\nassert len(sys.argv) == 2\n"
            "print('1 tests in 1 files, 0 failed' if sys.argv[1] == 'test_changed.py' else 'no tests ran')\n"
        )
        (self.repo / "CLAUDE.md").write_text("Quality check: `exit 91`\n")
        self.log = self.repo / ".git/targeted.log"

    def commit(self, *args):
        subprocess.run(
            ["git", "-C", str(self.repo), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", *args],
            check=True,
        )

    def targeted(self, *args):
        return subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                str(self.repo),
                "--targeted",
                "--base",
                "HEAD^",
                "--log",
                str(self.log),
                *args,
            ],
            capture_output=True,
            text=True,
            check=False,
            timeout=30,
        )

    def test_changed_path_run_does_not_record_full_check_receipt(self):
        completed = self.targeted()
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        self.assertTrue(self.log.is_file(), completed.stdout)
        self.assertFalse((self.repo / ".git/full-check/receipts.jsonl").exists())

    def test_passing_command_does_not_hide_another_command_that_ran_zero_tests(self):
        (self.repo / "plan.md").write_text(
            "# Plan\n\n## Phase 1: Verify\n\n#### Automated Verification:\n\n"
            "- [ ] `python3 tests/parallel_tests.py test_other.py` passes\n"
        )
        completed = self.targeted("--plan", "plan.md", "--phase", "1")
        self.assertNotEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        output = self.log.read_text()
        self.assertIn("1 tests in 1 files, 0 failed", output)
        self.assertIn("no tests ran", output)
        evidence = (self.repo / ".git/full-check/targeted-evidence.jsonl").read_text().splitlines()
        self.assertFalse(json.loads(evidence[-1]).get("tested"))
