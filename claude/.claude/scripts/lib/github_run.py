"""github_run.py: the wait for GitHub of the merge gate and land_lane. Owner of "a green script-tests run for
this commit". Import it; never wait for that run another way. A run a caller names is read by ci_run.py.

`require_green_run(lane, remote, branch, sha, base)` pushes `<sha>:refs/heads/<branch>` to the remote (never forced),
then waits for the newest push or workflow_dispatch run of script-tests.yml on that sha. It returns a summary phrase
for a green run (status completed, conclusion success) and raises GithubRunError for every other state: a failed or
cancelled run, a run still pending after the timeout, no run at all, a refused push, an unreadable `gh`. A run is never
assumed green. MERGE_GATE_RUN_TIMEOUT (seconds) can only lower the two timeouts."""
import json
import math
import os
import time
from collections.abc import Callable
from typing import NamedTuple

import script_utils

WORKFLOW = "script-tests.yml"
POLL_SECONDS = 30
RUN_TIMEOUT_SECONDS = 2700
APPEAR_TIMEOUT_SECONDS = 120
TIMEOUT_VARIABLE = "MERGE_GATE_RUN_TIMEOUT"
GH_CALL_SECONDS = 120
# A pull_request run tests a merge ref, never the commit that would be pushed.
COUNTED_EVENTS = ("push", "workflow_dispatch")
COMPLETED = "completed"
SUCCESS = "success"
RUN_FIELDS = "databaseId,headSha,event,status,conclusion,url"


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
               url=item["url"])


def kept_runs(lane, repo, sha):
    """The runs on `sha` for a counted event, newest first. Output that is not the expected JSON raises."""
    listed = gh_call(lane, "run", "list", "--repo", repo, "--workflow", WORKFLOW, "--commit", sha, "--json",
                     RUN_FIELDS)
    try:
        items = json.loads(listed.stdout)
        kept = [parse_run(item) for item in items if item["headSha"] == sha and item["event"] in COUNTED_EVENTS]
    except (ValueError, KeyError, TypeError) as error:
        raise GithubRunError(f"`gh run list` printed output that is not the expected JSON ({error!r}): "
                             f"{listed.stdout[:200]!r}") from error
    return sorted(kept, key=lambda run: run.number, reverse=True)


def dispatch_run(lane, repo, branch):
    """Start script-tests.yml on the branch. A refusal (the workflow has no workflow_dispatch yet) goes to the user."""
    started = gh_call(lane, "workflow", "run", WORKFLOW, "--repo", repo, "--ref", branch, check=False)
    if started.returncode != 0:
        raise GithubRunError(f"no {WORKFLOW} run exists for the commit and one cannot be started "
                             f"({started.stderr.strip()})", to_user=True)


TRANSIENT_GH_PATTERNS = ("HTTP 500", "HTTP 502", "HTTP 503", "HTTP 504", "Bad Gateway", "Service Unavailable",
                         "connection reset", "timed out")
MAX_TRANSIENT_POLL_ERRORS = 5


def is_transient_gh_error(error):
    """True when `error` is a transient GitHub API 5xx or network error worth retrying on the next poll."""
    text = str(error)
    return any(pattern in text for pattern in TRANSIENT_GH_PATTERNS)


def poll_kept_runs(lane, repo, sha, consecutive_errors):
    """Return (runs, consecutive_errors), retrying transient 5xx/network errors up to MAX_TRANSIENT_POLL_ERRORS."""
    try:
        return kept_runs(lane, repo, sha), 0
    except GithubRunError as error:
        if not is_transient_gh_error(error) or consecutive_errors + 1 >= MAX_TRANSIENT_POLL_ERRORS:
            raise
        return None, consecutive_errors + 1


def require_green_run(lane, remote, branch, sha, base, clock=SYSTEM_CLOCK):
    """Push the commit, wait for its script-tests run and return the summary phrase of a green one."""
    if not branch:
        raise GithubRunError("the lane has a detached HEAD, so no branch can carry the commit to GitHub")
    if branch == base:
        raise GithubRunError(f"the lane branch is {base} itself; the run is read from a lane branch, not from {base}")
    timeouts = read_timeouts()
    push_lane_branch(lane, remote, branch, sha)
    repo = remote_repo(lane, remote)

    waited_from = clock.now()
    dispatched = False
    transient_errors = 0
    while True:
        waited = clock.now() - waited_from
        runs, transient_errors = poll_kept_runs(lane, repo, sha, transient_errors)
        if runs is None:
            clock.sleep(POLL_SECONDS)
            continue
        if runs and runs[0].status == COMPLETED:
            if runs[0].conclusion == SUCCESS:
                return f"{WORKFLOW} green on {sha[:7]}"
            raise GithubRunError(f"the {WORKFLOW} run ended {runs[0].conclusion or 'with no conclusion'}: "
                                 f"{runs[0].url}")
        if runs and waited >= timeouts.run:
            raise GithubRunError(f"the {WORKFLOW} run on {sha[:7]} was still {runs[0].status} after "
                                 f"{int(timeouts.run)} seconds: {runs[0].url}")
        if not runs and waited >= timeouts.appear and dispatched:
            raise GithubRunError(f"no {WORKFLOW} run appeared for {sha[:7]} after the dispatch started it")
        if not runs and waited >= timeouts.appear:
            dispatch_run(lane, repo, branch)
            dispatched = True
            waited_from = clock.now()
            continue
        clock.sleep(POLL_SECONDS)
