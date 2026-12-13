"""Resume behaviour of review/review_driver.py: what a --resume keeps, replaces or refuses."""

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from review_driver_test_support import CORE, ReviewDriverHelpers, graded, write_text
from toolkit_paths import LIB_DIR

sys.path.insert(0, str(LIB_DIR))
import full_check_receipt
import worktree_snapshot


class ReviewDriverResumeTest(ReviewDriverHelpers, unittest.TestCase):
    def test_resume_after_the_tree_moved_past_a_credited_run_starts_a_new_review_of_the_moved_tree(self):
        root, repo, env = self.credited_subtract_run()
        os.makedirs(os.path.join(repo, "docs", "changes"))
        write_text(os.path.join(repo, "docs", "changes", "note.md"), "A note.\n")
        noted = self.run_driver(root, repo, env, "--resume")
        self.assertEqual(noted.returncode, 0, noted.stderr)
        self.assertEqual(json.loads(noted.stdout)["credit"], "recorded")
        write_text(os.path.join(repo, "app.py"), "def add(a, b):\n    return a * b\n")

        proc = self.run_driver(root, repo, env, "--resume")

        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("starting a new run", proc.stderr)
        state = self.read_state(root)
        self.assertEqual(state["review_tree"], worktree_snapshot.work_tree_tree(repo))
        self.assertNotEqual(json.loads(proc.stdout)["credit"], "recorded")

    def test_resume_over_a_done_run_with_no_credit_starts_a_new_run_that_takes_the_resume_findings(self):
        root, repo = self.make_repo()
        second = self.commit_file(repo, "second.py", "VALUE = 2\n", "second")
        self.git(repo, "update-ref", "refs/remotes/origin/master", second)
        env = self.scripted_env(root, FAKE_FINDINGS="[]")
        first = json.loads(self.run_driver(root, repo, env).stdout)
        self.assertEqual(first["reason"], "empty_diff")
        self.commit_file(repo, "third.py", "VALUE = 3\n", "third")
        seeded = graded(
            {
                "file": "app.py",
                "line": 1,
                "severity": "fix",
                "title": "Seeded resume finding",
                "detail": "Carried in by the resume.",
            }
        )

        findings_file = os.path.join(root, "resume-findings.json")
        write_text(findings_file, json.dumps({"findings": [seeded]}))

        proc = self.run_driver(root, repo, env, "--resume", "--findings", findings_file)

        self.assertIn("starting a new run", proc.stderr)
        state = self.read_state(root)
        self.assertEqual(state["base_commit"], second)
        self.assertIn("third.py", state["diff"]["files"])
        self.assertNotEqual(json.loads(proc.stdout)["reason"], "empty_diff")
        self.assertIn("Seeded resume finding", [item["title"] for item in state["findings"]])

    def test_ask_pauses_the_driver_and_a_rejected_ask_resumes_to_done(self):
        ask = graded({"file": "app.py", "line": 1, "severity": "ask", "title": "Floats?", "detail": "?"})
        root, repo, env = self.subtract_repo(FAKE_FINDINGS=json.dumps([ask]))

        paused = json.loads(self.run_driver(root, repo, env).stdout)

        self.assertEqual(paused["action"], "ask")
        self.assertEqual(len(paused["asks"]), 1)
        self.assertNotEqual(paused.get("credit"), "recorded")
        ask_id = paused["asks"][0]["id"]
        state_path = os.path.join(root, "state.json")
        subprocess.run(
            [sys.executable, str(CORE), "rule", "--state", state_path, "--id", ask_id, "--ruling", "reject"],
            check=True,
            capture_output=True,
        )

        resumed = json.loads(self.run_driver(root, repo, env, "--resume").stdout)

        self.assertEqual(resumed["action"], "done")
        self.assertEqual([item["id"] for item in resumed["rejected"]], [ask_id])
        with open(state_path, encoding="utf-8") as handle:
            findings = json.load(handle)["findings"]
        self.assertEqual([(item["id"], item["round"]) for item in findings], [(ask_id, 1)])

    def test_rejecting_the_last_ask_runs_the_check_on_resume_not_in_the_rule_call_and_records_credit(self):
        ask = graded({"file": "app.py", "line": 1, "severity": "ask", "title": "Floats?", "detail": "?"})
        root, repo, env = self.subtract_repo(FAKE_FINDINGS=json.dumps([ask]))
        check = self.fake_full_check(root, repo)
        paused = json.loads(self.run_driver(root, repo, env, "--check", check).stdout)
        state_path = os.path.join(root, "state.json")
        subprocess.run(
            [
                sys.executable,
                str(CORE),
                "rule",
                "--state",
                state_path,
                "--id",
                paused["asks"][0]["id"],
                "--ruling",
                "reject",
            ],
            check=True,
            capture_output=True,
        )

        self.assertIsNotNone(full_check_receipt.receipt_problem(repo, accepts_skipped=True))
        resumed = json.loads(self.run_driver(root, repo, env, "--check", check, "--resume").stdout)

        self.assertEqual(resumed["reason"], "all_asks_rejected")
        self.assertEqual(resumed["credit"], "recorded")

    def test_resuming_after_the_last_ask_is_rejected_keeps_the_ruled_run_when_findings_are_passed_again(self):
        ask = graded({"file": "app.py", "line": 1, "severity": "ask", "title": "Floats?", "detail": "?"})
        root, repo, env = self.subtract_repo(FAKE_FINDINGS=json.dumps([ask]))
        check = self.fake_full_check(root, repo)
        findings_file = os.path.join(root, "fix-findings.json")
        write_text(findings_file, json.dumps({"findings": [ask]}))
        paused = json.loads(self.run_driver(root, repo, env, "--check", check, "--findings", findings_file).stdout)
        state_path = os.path.join(root, "state.json")
        subprocess.run(
            [
                sys.executable,
                str(CORE),
                "rule",
                "--state",
                state_path,
                "--id",
                paused["asks"][0]["id"],
                "--ruling",
                "reject",
            ],
            check=True,
            capture_output=True,
        )

        resumed = json.loads(
            self.run_driver(root, repo, env, "--check", check, "--findings", findings_file, "--resume").stdout
        )

        self.assertEqual(resumed["reason"], "all_asks_rejected")
        self.assertEqual(resumed["credit"], "recorded")

    def test_resume_with_findings_over_a_credited_unmoved_done_run_starts_a_new_run_that_takes_them(self):
        root, repo, env = self.credited_subtract_run()
        seeded = graded(
            {
                "file": "app.py",
                "line": 1,
                "severity": "fix",
                "title": "Seeded credited finding",
                "detail": "Carried in by the resume.",
            }
        )
        findings_file = os.path.join(root, "resume-findings.json")
        write_text(findings_file, json.dumps({"findings": [seeded]}))

        proc = self.run_driver(root, repo, env, "--resume", "--findings", findings_file)

        self.assertIn("new findings were given", proc.stderr)
        state = self.read_state(root)
        self.assertIn("Seeded credited finding", [item["title"] for item in state["findings"]])

    def test_resume_with_a_findings_file_holding_nothing_new_continues_a_credited_unmoved_done_run(self):
        root, repo, env = self.credited_subtract_run()
        findings_file = os.path.join(root, "resume-findings.json")
        write_text(findings_file, json.dumps({"findings": []}))

        proc = self.run_driver(root, repo, env, "--resume", "--findings", findings_file)

        self.assertNotIn("starting a new run", proc.stderr)

    def test_resume_over_a_done_run_with_no_credit_and_no_findings_starts_a_new_run_of_the_new_commit(self):
        root, repo = self.make_repo()
        second = self.commit_file(repo, "second.py", "VALUE = 2\n", "second")
        self.git(repo, "update-ref", "refs/remotes/origin/master", second)
        env = self.scripted_env(root, FAKE_FINDINGS="[]")
        first = json.loads(self.run_driver(root, repo, env).stdout)
        self.assertEqual(first["reason"], "empty_diff")
        self.commit_file(repo, "third.py", "VALUE = 3\n", "third")

        proc = self.run_driver(root, repo, env, "--resume")

        self.assertIn("starting a new run", proc.stderr)
        self.assertIn("third.py", self.read_state(root)["diff"]["files"])

    def test_a_second_resume_over_a_finished_all_asks_rejected_run_starts_a_new_run_for_changed_findings(self):
        ask = graded({"file": "app.py", "line": 1, "severity": "ask", "title": "Floats?", "detail": "?"})
        root, repo, env = self.subtract_repo(FAKE_FINDINGS=json.dumps([ask]))
        check = self.fake_full_check(root, repo)
        findings_file = os.path.join(root, "fix-findings.json")
        write_text(findings_file, json.dumps({"findings": [ask]}))
        paused = json.loads(self.run_driver(root, repo, env, "--check", check, "--findings", findings_file).stdout)
        state_path = os.path.join(root, "state.json")
        subprocess.run(
            [
                sys.executable,
                str(CORE),
                "rule",
                "--state",
                state_path,
                "--id",
                paused["asks"][0]["id"],
                "--ruling",
                "reject",
            ],
            check=True,
            capture_output=True,
        )
        first = json.loads(
            self.run_driver(root, repo, env, "--check", check, "--findings", findings_file, "--resume").stdout
        )
        self.assertEqual(first["credit"], "recorded")
        newer = graded({"file": "app.py", "line": 2, "severity": "ask", "title": "Overflow?", "detail": "?"})
        write_text(findings_file, json.dumps({"findings": [newer]}))

        second = self.run_driver(root, repo, env, "--check", check, "--findings", findings_file, "--resume")

        self.assertIn("starting a new run", second.stderr)


if __name__ == "__main__":
    unittest.main()
