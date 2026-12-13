"""The merge gate's open-issue snapshot and its writes through gh_queue.py.

Every failure to reach the queue is a QueueError that names the step, so the gate blocks and never lets a file grow
unrecorded."""

import os
from typing import NamedTuple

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


class QueueError(Exception):
    """The queue could not be read or written; the message names the step."""


class Issue(NamedTuple):
    number: int
    title: str
    body: str
    comments: tuple[str, ...]
    hotfix: bool

    @classmethod
    def from_gh(cls, issue):
        return cls(
            number=issue["number"],
            title=issue.get("title") or "",
            body=issue.get("body") or "",
            comments=tuple(comment.get("body") or "" for comment in issue.get("comments") or ()),
            hotfix=any(label.get("name") == HOTFIX_LABEL for label in issue.get("labels") or ()),
        )

    def claimed_on(self, branch):
        return any(f"Branch: `{branch}`" in comment for comment in self.comments)

    def covers(self, path):
        """Automatic writes require the repo-relative path, not the basename hints gh_queue offers to a person."""
        return self.title.startswith(COLLAPSE_TITLE_PREFIX) and (
            self.title == f"{COLLAPSE_TITLE_PREFIX} {path}" or path in self.body
        )

    def mentions(self, branch):
        return any(f"`{branch}`" in text for text in (self.body, *self.comments))


def queue_repo():
    return os.environ.get(QUEUE_REPO_ENV) or DEFAULT_QUEUE_REPO


def read_open_issues(lane):
    """Oldest first, so each file reuses the oldest matching issue in the same snapshot."""
    arguments = [
        "issue",
        "list",
        "--repo",
        queue_repo(),
        "--state",
        "open",
        "--limit",
        str(ISSUE_LIMIT),
        "--json",
        ISSUE_FIELDS,
    ]
    issues, why = ci_run.read_gh_json(lane, arguments, READ_TIMEOUT_SECONDS)
    if issues is None:
        raise QueueError(f"the open queue issues cannot be read ({why})")
    return sorted(map(Issue.from_gh, issues), key=lambda issue: issue.number)


def run_gh_queue(lane, arguments):
    step = f"gh_queue.py {arguments[0]}"
    try:
        finished = script_utils.run_agent_evals(
            "gh_queue.py", ["--repo", queue_repo(), *arguments], QueueError, lane, WRITE_TIMEOUT_SECONDS
        )
    except (FileNotFoundError, QueueError) as error:
        raise QueueError(f"{step} did not run: {error}") from error
    if finished.returncode != 0:
        raise QueueError(script_utils.failed_run_message(step, finished))
    return finished.stdout.strip()


def record_collapse(lane, issues, branch, finding):
    """Open a collapse issue or record this branch once on the existing one. Return its URL or number."""
    text = (
        f"Branch `{branch}` grows {finding.path} by {finding.net_growth} net lines: {finding.line_count} lines "
        f"(limit {finding.limit}), {finding.fix_commits} fix commits in the churn window."
    )
    for issue in issues:
        if issue.covers(finding.path):
            if not issue.mentions(branch):
                run_gh_queue(lane, ["progress", str(issue.number), text])
            return f"#{issue.number}"
    return run_gh_queue(
        lane,
        [
            "new",
            f"{COLLAPSE_TITLE_PREFIX} {finding.path}",
            "--kind",
            "chore",
            "--direction",
            "convergent",
            "--source",
            finding.path,
            "--origin",
            "session",
            "--body",
            text,
        ],
    )
