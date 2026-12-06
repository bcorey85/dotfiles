"""One criteria grammar for plan_check and verify-prep, and the review-neutral folder of the tree fingerprint."""
import json
import os
import pathlib
import stat
import subprocess
import sys
import tempfile
import time
import unittest
import unittest.mock

import receipt_repo
import toolkit_paths

sys.path.insert(0, str(toolkit_paths.LIB_DIR))
sys.path.insert(0, str(toolkit_paths.REVIEW_DIR))
import full_check_receipt
import plan_format
import script_utils
import verify_common

PLAN_CHECK = toolkit_paths.CODE_DIR / "plan_check.py"
VERIFY_PREP = toolkit_paths.REVIEW_DIR / "verify-prep"
SPEC = ("## Phase Status\n\n- [ ] Phase 1: First (risk: low)\n\n## Phase 1: First\n\nx\n\n"
        "## Acceptance Criteria\n\nSee the criteria file.\n")
NUMBERED = "1. **AC1** — the first thing.\n2. **AC2** — the second thing.\n"
BULLETED = "- **AC1** — the first thing.\n- **AC2** — the second thing.\n"
SUFFIXED = "- **AC12** — base.\n- **AC12a** — first part.\n- **AC7b** — other.\n"
UNBOLDED = "1. AC1 — the first thing.\n"


def git(top, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args], cwd=top, check=True,
                   capture_output=True)


class CriteriaGrammarTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = pathlib.Path(folder.name)
        (self.folder / "spec.md").write_text(SPEC)

    def final_check(self, criteria_text):
        (self.folder / plan_format.CRITERIA_FILE_NAME).write_text(criteria_text)
        return subprocess.run([sys.executable, str(PLAN_CHECK), "check", "--final", str(self.folder / "spec.md")],
                              capture_output=True, text=True, check=False)

    def test_plan_check_final_refuses_a_numbered_list_verify_prep_refuses(self):
        done = self.final_check(NUMBERED)

        self.assertEqual(done.returncode, 1)
        self.assertIn("acceptance-criteria.md:1:", done.stdout + done.stderr)
        with self.assertRaises(verify_common.VerifyError):
            verify_common.parse_criteria_file(NUMBERED)

    def test_plan_check_final_refuses_a_list_that_holds_no_id(self):
        done = self.final_check(UNBOLDED)

        self.assertEqual(done.returncode, 1)
        self.assertIn("holds no", done.stdout + done.stderr)

    def test_plan_check_final_passes_a_bulleted_list(self):
        done = self.final_check(BULLETED)

        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIsNone(plan_format.criteria_file_failure(BULLETED))
        entries, manual = verify_common.parse_criteria_file(BULLETED)
        self.assertEqual([entry["id"] for entry in entries], ["AC1", "AC2"])
        self.assertEqual(manual, [])

    def test_a_letter_suffixed_id_passes_plan_check_and_verify_prep(self):
        done = self.final_check(SUFFIXED)

        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        entries, _manual = verify_common.parse_criteria_file(SUFFIXED)
        ids = [entry["id"] for entry in entries]
        self.assertEqual(ids, ["AC12", "AC12a", "AC7b"])
        self.assertEqual(sorted(ids, key=plan_format.criterion_id_order), ["AC7b", "AC12", "AC12a"])
        self.assertEqual(plan_format.criterion_ids_in("covers AC12a and ticket AC4"), ["AC12a"])
        self.assertEqual(plan_format.criteria_by_id(SUFFIXED)["AC12a"], "first part.")


class ReviewNeutralFolderTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.repo = pathlib.Path(folder.name)
        git(self.repo, "init", "-q")
        (self.repo / "docs" / "changes").mkdir(parents=True)
        (self.repo / "docs" / "other").mkdir()
        (self.repo / "code.py").write_text("x = 1\n")
        (self.repo / "docs" / "changes" / "note.md").write_text("one\n")
        (self.repo / "docs" / "other" / "guide.md").write_text("one\n")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-q", "-m", "base")
        self.base = subprocess.run(["git", "rev-parse", "HEAD"], cwd=self.repo, capture_output=True, text=True,
                                   check=True).stdout.strip()

    def fingerprint(self):
        return verify_common.tree_fingerprint(self.repo, self.base)

    def test_a_commit_that_changes_only_a_change_note_keeps_the_fingerprint(self):
        before = self.fingerprint()
        (self.repo / "docs" / "changes" / "note.md").write_text("two\n")
        (self.repo / "docs" / "changes" / "new-note.md").write_text("new\n")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-q", "-m", "notes")

        self.assertEqual(self.fingerprint(), before)

    def test_a_code_change_changes_the_fingerprint(self):
        before = self.fingerprint()
        (self.repo / "code.py").write_text("x = 2\n")

        self.assertNotEqual(self.fingerprint(), before)

    def test_a_note_outside_the_neutral_folder_changes_the_fingerprint(self):
        before = self.fingerprint()
        (self.repo / "docs" / "other" / "guide.md").write_text("two\n")

        self.assertNotEqual(self.fingerprint(), before)


class VerifyPrepFullCheckAndHelpTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tmp = pathlib.Path(folder.name)
        self.repo = self.tmp / "repo"
        self.repo.mkdir()
        git(self.repo, "init", "-q", "-b", "main")
        (self.repo / "app.py").write_text("x = 1\n")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-q", "-m", "base")
        git(self.repo, "checkout", "-q", "-b", "feature")
        (self.repo / "app.py").write_text("x = 2\n")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-q", "-m", "change")
        self.ticket = self.tmp / "00-ticket.md"
        self.ticket.write_text("# Ticket\n\n## Acceptance Criteria\n\n- Works\n")
        self.state_dir = self.tmp / "state"
        self.bin_dir = self.tmp / "bin"
        self.bin_dir.mkdir()

    def write_stub(self, name, body):
        script = self.bin_dir / name
        script.write_text("#!/bin/sh\n" + body)
        script.chmod(script.stat().st_mode | stat.S_IEXEC)
        return script

    def run_prep(self, *args, with_bin=False):
        env = {**os.environ, "VERIFY_STATE_DIR": str(self.state_dir)}
        if with_bin:
            env["PATH"] = f"{self.bin_dir}:{os.environ.get('PATH', '')}"
        else:
            env["PATH"] = str(self.bin_dir)
            for tool in ("git", "bash", "sh"):
                resolved = subprocess.run(["which", tool], capture_output=True, text=True, check=True).stdout.strip()
                target = self.bin_dir / tool
                if not target.exists():
                    target.symlink_to(resolved)
        return subprocess.run(
            [sys.executable, str(VERIFY_PREP), *args],
            cwd=self.repo, capture_output=True, text=True, env=env,
        )

    def test_verify_prep_help_prints_usage_and_exits_zero(self):
        done = self.run_prep("--help", with_bin=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("verify-prep", done.stdout)

    def test_read_ledger_stops_immediately_on_no_cache_meta(self):
        self.write_stub("ledger", 'echo "open_ready: the cache file has no cache_meta" >&2\nexit 75\n')
        env_patch = unittest.mock.patch.dict(os.environ, {"PATH": str(self.bin_dir)})
        started = time.monotonic()
        with env_patch, self.assertRaises(script_utils.LedgerBusyError) as raised:
            script_utils.read_ledger(["yield", "--review-trees"], wait_seconds=90)
        elapsed = time.monotonic() - started
        self.assertLess(elapsed, 2.0)
        self.assertIn("0 s of pauses", str(raised.exception))

    def test_verify_prep_payload_uses_passed_local_receipt(self):
        before = self.run_prep("--base", "main", "--ticket-file", str(self.ticket))
        self.assertEqual(before.returncode, 0, before.stderr)
        self.assertIn("FULL CHECK: no valid receipt", before.stdout)
        self.assertNotIn("  full check:", before.stdout)

        run_id = full_check_receipt.write_started_row(self.repo, "pytest", "pytest", source="repo")
        tree = full_check_receipt.current_tree(self.repo)
        full_check_receipt.write_finished_row(self.repo, run_id, "passed", 0, False, False, True, tree, "")
        after = self.run_prep("--base", "main", "--ticket-file", str(self.ticket))
        self.assertEqual(after.returncode, 0, after.stderr)
        self.assertIn("FULL CHECK: valid for this tree", after.stdout)
        self.assertIn("  full check: passed receipt valid for this tree", after.stdout)
        self.assertIn("take this receipt as the result of any listed check that is the repo's full suite", after.stdout)

    def test_verify_prep_uses_stubbed_gh_run_for_full_check(self):
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=self.repo, capture_output=True, text=True,
                              check=True).stdout.strip()
        passed_runs = [{"databaseId": 987654, "status": "completed", "conclusion": "success",
                        "headSha": head, "name": "script-tests"}]
        self.write_stub("gh", f"printf '%s\\n' '{json.dumps(passed_runs)}'\n")
        passed = self.run_prep("--base", "main", "--ticket-file", str(self.ticket), with_bin=True)
        self.assertEqual(passed.returncode, 0, passed.stderr)
        self.assertIn("FULL CHECK: valid for this tree (GitHub run 987654 passed", passed.stdout)
        self.assertIn("  full check: GitHub run 987654 passed for this tree", passed.stdout)

        (self.repo / "docs").mkdir()
        (self.repo / "docs" / "note.md").write_text("note\n")
        git(self.repo, "add", "docs/note.md")
        git(self.repo, "commit", "-q", "-m", "notes only")
        notes_only = self.run_prep("--base", "main", "--ticket-file", str(self.ticket), with_bin=True)
        self.assertEqual(notes_only.returncode, 0, notes_only.stderr)
        self.assertIn("FULL CHECK: valid for this tree (GitHub run 987654 passed", notes_only.stdout)

        running_runs = [{"databaseId": 111222, "status": "in_progress", "conclusion": "",
                         "headSha": head, "name": "script-tests"}]
        self.write_stub("gh", f"printf '%s\\n' '{json.dumps(running_runs)}'\n")
        running = self.run_prep("--base", "main", "--ticket-file", str(self.ticket), with_bin=True)
        self.assertEqual(running.returncode, 0, running.stderr)
        self.assertIn("FULL CHECK: GitHub run 111222 not passed", running.stdout)
        self.assertIn("  full check: GitHub run 111222 is in_progress; the suite criterion is not done.",
                      running.stdout)

        self.write_stub("gh", "printf '[]\\n'\n")
        empty = self.run_prep("--base", "main", "--ticket-file", str(self.ticket), with_bin=True)
        self.assertEqual(empty.returncode, 0, empty.stderr)
        self.assertIn("FULL CHECK: no valid receipt", empty.stdout)
        self.assertNotIn("  full check:", empty.stdout)

    def test_verify_prep_github_full_check_fails_when_another_workflow_failed(self):
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=self.repo, capture_output=True, text=True,
                              check=True).stdout.strip()
        mixed_runs = [
            {"databaseId": 1001, "status": "completed", "conclusion": "success",
             "headSha": head, "name": "lint", "workflowName": "lint"},
            {"databaseId": 1002, "status": "completed", "conclusion": "failure",
             "headSha": head, "name": "script-tests", "workflowName": "script-tests"},
        ]
        self.write_stub("gh", f"printf '%s\\n' '{json.dumps(mixed_runs)}'\n")
        result = self.run_prep("--base", "main", "--ticket-file", str(self.ticket), with_bin=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("FULL CHECK: GitHub run 1002 not passed", result.stdout)
        self.assertIn("  full check: GitHub run 1002 is failure; the suite criterion is not done.", result.stdout)

    def test_verify_prep_not_run_ci_receipt_checks_github(self):
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=self.repo, capture_output=True, text=True,
                              check=True).stdout.strip()
        receipt_repo.plant_receipt(self.repo, result="not run (CI)")
        failed_runs = [{"databaseId": 2002, "status": "completed", "conclusion": "failure",
                        "headSha": head, "name": "script-tests", "workflowName": "script-tests"}]
        self.write_stub("gh", f"printf '%s\\n' '{json.dumps(failed_runs)}'\n")
        result = self.run_prep("--base", "main", "--ticket-file", str(self.ticket), with_bin=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("FULL CHECK: GitHub run 2002 not passed", result.stdout)


if __name__ == "__main__":
    unittest.main()
