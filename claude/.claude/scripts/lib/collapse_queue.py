"""The agent-evals queue as the merge gate's collapse check uses it: the open issues, the issues a branch is claimed
under, and the collapse issue of a file, opened or updated through `gh_queue.py`.

Every failure to reach the queue is a QueueError that names the step, so the gate refuses and never lets a file grow
unrecorded."""
import os
import sys

import ci_run
import script_utils

QUEUE_REPO_ENV = "GH_QUEUE_REPO"
DEFAULT_QUEUE_REPO = "bcorey85/agent-evals"
COLLAPSE_TITLE_PREFIX = "Collapse"
HOTFIX_LABEL = "hotfix"
ISSUE_LIMIT = 500
ISSUE_FIELDS = "number,title,labels,comments,body"
READ_TIMEOUT_SECONDS = 60
WRITE_TIMEOUT_SECONDS = 120
GH_QUEUE_RELATIVE = ("bin", "gh_queue.py")


class QueueError(Exception):
    """The queue could not be read or written; the message names the step."""


def queue_repo():
    return os.environ.get(QUEUE_REPO_ENV) or DEFAULT_QUEUE_REPO


def read_open_issues(lane):
    """The open issues of the queue repo as dicts with number, title, labels and comments."""
    arguments = ["issue", "list", "--repo", queue_repo(), "--state", "open", "--limit", str(ISSUE_LIMIT),
                 "--json", ISSUE_FIELDS]
    issues, why = ci_run.read_gh_json(lane, arguments, READ_TIMEOUT_SECONDS)
    if issues is None:
        raise QueueError(f"the open queue issues cannot be read ({why})")
    return issues


def comment_bodies(issue):
    return [comment.get("body") or "" for comment in issue.get("comments") or []]


def issues_claimed_on(issues, branch):
    """Every open issue whose claim comment names `branch`."""
    marker = f"Branch: `{branch}`"
    claimed = []
    for issue in issues:
        if any(marker in body for body in comment_bodies(issue)):
            claimed.append(issue)
    return claimed


def is_hotfix(issue):
    return any(label.get("name") == HOTFIX_LABEL for label in issue.get("labels") or [])


def collapse_issue_for(issues, file_path):
    """The oldest open collapse issue whose title is `Collapse <file_path>` or whose body holds the full repo-relative
    `file_path`, or None. A file name alone never matches: another file may share it."""
    for issue in sorted(issues, key=lambda item: item["number"]):
        title = issue.get("title") or ""
        if not title.startswith(COLLAPSE_TITLE_PREFIX):
            continue
        if title == f"{COLLAPSE_TITLE_PREFIX} {file_path}" or file_path in (issue.get("body") or ""):
            return issue
    return None


def run_gh_queue(lane, arguments):
    gh_queue = script_utils.agent_evals_dir().joinpath(*GH_QUEUE_RELATIVE)
    if not gh_queue.is_file():
        raise QueueError(f"{gh_queue} is missing, so the collapse issue cannot be written")
    argv = [sys.executable, str(gh_queue), "--repo", queue_repo(), *arguments]
    try:
        finished = script_utils.run_or_raise(argv, QueueError, cwd=lane, timeout=WRITE_TIMEOUT_SECONDS)
    except QueueError as error:
        raise QueueError(f"gh_queue.py {arguments[0]} did not run: {error}") from error
    if finished.returncode != 0:
        detail = script_utils.one_line((finished.stderr or finished.stdout).strip())
        raise QueueError(f"gh_queue.py {arguments[0]} exited {finished.returncode}: {detail}")
    return finished.stdout.strip()


def sighting_text(branch, finding):
    return (f"Branch `{branch}` grows {finding.path} by {finding.net_growth} net lines: {finding.line_count} lines "
            f"(limit {finding.limit}), {finding.fix_commits} fix commits in the churn window.")


def record_collapse(lane, issues, branch, finding):
    """Open the collapse issue of the finding's file, or note the branch on the open one; the issue's number or url.
    A branch already noted on the issue is not noted again."""
    text = sighting_text(branch, finding)
    existing = collapse_issue_for(issues, finding.path)
    if existing is None:
        arguments = ["new", f"{COLLAPSE_TITLE_PREFIX} {finding.path}", "--kind", "chore", "--direction",
                     "convergent", "--source", finding.path, "--origin", "session", "--body", text]
        return run_gh_queue(lane, arguments)
    number = str(existing["number"])
    texts = [existing.get("body") or "", *comment_bodies(existing)]
    if any(f"`{branch}`" in body for body in texts):
        return f"#{number}"
    run_gh_queue(lane, ["progress", number, text])
    return f"#{number}"
