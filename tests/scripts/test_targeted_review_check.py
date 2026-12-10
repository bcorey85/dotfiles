"""Publication regression: a changed-path review check cannot earn full-check credit."""
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

import toolkit_paths

SCRIPT = os.environ.get("FULL_CHECK_SCRIPT") or toolkit_paths.REVIEW_DIR / "full_check.py"



class TargetedReviewCheckTest(unittest.TestCase):
    def test_changed_path_run_does_not_record_full_check_receipt(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        repo = pathlib.Path(scratch.name)
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q",
                        "--allow-empty", "-m", "base"], check=True)
        tests = repo / "tests"
        (tests / "scripts").mkdir(parents=True)
        (tests / "scripts/test_changed.py").touch()
        subprocess.run(["git", "-C", str(repo), "add", "tests/scripts/test_changed.py"], check=True)
        subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q",
                        "-m", "changed test"], check=True)
        (tests / "parallel_tests.py").write_text(
            "import sys\nassert sys.argv[1:] == ['test_changed.py']\nprint('1 tests in 1 files, 0 failed')\n"
        )
        (repo / "CLAUDE.md").write_text("Quality check: `exit 91`\n")
        completed = subprocess.run(
            [sys.executable, str(SCRIPT), str(repo), "--targeted",
             "--base", "HEAD^", "--log", str(repo / ".git/targeted.log")],
            capture_output=True, text=True, check=False, timeout=30,
        )
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        self.assertTrue((repo / ".git/targeted.log").is_file(), completed.stdout)
        self.assertFalse((repo / ".git/full-check/receipts.jsonl").exists())
