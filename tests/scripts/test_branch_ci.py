"""Checks for lib/branch_ci.py: the CI lines of the checked-out branch and the default branch. A fake gh is GitHub."""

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
import branch_ci

ENTRY = fake_gh.run_list_entry
GITHUB_URL = "https://github.com/o/r.git"
RUN_LIST_ARGUMENTS = "run list --branch {} --limit 20 --json databaseId,workflowName,status,conclusion,headSha"


class BranchCiTestCase(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.repo = pathlib.Path(scratch.name)
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)
        fake_gh.commit_in(self.repo)
        self.git("checkout", "-q", "-b", "feature")
        self.git("update-ref", "refs/remotes/origin/master", "HEAD")
        self.git("symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/master")
        self.git("config", "remote.origin.url", GITHUB_URL)

    def git(self, *arguments):
        environment = {**os.environ, **fake_gh.GIT_ENV}
        subprocess.run(["git", "-C", str(self.repo), *arguments], check=True, env=environment, capture_output=True)

    def lines(self, answers, **options):
        """The report lines with a fake gh that answers by branch; sets `self.calls` to the recorded gh calls."""
        folder = fake_gh.patch_path_by_branch(self, answers, **options)
        found = branch_ci.ci_state_lines(str(self.repo))
        calls_file = folder / "calls.log"
        self.calls = calls_file.read_text().splitlines() if calls_file.exists() else []
        self.folder = folder
        return found


class RunLinesTest(BranchCiTestCase):
    def test_a_failed_run_on_the_branch_is_named_with_hash_id_workflow_and_conclusion(self):
        failed = ENTRY(46166654924, conclusion="failure", sha="675b9534d1111")

        found = self.lines({"feature": [failed], "master": [ENTRY(5, sha="aaaaaaaaa9999")]})

        self.assertEqual(
            found,
            [
                "CI is red on feature: script-tests run 46166654924 on 675b9534d concluded failure.",
                "CI on master: script-tests run 5 on aaaaaaaaa concluded success.",
            ],
        )

    def test_a_failed_run_on_master_is_named_when_another_branch_is_checked_out(self):
        found = self.lines({"feature": [ENTRY(7)], "master": [ENTRY(6, conclusion="failure")]})

        self.assertEqual(found[1], "CI is red on master: script-tests run 6 on abc123def concluded failure.")
        self.assertEqual(self.calls, [RUN_LIST_ARGUMENTS.format("feature"), RUN_LIST_ARGUMENTS.format("master")])

    def test_a_branch_that_is_the_default_is_read_once(self):
        self.git("checkout", "-q", "-B", "master")

        found = self.lines({"master": [ENTRY(6)]})

        self.assertEqual(found, ["CI on master: script-tests run 6 on abc123def concluded success."])
        self.assertEqual(self.calls, [RUN_LIST_ARGUMENTS.format("master")])

    def test_runs_without_a_verdict_name_the_last_run_with_a_verdict(self):
        running = ENTRY(5, status="in_progress", conclusion="", sha="abc123def0000")
        queued = ENTRY(5, status="queued", conclusion="")
        cancelled = ENTRY(5, conclusion="cancelled")
        red = ENTRY(4, conclusion="failure", sha="123abc4560000")
        green = ENTRY(4)
        cases = {
            "in progress over a failed run": (
                [running, red],
                "CI on feature: script-tests run 5 on abc123def is in_progress; the last run with a verdict, 4 on "
                "123abc456, concluded failure, so feature is red.",
            ),
            "in progress over a green run": (
                [running, green],
                "CI on feature: script-tests run 5 on abc123def is in_progress; the last run with a verdict, 4 on "
                "abc123def, concluded success.",
            ),
            "queued with no verdict behind it": (
                [queued],
                "CI on feature: script-tests run 5 on abc123def is queued; no run of this workflow among the "
                "last 20 runs of the branch has a verdict.",
            ),
            "cancelled over a failed run": (
                [cancelled, red],
                "CI on feature: script-tests run 5 on abc123def concluded cancelled; the last run with a verdict, 4 on "
                "123abc456, concluded failure, so feature is red.",
            ),
            "neutral then stale with no verdict behind it": (
                [ENTRY(5, conclusion="neutral"), ENTRY(4, conclusion="stale")],
                "CI on feature: script-tests run 5 on abc123def concluded neutral; no run of this workflow among "
                "the last 20 runs of the branch has a verdict.",
            ),
        }
        for name, (runs, expected) in cases.items():
            with self.subTest(name):
                found = self.lines({"feature": runs, "master": []})

                self.assertEqual(found, [expected])

    def test_a_skipped_run_is_ignored(self):
        skipped = ENTRY(9, conclusion="skipped")

        with_older_run = self.lines({"feature": [skipped, ENTRY(8)]})
        only_skipped = self.lines({"feature": [skipped]})

        self.assertEqual(with_older_run, ["CI on feature: script-tests run 8 on abc123def concluded success."])
        self.assertEqual(only_skipped, [])

    def test_each_workflow_gets_a_line_and_a_comment_workflow_does_not_hide_script_tests(self):
        runs = [
            ENTRY(9, workflow="comment"),
            ENTRY(8, conclusion="failure"),
            ENTRY(7, workflow="comment"),
            ENTRY(6, workflow=""),
        ]

        found = self.lines({"feature": runs, "master": []})

        self.assertEqual(
            found,
            [
                "CI on feature: comment run 9 on abc123def concluded success.",
                "CI is red on feature: script-tests run 8 on abc123def concluded failure.",
                f"CI on feature: {branch_ci.UNNAMED_WORKFLOW} run 6 on abc123def concluded success.",
            ],
        )

    def test_no_runs_give_no_line(self):
        found = self.lines({"feature": [], "master": []})

        self.assertEqual(found, [])

    def test_origin_main_is_the_default_when_origin_head_and_master_are_missing(self):
        self.git("symbolic-ref", "--delete", "refs/remotes/origin/HEAD")
        self.git("update-ref", "-d", "refs/remotes/origin/master")
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")

        found = self.lines({"feature": [], "main": [ENTRY(3, conclusion="failure")]})

        self.assertEqual(found, ["CI is red on main: script-tests run 3 on abc123def concluded failure."])

    def give_the_test_process_input_on_stdin(self):
        """Put a pipe that holds `leak` on fd 0 until cleanup, so a gh that inherits stdin reads it."""
        read_end, write_end = os.pipe()
        os.write(write_end, b"leak\n")
        os.close(write_end)
        self.addCleanup(os.close, read_end)
        saved = os.dup(0)
        self.addCleanup(os.close, saved)
        self.addCleanup(os.dup2, saved, 0)
        os.dup2(read_end, 0)

    def test_gh_is_asked_for_nothing_but_the_run_list_and_stays_quiet(self):
        self.give_the_test_process_input_on_stdin()
        self.lines({"feature": [ENTRY(1)]})

        self.assertEqual(self.calls[0], RUN_LIST_ARGUMENTS.format("feature"))
        self.assertEqual((self.folder / "env.log").read_text().split(), ["1", "1", "1", "1"])
        self.assertEqual((self.folder / "stdin.log").read_text(), "")

    def test_a_network_origin_in_any_url_form_starts_gh(self):
        for url in (
            "https://github.com/o/r.git",
            "ssh://git@github.com/o/r.git",
            "git://example.com/r.git",
            "git@github.com:o/r.git",
            "github.example.com:o/r.git",
        ):
            with self.subTest(url):
                self.git("config", "remote.origin.url", url)
                self.lines({"feature": [ENTRY(1)]})
                self.assertEqual(self.calls[0], RUN_LIST_ARGUMENTS.format("feature"))

    def test_a_detached_head_reads_only_the_default_branch(self):
        self.git("checkout", "-q", "--detach")

        found = self.lines({"feature": [ENTRY(1, conclusion="failure")], "master": [ENTRY(2)]})

        self.assertEqual(found, ["CI on master: script-tests run 2 on abc123def concluded success."])
        self.assertEqual(self.calls, [RUN_LIST_ARGUMENTS.format("master")])


class NoLineTest(BranchCiTestCase):
    def test_a_local_origin_starts_no_gh(self):
        for url in ("/srv/origin.git", "file:///srv/origin.git", "./origin.git", "../origin.git", "origin.git", ""):
            with self.subTest(url):
                self.git("config", "remote.origin.url", url)
                found = self.lines({"feature": [ENTRY(1, conclusion="failure")]})

                self.assertEqual(found, [])
                self.assertEqual(self.calls, [])

    def test_no_origin_starts_no_gh(self):
        self.git("config", "--unset", "remote.origin.url")

        found = self.lines({"feature": [ENTRY(1, conclusion="failure")]})

        self.assertEqual(found, [])
        self.assertEqual(self.calls, [])

    def test_a_missing_gh_gives_no_line(self):
        fake_gh.patch_path_without_gh(self)

        found = branch_ci.ci_state_lines(str(self.repo))

        self.assertEqual(found, [])


class NotReadTest(BranchCiTestCase):
    def test_a_gh_that_fails_gives_one_line_and_one_call(self):
        cases = {
            "non-zero exit": (
                {"feature": "", "master": []},
                {"code": 4, "stderr": "not logged in"},
                "CI state not read: gh run list exited 4: not logged in.",
            ),
            "no JSON": ({"feature": "not json"}, {}, "printed no JSON"),
            "an object": ({"feature": "{}"}, {}, "printed no list of runs"),
            "a run that is no object": ({"feature": "[1]"}, {}, "printed no list of runs"),
            "a missing field": ({"feature": '[{"databaseId": 1}]'}, {}, "printed no list of runs"),
            "a text run id": (
                {
                    "feature": '[{"databaseId": "1", "workflowName": "w", "status": "completed", '
                    '"conclusion": "success", "headSha": "a"}]'
                },
                {},
                "printed no list",
            ),
        }
        for name, (answers, options, expected) in cases.items():
            with self.subTest(name):
                found = self.lines(answers, **options)
                self.assertEqual(len(found), 1, found)
                self.assertTrue(found[0].startswith("CI state not read: "), found)
                self.assertIn(expected, found[0])
                self.assertEqual(len(self.calls), 1)

    def test_a_failure_on_the_second_branch_keeps_the_first_branch_lines(self):
        folder = fake_gh.patch_path_by_branch(self, {"feature": [ENTRY(1)], "master": "not json"})

        found = branch_ci.ci_state_lines(str(self.repo))

        self.assertEqual(found[0], "CI on feature: script-tests run 1 on abc123def concluded success.")
        self.assertIn("CI state not read: ", found[1])
        recorded_calls = (folder / "calls.log").read_text().splitlines()
        self.assertEqual(len(recorded_calls), 2)

    def test_a_gh_past_the_limit_gives_one_line_and_one_call(self):
        with mock.patch.object(branch_ci, "GH_TOTAL_SECONDS", 0.3):
            found = self.lines({"feature": []}, sleep=5)

        self.assertEqual(len(found), 1)
        self.assertRegex(found[0], r"ran past \d(\.\d)? seconds")
        self.assertEqual(len(self.calls), 1)

    def test_one_limit_covers_every_gh_call_of_a_run(self):
        with mock.patch.object(branch_ci, "GH_TOTAL_SECONDS", 3.0):
            found = self.lines({"feature": [ENTRY(1)], "master": [ENTRY(2)]}, sleep=2.0)

        self.assertEqual(found[0], "CI on feature: script-tests run 1 on abc123def concluded success.")
        self.assertRegex(found[1], r"^CI state not read: .*ran past")
        self.assertEqual(len(found), 2)
        self.assertEqual(len(self.calls), 2)

    def test_a_git_failure_on_the_default_branch_gives_one_line_and_no_gh_call(self):
        error = branch_ci.BranchReadError("git symbolic-ref failed")
        with mock.patch.object(branch_ci.script_utils, "remote_default_branch", side_effect=error):
            found = self.lines({"feature": [ENTRY(1)]})

        self.assertEqual(found, ["CI state not read: git symbolic-ref failed."])
        self.assertEqual(self.calls, [])


if __name__ == "__main__":
    unittest.main()
