"""branch_ci.py: the latest CI state of the checked-out branch and of the default branch, for a person to read.

`ci_state_lines(repo)` returns the lines to print: one per workflow and branch, naming the newest run that
was not skipped and, when that run has no verdict (still going, cancelled, neutral or stale), the newest listed run
that has one. It is read-only: one `gh run list` call per branch and local git reads, no credential file, no token.
A repo with no network origin, and a machine with no gh, give no lines; a failed read of the origin URL, the
checked-out branch or origin/HEAD, a gh call that fails, or gh calls that run past GH_TOTAL_SECONDS, give one
`CI state not read` line.
"""
import pathlib
import re
import shutil
import sys
import time
from typing import NamedTuple

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import ci_run
import script_utils

# One limit for every gh call of a run.
GH_TOTAL_SECONDS = 6
RUN_LIMIT = 20
ID_FIELD = "databaseId"
TEXT_FIELDS = ("workflowName", "status", "conclusion", "headSha")
LIST_FIELDS = ",".join((ID_FIELD, *TEXT_FIELDS))
COMPLETED = "completed"
SUCCESS = "success"
SKIPPED = "skipped"
# A finished run with one of these conclusions says nothing about the branch.
NO_VERDICT_CONCLUSIONS = ("cancelled", "neutral", "stale")
SHORT_SHA_LENGTH = 9
UNNAMED_WORKFLOW = "unnamed workflow"
FALLBACK_DEFAULT_BRANCHES = ("master", "main")
# `ssh://host/path`, `https://host/path`, `git://host/path`; `file://` is local.
# `git@host:path`: text up to a colon, with no slash before it.
# Text up to a colon, with no slash before it: covers `scheme://host/path` and the scp-like `git@host:path`.
NETWORK_URL_PATTERN = re.compile(r"[^/:]+:")


class DefaultBranchError(Exception):
    """Git failed while the checked-out branch or the default branch was read."""


class Run(NamedTuple):
    run_id: str
    workflow: str
    status: str
    conclusion: str
    sha: str


def parse_runs(value):
    """The Runs of the parsed `gh run list` JSON, newest first as gh lists them; None when its shape is not a list of
    objects whose fields have the expected types."""
    if not isinstance(value, list):
        return None

    runs = []
    for item in value:
        if not isinstance(item, dict):
            return None

        run_id = item.get(ID_FIELD)
        if isinstance(run_id, bool) or not isinstance(run_id, int):
            return None

        text_fields = [item.get(name) for name in TEXT_FIELDS]
        if not all(isinstance(field, str) for field in text_fields):
            return None

        workflow, status, conclusion, sha = text_fields
        run = Run(str(run_id), workflow, status, conclusion, sha)
        runs.append(run)
    return runs


def has_verdict(run):
    """True for a finished run whose conclusion says whether the branch is green or red."""
    if run.status != COMPLETED:
        return False

    return run.conclusion != "" and run.conclusion not in NO_VERDICT_CONCLUSIONS


def run_text(run):
    return f"{run.workflow or UNNAMED_WORKFLOW} run {run.run_id} on {run.sha[:SHORT_SHA_LENGTH]}"


def no_verdict_state(run):
    """How a run without a verdict stands: `is in_progress`, or `concluded cancelled`."""
    if run.status == COMPLETED and run.conclusion:
        return f"concluded {run.conclusion}"

    return f"is {run.status}"


def workflow_line(branch, runs):
    """The line for one workflow's runs on a branch (newest first), or None when every run was skipped."""
    runs = [run for run in runs if run.conclusion != SKIPPED]
    if not runs:
        return None

    newest = runs[0]
    if has_verdict(newest):
        if newest.conclusion == SUCCESS:
            return f"CI on {branch}: {run_text(newest)} concluded {SUCCESS}."

        return f"CI is red on {branch}: {run_text(newest)} concluded {newest.conclusion}."

    opening = f"CI on {branch}: {run_text(newest)} {no_verdict_state(newest)}"
    decided = next((run for run in runs[1:] if has_verdict(run)), None)
    if decided is None:
        return f"{opening}; no run of this workflow among the last {RUN_LIMIT} runs of the branch has a verdict."

    last = f"{opening}; the last run with a verdict, {decided.run_id} on {decided.sha[:SHORT_SHA_LENGTH]}, concluded"
    if decided.conclusion == SUCCESS:
        return f"{last} {SUCCESS}."

    return f"{last} {decided.conclusion}, so {branch} is red."


def is_network_url(url):
    """True for a remote URL that git reaches over a network: a scheme other than `file`, or the scp-like
    `host:path`. A folder path, `file://` and the empty text are local."""
    if url.startswith("file://"):
        return False

    return bool(NETWORK_URL_PATTERN.match(url))


def default_branch(repo):
    """The default branch name: origin/HEAD, else origin/master, else origin/main, by local refs only; None when none
    exists. Raises DefaultBranchError when the read of origin/HEAD fails; a fallback ref that git cannot read counts as
    missing."""
    head = script_utils.remote_default_branch(repo, DefaultBranchError)
    if head:
        return head.removeprefix("origin/")

    for name in FALLBACK_DEFAULT_BRANCHES:
        found = script_utils.git_output(repo, "rev-parse", "--verify", "--quiet", f"refs/remotes/origin/{name}")
        if found:
            return name
    return None


def branches_to_check(repo):
    """The checked-out branch, then the default branch when it differs. Raises DefaultBranchError when the read of
    the checked-out branch or of origin/HEAD fails."""
    current = script_utils.current_branch(repo)
    if current is None:
        raise DefaultBranchError("git branch --show-current failed")

    default = default_branch(repo)
    wanted = [current, default]
    return [name for name in dict.fromkeys(wanted) if name]


def read_runs(repo, branch, deadline):
    """(the runs of the branch, "") or (None, why they could not be read), within the time left before `deadline`."""
    seconds_left = max(deadline - time.monotonic(), 0.01)
    arguments = ["run", "list", "--branch", branch, "--limit", str(RUN_LIMIT), "--json", LIST_FIELDS]
    value, why = ci_run.read_gh_json(repo, arguments, seconds_left)
    if why:
        return None, why

    runs = parse_runs(value)
    if runs is None:
        return None, f"gh run list printed no list of runs with the fields {LIST_FIELDS}"

    return runs, ""


def not_read_line(why):
    return f"CI state not read: {script_utils.one_line(why).rstrip('.')}."


def branch_lines(branch, runs):
    """One line per workflow on the branch, in order of the newest run of each; none for no runs."""
    by_workflow = {}
    for run in runs:
        by_workflow.setdefault(run.workflow, []).append(run)

    lines = []
    for workflow_runs in by_workflow.values():
        line = workflow_line(branch, workflow_runs)
        if line:
            lines.append(line)
    return lines


def ci_state_lines(repo):
    """The CI lines for the repo, with no prefix; [] when origin is not a network remote, gh is not installed, or no
    run that was not skipped exists. After a failed gh call no other call starts, and the lines read so far end
    with one not-read line."""
    url = script_utils.configured_value(repo, "remote.origin.url")
    if url is None:
        return [not_read_line("git config remote.origin.url failed")]

    if not is_network_url(url):
        return []

    if shutil.which("gh") is None:
        return []

    try:
        branches = branches_to_check(repo)
    except DefaultBranchError as error:
        return [not_read_line(str(error))]

    deadline = time.monotonic() + GH_TOTAL_SECONDS
    lines = []
    for branch in branches:
        runs, why = read_runs(repo, branch, deadline)
        if runs is None:
            return [*lines, not_read_line(why)]

        lines.extend(branch_lines(branch, runs))
    return lines
