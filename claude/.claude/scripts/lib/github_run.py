"""github_run.py: the wait for GitHub of the merge gate and land_lane. Owner of "a green script-tests run for
this commit". Import it; never wait for that run another way. A run a caller names is read by ci_run.py.

`require_green_run(lane, remote, branch, sha, base)` pushes `<sha>:refs/heads/<branch>` to the remote (never forced),
then waits for the newest push or workflow_dispatch run of the test workflow on that sha. It returns a summary phrase
for a green run (status completed, conclusion success) and raises GithubRunError for every other state: a failed or
cancelled run, a run still pending after the timeout, no run at all, a refused push, an unreadable `gh`. A run is never
assumed green. A run the first read finds finished and not green gets its failed jobs rerun once (`gh run rerun
--failed`), and the wait goes on for a newer attempt of that run, which must end green. A `gh run list` that fails on
a GitHub 5xx or a network error is tried again after 15, 30 and 60 seconds, while the run timeout lasts.
MERGE_GATE_RUN_TIMEOUT (seconds) can only lower the two timeouts."""
import json
import math
import os
import pathlib
import re
import time
from collections.abc import Callable
from typing import NamedTuple

import script_utils

WORKFLOW = "script-tests.yml"
WORKFLOW_DIR = ".github/workflows"
# The test workflow of a lane repo, first one present wins: dotfiles, then agent-evals.
KNOWN_WORKFLOWS = (WORKFLOW, "suite.yml")
POLL_SECONDS = 30
RUN_TIMEOUT_SECONDS = 2700
APPEAR_TIMEOUT_SECONDS = 120
TIMEOUT_VARIABLE = "MERGE_GATE_RUN_TIMEOUT"
GH_CALL_SECONDS = 120
# A pull_request run tests a merge ref, never the commit that would be pushed.
COUNTED_EVENTS = ("push", "workflow_dispatch")
COMPLETED = "completed"
SUCCESS = "success"
SKIPPED = "skipped"
# A finished run with one of these conclusions says nothing about the branch.
NO_VERDICT_CONCLUSIONS = ("cancelled", "neutral", "stale")
RUN_LIMIT = 20
RUN_FIELDS = "databaseId,headSha,event,status,conclusion,url,attempt"
GH_RETRY_SECONDS = (15, 30, 60)
TRANSIENT_GH_FAILURE = re.compile(r"HTTP 5\d\d|status code:? 5\d\d|connection reset|connection refused|i/o timeout"
                                  r"|TLS handshake timeout|unexpected EOF"
                                  r"|error connecting to|no such host|network is unreachable", re.IGNORECASE)


class GithubRunError(Exception):
    """A stop: the message names the state. `to_user` is True when no automatic step can start the run."""

    def __init__(self, message, to_user=False):
        super().__init__(message)
        self.to_user = to_user


class Clock(NamedTuple):
    """The two time functions the wait uses; a test passes a fake pair."""
    sleep: Callable
    now: Callable


SYSTEM_CLOCK = Clock(sleep=time.sleep, now=time.monotonic)


class Run(NamedTuple):
    number: int
    status: str
    conclusion: str
    url: str
    attempt: int


class Timeouts(NamedTuple):
    appear: float
    run: float


def read_timeouts():
    """The two timeouts, each lowered (never raised) to MERGE_GATE_RUN_TIMEOUT. An unset or empty variable keeps the
    defaults; any other text that is not a finite number of at least 0 raises GithubRunError."""
    timeouts = Timeouts(appear=APPEAR_TIMEOUT_SECONDS, run=RUN_TIMEOUT_SECONDS)
    text = os.environ.get(TIMEOUT_VARIABLE, "")
    if not text:
        return timeouts
    try:
        limit = float(text)
    except ValueError:
        limit = -1.0
    if not math.isfinite(limit) or limit < 0:
        raise GithubRunError(f"{TIMEOUT_VARIABLE} is {text!r}; expected a finite number of seconds, 0 or more")
    return Timeouts(appear=min(timeouts.appear, limit), run=min(timeouts.run, limit))


def gh_call(lane, *arguments, check=True):
    """The finished `gh <arguments>` in the lane; a gh that is missing or fails (with check) raises GithubRunError."""
    return script_utils.run_or_raise(["gh", *arguments], GithubRunError, cwd=lane, check=check,
                                     timeout=GH_CALL_SECONDS)


def push_lane_branch(lane, remote, branch, sha):
    """Push the commit to the remote branch of the same name, never forced; a refusal is a stop."""
    argv = ["git", "push", remote, f"{sha}:refs/heads/{branch}"]
    pushed = script_utils.run_or_raise(argv, GithubRunError, cwd=lane)
    if pushed.returncode != 0:
        raise GithubRunError(f"the push of {sha[:7]} to {remote}/{branch} was refused: {pushed.stderr.strip()}; "
                             f"nothing is read from GitHub until {remote}/{branch} takes it")


def remote_repo(lane, remote):
    """The URL `git remote get-url` gives for the remote the commit was pushed to; gh reads the run from that
    repository, never from the one its own default picks."""
    argv = ["git", "remote", "get-url", remote]
    found = script_utils.run_or_raise(argv, GithubRunError, cwd=lane)
    url = found.stdout.strip()
    if found.returncode != 0 or not url:
        raise GithubRunError(f"the URL of remote {remote} cannot be read: {found.stderr.strip()}")
    return url


def parse_run(item):
    """A Run from one `gh run list` entry."""
    return Run(number=item["databaseId"], status=item["status"], conclusion=item["conclusion"] or "",
               url=item["url"], attempt=item["attempt"])


def counted_event_runs(items):
    """The `gh run list` entries for a counted event, newest first. An entry missing a field raises KeyError or
    TypeError."""
    kept = [item for item in items if item["event"] in COUNTED_EVENTS]
    return sorted(kept, key=lambda item: item["databaseId"], reverse=True)


def counted_runs(items, sha):
    """The `gh run list` entries on `sha` for a counted event, newest first. An entry missing a field raises KeyError
    or TypeError."""
    return [item for item in counted_event_runs(items) if item["headSha"] == sha]


def workflow_for(lane):
    """The test workflow file name of the lane's repo; WORKFLOW when the lane has none of KNOWN_WORKFLOWS."""
    for name in KNOWN_WORKFLOWS:
        if (pathlib.Path(lane) / WORKFLOW_DIR / name).is_file():
            return name
    return WORKFLOW


def list_runs_output(lane, repo, workflow, sha, clock, retry_until, filters=()):
    """The standard output of `gh run list` of `workflow` for `sha`. A 5xx or network failure is tried again after each
    pause of GH_RETRY_SECONDS that ends by the clock time `retry_until`; any other failure raises at once."""
    arguments = ("run", "list", "--repo", repo, "--workflow", workflow, "--commit", sha, "--json", RUN_FIELDS, *filters)
    pauses = iter(GH_RETRY_SECONDS)
    while True:
        listed = gh_call(lane, *arguments, check=False)
        if listed.returncode == 0:
            return listed.stdout
        failure = listed.stderr.strip() or listed.stdout.strip()
        transient = TRANSIENT_GH_FAILURE.search(failure) is not None
        pause = next(pauses, None)
        if pause is None or not transient or clock.now() + pause > retry_until:
            raise GithubRunError(f"`gh {' '.join(arguments)}` failed: {failure}")
        clock.sleep(pause)


def kept_runs(lane, repo, workflow, sha, clock, retry_until, *, filters=()):
    """Counted runs on `sha`, newest first, with optional additional `gh run list` filters."""
    stdout = list_runs_output(lane, repo, workflow, sha, clock, retry_until, filters)
    try:
        items = json.loads(stdout)
        return [parse_run(item) for item in counted_runs(items, sha)]
    except (ValueError, KeyError, TypeError) as error:
        raise GithubRunError(f"`gh run list` printed output that is not the expected JSON ({error!r}): "
                             f"{stdout[:200]!r}") from error


def dispatch_run(lane, repo, workflow, branch):
    """Start the workflow on the branch. A refusal (the workflow has no workflow_dispatch yet) goes to the user."""
    started = gh_call(lane, "workflow", "run", workflow, "--repo", repo, "--ref", branch, check=False)
    if started.returncode != 0:
        raise GithubRunError(f"no {workflow} run exists for the commit and one cannot be started "
                             f"({started.stderr.strip()})", to_user=True)


def rerun_failed_jobs(lane, repo, workflow, run):
    """Rerun the failed jobs of a finished run that is not green; a refusal stops with the run's own conclusion."""
    rerun = gh_call(lane, "run", "rerun", str(run.number), "--failed", "--repo", repo, check=False)
    if rerun.returncode != 0:
        raise GithubRunError(f"the {workflow} run ended {run.conclusion or 'with no conclusion'}: {run.url}; its "
                             f"failed jobs could not be rerun: {rerun.stderr.strip()}")


def raise_if_run_overdue(workflow, sha, runs, awaiting_new_attempt, waited, run_timeout):
    """Raise when the newest run, or the rerun of it, has not finished within `run_timeout` seconds."""
    if not runs or waited < run_timeout:
        return
    if awaiting_new_attempt:
        raise GithubRunError(f"no new attempt of the {workflow} run {runs[0].url} appeared {int(run_timeout)} "
                             "seconds after its failed jobs were rerun")
    raise GithubRunError(f"the {workflow} run on {sha[:7]} was still {runs[0].status} after "
                         f"{int(run_timeout)} seconds: {runs[0].url}")


def require_green_run(lane, remote, branch, sha, base, clock=SYSTEM_CLOCK):
    """Push the commit, wait for its script-tests run and return the summary phrase of a green one."""
    if not branch:
        raise GithubRunError("the lane has a detached HEAD, so no branch can carry the commit to GitHub")
    if branch == base:
        raise GithubRunError(f"the lane branch is {base} itself; the run is read from a lane branch, not from {base}")
    timeouts = read_timeouts()
    workflow = workflow_for(lane)
    push_lane_branch(lane, remote, branch, sha)
    repo = remote_repo(lane, remote)

    waited_from = clock.now()
    dispatched = False
    first_read = True
    rerun = None
    while True:
        waited = clock.now() - waited_from
        runs = kept_runs(lane, repo, workflow, sha, clock, waited_from + timeouts.run)
        awaiting_new_attempt = (rerun is not None and runs and runs[0].number == rerun.number
                                and runs[0].attempt <= rerun.attempt)
        if runs and runs[0].status == COMPLETED and not awaiting_new_attempt:
            if runs[0].conclusion == SUCCESS:
                return f"{workflow} green on {sha[:7]}"
            if first_read:
                rerun = runs[0]
                rerun_failed_jobs(lane, repo, workflow, rerun)
                first_read = False
                waited_from = clock.now()
                clock.sleep(POLL_SECONDS)
                continue
            raise GithubRunError(f"the {workflow} run ended {runs[0].conclusion or 'with no conclusion'}: "
                                 f"{runs[0].url}")
        first_read = False
        raise_if_run_overdue(workflow, sha, runs, awaiting_new_attempt, waited, timeouts.run)
        if not runs and waited >= timeouts.appear and dispatched:
            raise GithubRunError(f"no {workflow} run appeared for {sha[:7]} after the dispatch started it")
        if not runs and waited >= timeouts.appear:
            dispatch_run(lane, repo, workflow, branch)
            dispatched = True
            waited_from = clock.now()
            continue
        clock.sleep(POLL_SECONDS)
