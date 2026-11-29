"""Checks for lib/ci_run.py: whether a CI run a caller names verifies the reviewed tree. A fake gh is the GitHub."""
import pathlib
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import fake_gh
import toolkit_paths

sys.path.insert(0, str(toolkit_paths.LIB_DIR))
import ci_run


class CiRunTestCase(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.repo = pathlib.Path(scratch.name)
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)
        self.head = fake_gh.commit_in(self.repo)
        self.log = self.repo / "review-gate.log"

    def use_gh(self, **options):
        patcher = fake_gh.patch_path(**options)
        self.addCleanup(patcher.stop)

    def reason(self, text="run 46218310372"):
        return ci_run.unverified_reason(self.repo, text, self.log)


class RunStateTest(CiRunTestCase):
    def test_a_green_run_on_the_head_verifies_the_tree(self):
        self.use_gh(stdout=fake_gh.run_json(head_sha=self.head))
        self.assertEqual(self.reason(), "")

    def test_a_green_run_on_another_sha_is_a_reason(self):
        self.use_gh(stdout=fake_gh.run_json(head_sha="0" * 40))
        self.assertIn("not on HEAD", self.reason())

    def test_a_pending_run_is_a_reason(self):
        self.use_gh(stdout=fake_gh.run_json(status="in_progress", conclusion="", head_sha=self.head))
        self.assertIn("in_progress", self.reason())

    def test_a_red_run_is_a_reason(self):
        self.use_gh(stdout=fake_gh.run_json(conclusion="failure", head_sha=self.head))
        self.assertIn("failure", self.reason())


class UnreadableRunTest(CiRunTestCase):
    def test_each_unreadable_run_is_a_reason_that_says_what_happened(self):
        cases = {
            "non-zero exit": ({"stderr": "not\nlogged in\n", "code": 4}, "exited 4: not logged in"),
            "bad JSON": ({"stdout": "not json"}, "printed no JSON"),
            "not an object": ({"stdout": "[1]"}, "no object"),
            "missing field": ({"stdout": '{"status": "completed"}'}, "no object"),
            "non-string field": ({"stdout": '{"status": 1, "conclusion": "success", "headSha": "a"}'},
                                 "no object"),
        }
        for name, (options, expected) in cases.items():
            with self.subTest(name):
                patcher = fake_gh.patch_path(**options)
                self.addCleanup(patcher.stop)
                self.assertIn(expected, self.reason())
                patcher.stop()

    def test_a_missing_gh_is_a_reason(self):
        patcher = fake_gh.patch_path_without_gh()
        self.addCleanup(patcher.stop)
        self.assertIn("gh could not start", self.reason())

    def test_a_timeout_is_a_reason(self):
        self.use_gh(sleep=5)
        with mock.patch.object(ci_run, "GH_TIMEOUT_SECONDS", 0.3):
            self.assertIn("ran past", self.reason())


class RunIdTest(CiRunTestCase):
    def test_each_id_form_reaches_gh_with_its_id(self):
        texts = ("script-tests run 46218310372 on abc: success", "46218310372",
                 "https://github.com/o/r/actions/runs/46218310372", "  46218310372\n")
        self.use_gh(stdout=fake_gh.run_json(head_sha=self.head))
        for text in texts:
            with self.subTest(text):
                self.assertEqual(ci_run.run_ids(text), ["46218310372"])
                self.assertEqual(self.reason(text), "")

    def test_a_text_with_no_id_or_two_ids_is_a_reason_and_makes_no_gh_call(self):
        patcher = fake_gh.patch_path_without_gh()
        self.addCleanup(patcher.stop)
        cases = {"run-42": "no CI run id", "<run>": "no CI run id",
                 "script-tests on the pushed hash, not yet run": "no CI run id",
                 "run 1 and run 2": "more than one"}
        for text, expected in cases.items():
            with self.subTest(text):
                self.assertIn(expected, self.reason(text))

    def test_the_same_id_twice_is_one_id(self):
        text = "run 46218310372 at https://github.com/o/r/actions/runs/46218310372"
        self.assertEqual(ci_run.run_ids(text), ["46218310372"])


class WorkTreeTest(CiRunTestCase):
    def test_a_dirty_tree_is_a_reason_of_its_own(self):
        self.use_gh(stdout=fake_gh.run_json(head_sha=self.head))
        (self.repo / "seed.txt").write_text("changed\n")
        self.assertIn("work tree differs from HEAD", self.reason())

    def test_a_dirty_notes_path_and_the_log_leave_the_tree_clean(self):
        self.use_gh(stdout=fake_gh.run_json(head_sha=self.head))
        (self.repo / "docs").mkdir()
        (self.repo / "docs" / "plan.md").write_text("notes\n")
        self.log.write_text("log\n")
        self.assertEqual(self.reason(), "")


if __name__ == "__main__":
    unittest.main()
