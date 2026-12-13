"""Tests for lib/github_run.py: the push of the lane branch and the wait for a green script-tests run."""

import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest
import unittest.mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from gh_stub import FAILED, GIT_ENV, GREEN, PENDING, GhStub, listing, run_entry
from toolkit_paths import LIB_DIR

if str(LIB_DIR) not in sys.path:
    sys.path.insert(0, str(LIB_DIR))
import github_run


class FakeClock:
    """Time that moves only when the code under test sleeps."""

    def __init__(self):
        self.elapsed = 0.0
        self.sleeps = []

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.elapsed += seconds

    def now(self):
        return self.elapsed

    def clock(self):
        return github_run.Clock(sleep=self.sleep, now=self.now)


class GithubRunTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp = pathlib.Path(temp.name)
        self.gh = GhStub(self.tmp / "gh")
        environment = {**GIT_ENV, **self.gh.environment()}
        patcher = unittest.mock.patch.dict(os.environ, environment)
        patcher.start()
        self.addCleanup(patcher.stop)
        os.environ.pop(github_run.TIMEOUT_VARIABLE, None)
        self.remote = self.tmp / "origin.git"
        self.git(self.tmp, "init", "-q", "--bare", "-b", "master", str(self.remote))
        self.lane = self.tmp / "lane"
        self.git(self.tmp, "clone", "-q", str(self.remote), str(self.lane))
        (self.lane / "a.txt").write_text("a\n")
        self.git(self.lane, "add", "a.txt")
        self.git(self.lane, "commit", "-qm", "one")
        self.git(self.lane, "push", "-q", "origin", "HEAD:master")
        self.git(self.lane, "checkout", "-q", "-b", "lane")
        (self.lane / "b.txt").write_text("b\n")
        self.git(self.lane, "add", "b.txt")
        self.git(self.lane, "commit", "-qm", "two")
        self.sha = self.git(self.lane, "rev-parse", "HEAD")
        self.fake = FakeClock()

    def git(self, folder, *arguments):
        finished = subprocess.run(["git", "-C", str(folder), *arguments], capture_output=True, text=True)
        self.assertEqual(finished.returncode, 0, finished.stderr)
        return finished.stdout.strip()

    def require(self, branch="lane", base="master"):
        return github_run.require_green_run(str(self.lane), "origin", branch, self.sha, base, self.fake.clock())

    def assert_stops(self, *words, to_user=False):
        with self.assertRaises(github_run.GithubRunError) as raised:
            self.require()
        for word in words:
            self.assertIn(word, str(raised.exception))
        self.assertEqual(raised.exception.to_user, to_user)

    def test_green_run_returns_the_phrase_and_pushes_the_lane_branch_first(self):
        self.gh.set_state(list=[listing(run_entry(5, GREEN))])
        self.assertEqual(self.require(), f"script-tests.yml green on {self.sha[:7]}")
        self.assertEqual(self.git(self.remote, "rev-parse", "lane"), self.sha)
        self.assertEqual(self.fake.sleeps, [])
        remote_url = self.git(self.lane, "remote", "get-url", "origin")
        fields = "databaseId,headSha,event,status,conclusion,url,attempt"
        self.assertEqual(
            self.gh.calls(),
            [f"run list --repo {remote_url} --workflow script-tests.yml --commit {self.sha} --json {fields}"],
        )
        self.assertEqual(self.gh.working_folders(), [os.path.realpath(self.lane)])

    def test_both_gh_calls_carry_the_repo_of_the_pushed_remote(self):
        remote_url = self.git(self.lane, "remote", "get-url", "origin")
        self.gh.set_state(list=[listing()], after_dispatch=[listing(run_entry(7, GREEN))])
        self.require()
        listed = [call for call in self.gh.calls() if call.startswith("run list")]
        dispatched = [call for call in self.gh.calls() if call.startswith("workflow run")]
        self.assertTrue(listed)
        for call in listed:
            with self.subTest(call=call):
                self.assertIn(f"--repo {remote_url}", call)
        self.assertEqual(dispatched, [f"workflow run script-tests.yml --repo {remote_url} --ref lane"])

    def test_failed_and_cancelled_runs_name_the_conclusion_and_the_url(self):
        conclusions = ("failure", "cancelled", "skipped", "neutral", "timed_out", "action_required")
        for word in conclusions:
            with self.subTest(word=word):
                outcome = {"status": "completed", "conclusion": word}
                self.gh.set_state(list=[listing(run_entry(5, outcome))])
                self.assert_stops(word, "https://example.invalid/runs/5")

    def test_a_completed_run_with_no_conclusion_says_so(self):
        self.gh.set_state(list=[listing(run_entry(5, {"status": "completed", "conclusion": None}))])
        self.assert_stops("ended with no conclusion", "https://example.invalid/runs/5")

    def rerun_calls(self):
        return [call for call in self.gh.calls() if call.startswith("run rerun")]

    def test_a_failed_run_on_the_first_read_gets_its_failed_jobs_rerun_once(self):
        remote_url = self.git(self.lane, "remote", "get-url", "origin")
        self.gh.set_state(list=[listing(run_entry(5, FAILED))], after_rerun=[listing(run_entry(5, GREEN, attempt=2))])
        self.assertEqual(self.require(), f"script-tests.yml green on {self.sha[:7]}")
        self.assertEqual(self.rerun_calls(), [f"run rerun 5 --failed --repo {remote_url}"])

    def test_the_old_attempt_still_listed_after_the_rerun_is_not_the_result(self):
        self.gh.set_state(
            list=[listing(run_entry(5, FAILED))],
            after_rerun=[listing(run_entry(5, FAILED)), listing(run_entry(5, GREEN, attempt=2))],
        )
        self.require()
        self.assertEqual(self.fake.sleeps, [30, 30])

    def test_a_rerun_attempt_that_fails_stops_without_a_second_rerun(self):
        self.gh.set_state(list=[listing(run_entry(5, FAILED))], after_rerun=[listing(run_entry(5, FAILED, attempt=2))])
        self.assert_stops("ended failure", "https://example.invalid/runs/5")
        self.assertEqual(len(self.rerun_calls()), 1)

    def test_a_run_seen_pending_then_failed_stops_with_no_rerun(self):
        self.gh.set_state(
            list=[listing(run_entry(5, PENDING)), listing(run_entry(5, FAILED))],
            after_rerun=[listing(run_entry(5, GREEN, attempt=2))],
        )
        self.assert_stops("ended failure", "https://example.invalid/runs/5")
        self.assertEqual(self.rerun_calls(), [])

    def test_a_refused_rerun_stops_with_the_conclusion_and_the_url(self):
        self.gh.set_state(list=[listing(run_entry(5, FAILED))])
        self.assert_stops("ended failure", "https://example.invalid/runs/5", "failed jobs could not be rerun")
        self.assertEqual(len(self.rerun_calls()), 1)

    def test_a_rerun_that_never_shows_a_new_attempt_says_so(self):
        os.environ[github_run.TIMEOUT_VARIABLE] = "60"
        self.gh.set_state(list=[listing(run_entry(5, FAILED))], after_rerun=[listing(run_entry(5, FAILED))])
        self.assert_stops("no new attempt", "https://example.invalid/runs/5", "60 seconds")

    def test_a_pending_run_is_polled_every_thirty_seconds_until_it_is_green(self):
        self.gh.set_state(
            list=[listing(run_entry(5, PENDING)), listing(run_entry(5, PENDING)), listing(run_entry(5, GREEN))]
        )
        self.require()
        self.assertEqual(self.fake.sleeps, [30, 30])

    def test_a_run_pending_past_the_timeout_stops(self):
        self.gh.set_state(list=[listing(run_entry(5, PENDING))])
        self.assert_stops("still in_progress", "2700 seconds")
        self.assertEqual(sum(self.fake.sleeps), 2700)

    def test_the_variable_lowers_the_timeouts(self):
        os.environ[github_run.TIMEOUT_VARIABLE] = "60"
        self.gh.set_state(list=[listing(run_entry(5, PENDING))])
        self.assert_stops("60 seconds")
        self.assertEqual(sum(self.fake.sleeps), 60)

    def test_the_variable_never_raises_a_timeout(self):
        for text in ("99999", ""):
            with self.subTest(text=text):
                os.environ[github_run.TIMEOUT_VARIABLE] = text
                timeouts = github_run.read_timeouts()
                self.assertLessEqual(timeouts.appear, github_run.APPEAR_TIMEOUT_SECONDS)
                self.assertLessEqual(timeouts.run, github_run.RUN_TIMEOUT_SECONDS)
                self.assertGreaterEqual(timeouts.run, 0)

    def test_an_unreadable_variable_stops_before_the_lane_push(self):
        for text in ("soon", "-5", "60s", "nan", "inf"):
            with self.subTest(text=text):
                os.environ[github_run.TIMEOUT_VARIABLE] = text
                with self.assertRaises(github_run.GithubRunError) as raised:
                    self.require()
                self.assertIn(github_run.TIMEOUT_VARIABLE, str(raised.exception))
                self.assertIn(repr(text), str(raised.exception))
                missing = subprocess.run(
                    ["git", "-C", str(self.remote), "rev-parse", "--verify", "-q", "lane"],
                    capture_output=True,
                    text=True,
                )
                self.assertNotEqual(missing.returncode, 0, "the lane branch was pushed")

    def test_no_run_starts_one_after_the_appear_timeout_and_reads_it(self):
        self.gh.set_state(list=[listing()], after_dispatch=[listing(run_entry(7, GREEN))])
        self.require()
        self.assertEqual(sum(self.fake.sleeps), 120)
        dispatch_calls = [call for call in self.gh.calls() if call.startswith("workflow run")]
        self.assertEqual(len(dispatch_calls), 1)
        remote_url = self.git(self.lane, "remote", "get-url", "origin")
        self.assertEqual(dispatch_calls, [f"workflow run script-tests.yml --repo {remote_url} --ref lane"])

    def test_no_run_after_a_started_dispatch_is_missing_and_never_green(self):
        self.gh.set_state(list=[listing()], after_dispatch=[listing()])
        self.assert_stops("no script-tests.yml run appeared", "after the dispatch started it")
        self.assertEqual(sum(self.fake.sleeps), 240)
        dispatch_calls = [call for call in self.gh.calls() if call.startswith("workflow run")]
        self.assertEqual(len(dispatch_calls), 1)

    def test_a_refused_dispatch_goes_to_the_user(self):
        self.gh.set_state(list=[listing()], dispatch_exit=1, dispatch_stderr="no workflow_dispatch trigger")
        self.assert_stops("cannot be started", "no workflow_dispatch trigger", to_user=True)

    def test_runs_of_another_sha_or_event_do_not_count(self):
        self.gh.set_state(
            list=[listing(run_entry(9, GREEN, sha="0" * 40), run_entry(8, GREEN, event="pull_request"))],
            after_dispatch=[listing()],
        )
        self.assert_stops("no script-tests.yml run appeared")

    def test_a_workflow_dispatch_run_counts(self):
        self.gh.set_state(list=[listing(run_entry(9, GREEN, event="workflow_dispatch"))])
        self.require()

    def test_the_newest_kept_run_decides(self):
        self.gh.set_state(list=[listing(run_entry(5, GREEN), run_entry(6, FAILED))])
        self.assert_stops("failure", "runs/6")
        self.gh.set_state(list=[listing(run_entry(6, GREEN), run_entry(5, FAILED))])
        self.require()

    def test_gh_failing_or_printing_other_output_stops(self):
        missing_field_raw = json.dumps([{"headSha": self.sha}])
        cases = {
            "fails": ({"runs": [], "exit": 1, "stderr": "HTTP 502"}, "HTTP 502"),
            "not json": ({"raw": "<html>"}, "not the expected JSON"),
            "wrong shape": ({"raw": '{"runs": []}'}, "not the expected JSON"),
            "missing field": ({"raw": missing_field_raw}, "not the expected JSON"),
        }
        for name, (response, phrase) in cases.items():
            with self.subTest(name=name):
                self.gh.set_state(list=[response])
                with self.assertRaises(github_run.GithubRunError) as raised:
                    self.require()
                self.assertIn(phrase, str(raised.exception))

    def test_a_5xx_or_network_failure_on_run_list_is_tried_again_until_green(self):
        failures = {
            "http 502": "HTTP 502: Bad Gateway (https://api.github.com/graphql)",
            "dns down": "error connecting to api.github.com\ncheck your internet connection or https://githubstatus.com",
        }
        for label, stderr in failures.items():
            with self.subTest(label):
                self.fake = FakeClock()
                failed = {"runs": [], "exit": 1, "stderr": stderr}
                self.gh.set_state(list=[failed, failed, listing(run_entry(5, GREEN))])
                self.assertEqual(self.require(), f"script-tests.yml green on {self.sha[:7]}")
                self.assertEqual(self.fake.sleeps, list(github_run.GH_RETRY_SECONDS[:2]))

    def test_gh_missing_stops(self):
        empty_path = {"PATH": str(self.tmp / "empty-bin")}
        with unittest.mock.patch.dict(os.environ, empty_path), self.assertRaises(github_run.GithubRunError) as raised:
            github_run.gh_call(str(self.lane), "run", "list")
        self.assertIn("cannot run gh", str(raised.exception))

    def test_a_detached_lane_or_the_base_branch_stops_before_any_push(self):
        with self.assertRaises(github_run.GithubRunError):
            self.require(branch="")
        with self.assertRaises(github_run.GithubRunError):
            self.require(branch="master")
        self.assertEqual(self.gh.calls(), [])
        self.assertNotIn("lane", self.git(self.remote, "branch", "--list"))

    def test_a_refused_lane_push_stops_before_reading_github(self):
        other = self.tmp / "other"
        self.git(self.tmp, "clone", "-q", str(self.remote), str(other))
        self.git(other, "checkout", "-q", "-b", "lane")
        (other / "c.txt").write_text("c\n")
        self.git(other, "add", "c.txt")
        self.git(other, "commit", "-qm", "elsewhere")
        self.git(other, "push", "-q", "origin", "lane")
        with self.assertRaises(github_run.GithubRunError) as raised:
            self.require()
        self.assertIn("was refused", str(raised.exception))
        self.assertEqual(self.gh.calls(), [])


if __name__ == "__main__":
    unittest.main()
