"""Checks for lib/ci_run.py: whether a CI run a caller names verifies the reviewed tree. A fake gh is the GitHub."""

import json
import os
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
        fake_gh.patch_path(self, **options)

    def reason(self, text="run 46218310372"):
        return ci_run.run_verdict(self.repo, text, self.log).reason


class RunStateTest(CiRunTestCase):
    def test_a_green_run_on_the_head_verifies_the_tree(self):
        self.use_gh(stdout=fake_gh.run_json(head_sha=self.head))
        self.assertEqual(self.reason(), "")

    def test_a_green_run_on_another_sha_is_a_reason(self):
        self.use_gh(stdout=fake_gh.run_json(head_sha="0" * 40))
        self.assertIn("not on HEAD", self.reason())

    def test_a_pending_run_is_a_reason(self):
        self.use_gh(stdout=fake_gh.run_json(status="in_progress", conclusion="", head_sha=self.head))
        self.assertEqual(self.reason(), "CI run 46218310372 is in_progress, not completed")

    def test_a_completed_run_with_no_conclusion_is_a_reason(self):
        self.use_gh(stdout=fake_gh.run_json(conclusion="", head_sha=self.head))
        self.assertIn("no conclusion", self.reason())

    def test_a_commit_that_lands_during_the_gh_call_is_a_reason(self):
        prefix = (
            f"echo next > '{self.repo}/seed.txt'\n"
            f"GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_SYSTEM=/dev/null "
            f"git -C '{self.repo}' -c user.name=t -c user.email=t@example.com commit -q -a -m next\n"
        )
        self.use_gh(stdout=fake_gh.run_json(head_sha=self.head), body_prefix=prefix)
        self.assertIn("work tree differs", self.reason())
        self.assertNotEqual(ci_run.full_check_receipt.current_head(self.repo), self.head)

    def test_a_folder_outside_git_cannot_read_head(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        outside = pathlib.Path(scratch.name)
        verdict = ci_run.run_verdict(outside, "run 1", outside / "review-gate.log")
        self.assertEqual(verdict.reason, "HEAD cannot be read")

    def test_an_unreadable_work_tree_is_a_reason(self):
        self.use_gh(stdout=fake_gh.run_json(head_sha=self.head))
        with mock.patch.object(ci_run.full_check_receipt, "notes_free_tree", return_value=None):
            self.assertEqual(self.reason(), "the work tree cannot be read")

    def test_a_red_run_is_a_reason(self):
        self.use_gh(stdout=fake_gh.run_json(conclusion="failure", head_sha=self.head))
        self.assertEqual(self.reason(), "CI run 46218310372 concluded failure, not success")


class UnreadableRunTest(CiRunTestCase):
    def test_each_unreadable_run_is_a_reason_that_says_what_happened(self):
        cases = {
            "non-zero exit": ({"stderr": "not\nlogged in\n", "code": 4}, "exited 4: not logged in"),
            "bad JSON": ({"stdout": "not json"}, "printed no JSON"),
            "not an object": ({"stdout": "[1]"}, "no object"),
            "missing field": ({"stdout": '{"status": "completed"}'}, "no object"),
            "non-string field": ({"stdout": '{"status": 1, "conclusion": "success", "headSha": "a"}'}, "no object"),
        }
        for name, (options, expected) in cases.items():
            with self.subTest(name):
                self.use_gh(**options)
                self.assertIn(expected, self.reason())

    def test_a_missing_gh_is_a_reason(self):
        fake_gh.patch_path_without_gh(self)
        self.assertIn("gh could not start", self.reason())

    def test_a_timeout_is_a_reason(self):
        self.use_gh(sleep=5)
        with mock.patch.object(ci_run, "GH_TIMEOUT_SECONDS", 0.3):
            self.assertIn("ran past", self.reason())


class ReadGhJsonTest(CiRunTestCase):
    def read(self, timeout=5):
        return ci_run.read_gh_json(self.repo, ["run", "list", "--branch", "b"], timeout)

    def test_the_parsed_value_comes_back_with_no_reason(self):
        self.use_gh(stdout='[{"a": 1}]')
        self.assertEqual(self.read(), ([{"a": 1}], ""))

    def test_each_failure_is_a_reason_named_for_the_command_up_to_its_first_option(self):
        cases = {
            "non-zero exit": ({"stderr": "boom", "code": 2}, "gh run list exited 2: boom"),
            "bad JSON": ({"stdout": "no"}, "gh run list printed no JSON"),
            "past the limit": ({"sleep": 5}, "gh run list ran past 0.3 seconds"),
        }
        for name, (options, expected) in cases.items():
            with self.subTest(name):
                self.use_gh(**options)
                value, why = self.read(timeout=0.3)
                self.assertIsNone(value)
                self.assertIn(expected, why)

    def test_a_missing_gh_gives_a_reason_and_no_value(self):
        fake_gh.patch_path_without_gh(self)
        value, why = self.read()
        self.assertIsNone(value)
        self.assertIn("gh could not start", why)


class RunIdTest(CiRunTestCase):
    def test_each_id_form_reaches_gh_with_its_id(self):
        texts = (
            "script-tests run 46218310372 on abc: success",
            "46218310372",
            "https://github.com/o/r/actions/runs/46218310372",
            "  46218310372\n",
        )
        args_file = self.repo.parent / f"{self.repo.name}-gh-args"
        self.use_gh(stdout=fake_gh.run_json(head_sha=self.head), args_file=args_file)
        for text in texts:
            with self.subTest(text):
                args_file.unlink(missing_ok=True)
                self.assertEqual(ci_run.run_ids(text), ["46218310372"])
                self.assertEqual(self.reason(text), "")
                self.assertEqual(
                    args_file.read_text().split(), ["run", "view", "46218310372", "--json", "status,conclusion,headSha"]
                )
        args_file.unlink(missing_ok=True)

    def test_a_text_with_no_id_or_two_ids_is_a_reason_and_makes_no_gh_call(self):
        fake_gh.patch_path_without_gh(self)
        cases = {
            "run-42": "no CI run id",
            "<run>": "no CI run id",
            "script-tests on the pushed hash, not yet run": "no CI run id",
            "run 2b911de22": "no CI run id",
            "run 2026-11-28": "no CI run id",
            "²": "no CI run id",
            "run 1 and run 2": "more than one",
        }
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


class HeadRunTest(CiRunTestCase):
    def use_runs(self, runs):
        """A gh that lists `runs` for `run list` and shows the green run of the HEAD commit for `run view`."""
        view = fake_gh.run_json(head_sha=self.head)
        prefix = f"if [ \"$2\" = view ]; then printf '%s' '{view}'; exit 0; fi\n"
        self.use_gh(stdout=json.dumps(runs), body_prefix=prefix)

    def run_entry(self, run_id, event="push", conclusion="success"):
        return {
            "databaseId": run_id,
            "headSha": self.head,
            "event": event,
            "status": "completed",
            "conclusion": conclusion,
        }

    def reason(self):
        return ci_run.head_run_reason(self.repo, "script-tests.yml")

    def test_the_newest_green_push_run_verifies_the_tree(self):
        self.use_runs([self.run_entry(7), self.run_entry(9)])
        self.assertEqual(self.reason(), "")

    def test_a_newer_failed_run_is_not_skipped_for_an_older_green_one(self):
        self.use_runs([self.run_entry(7), self.run_entry(9, conclusion="failure")])
        self.assertIn("CI run 9 concluded failure", self.reason())

    def test_a_newest_run_still_in_progress_is_a_reason(self):
        running = {**self.run_entry(9), "status": "in_progress", "conclusion": ""}
        self.use_runs([self.run_entry(7), running])
        self.assertIn("is in_progress, not completed", self.reason())

    def test_a_run_on_another_sha_is_a_reason(self):
        self.use_runs([{**self.run_entry(9), "headSha": "0" * 40}])
        self.assertIn("no push/workflow_dispatch", self.reason())

    def test_a_dirty_tree_under_a_green_head_run_is_a_reason(self):
        self.use_runs([self.run_entry(9)])
        (self.repo / "seed.txt").write_text("changed\n")
        self.assertIn("work tree differs from HEAD", self.reason())

    def commit_a_note(self):
        (self.repo / "docs").mkdir()
        (self.repo / "docs" / "note.md").write_text("note\n")
        subprocess.run(["git", "-C", str(self.repo), "add", "docs/note.md"], check=True)
        subprocess.run(
            ["git", "-C", str(self.repo), "commit", "-q", "-m", "notes only"],
            check=True,
            env={**os.environ, **fake_gh.GIT_ENV},
        )

    def test_a_newer_failed_run_refuses_a_head_that_differs_only_in_notes_from_its_commit(self):
        self.use_runs([self.run_entry(7), self.run_entry(9, conclusion="failure")])
        self.commit_a_note()
        self.assertIn("CI run 9 concluded failure", self.reason())

    def test_a_green_run_covers_a_head_that_differs_only_in_notes_from_its_commit(self):
        self.use_runs([self.run_entry(9)])
        self.commit_a_note()
        self.assertEqual(self.reason(), "")

    def test_a_green_run_does_not_cover_a_later_code_commit(self):
        self.use_runs([self.run_entry(9)])
        (self.repo / "seed.txt").write_text("changed\n")
        subprocess.run(
            ["git", "-C", str(self.repo), "commit", "-q", "-a", "-m", "code change"],
            check=True,
            env={**os.environ, **fake_gh.GIT_ENV},
        )
        self.assertIn("no push/workflow_dispatch", self.reason())

    def test_a_green_pull_request_run_alone_is_a_reason(self):
        self.use_runs([self.run_entry(7, event="pull_request")])
        self.assertIn("no push/workflow_dispatch", self.reason())


class HeadTreeRunsTest(CiRunTestCase):
    def use_runs(self, *entries):
        self.use_gh(stdout=json.dumps(list(entries)))

    def green(self, run_id=987654, workflow="script-tests"):
        return fake_gh.run_list_entry(run_id, workflow=workflow, sha=self.head)

    def test_a_green_run_on_the_head_passes_with_its_run_id(self):
        self.use_runs(self.green())
        state = ci_run.head_tree_run_state(self.repo)
        self.assertTrue(state["passed"])
        self.assertEqual(state["runId"], "987654")
        self.assertEqual(ci_run.head_tree_runs_reason(self.repo), "")

    def test_a_green_run_still_covers_a_notes_only_commit_on_top(self):
        self.use_runs(self.green())
        (self.repo / "docs").mkdir()
        (self.repo / "docs" / "note.md").write_text("note\n")
        subprocess.run(["git", "-C", str(self.repo), "add", "docs/note.md"], check=True)
        subprocess.run(
            ["git", "-C", str(self.repo), "commit", "-q", "-m", "notes only"],
            check=True,
            env={**os.environ, **fake_gh.GIT_ENV},
        )
        self.assertEqual(ci_run.head_tree_runs_reason(self.repo), "")

    def test_a_failed_workflow_beside_a_green_one_is_a_reason(self):
        self.use_runs(
            self.green(1001, "lint"),
            fake_gh.run_list_entry(1002, workflow="script-tests", conclusion="failure", sha=self.head),
        )
        self.assertIn("GitHub run 1002 is failure", ci_run.head_tree_runs_reason(self.repo))

    def test_a_run_still_going_is_a_reason(self):
        self.use_runs(fake_gh.run_list_entry(111222, status="in_progress", conclusion="", sha=self.head))
        self.assertIn("GitHub run 111222 is in_progress", ci_run.head_tree_runs_reason(self.repo))

    def test_no_run_is_a_reason_and_no_state(self):
        self.use_runs()
        self.assertIsNone(ci_run.head_tree_run_state(self.repo))
        self.assertNotEqual(ci_run.head_tree_runs_reason(self.repo), "")


if __name__ == "__main__":
    unittest.main()
