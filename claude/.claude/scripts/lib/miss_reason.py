"""miss_reason.py: why the review that was credited did not catch an escaped defect.

`MissReasons.bucket(escape, credit)` uses the credited loop's review-findings rows and git, with K lines of reach.
Finding lines compare as written, with no line mapping between the reviewed tree and the escape's commit.

  seen-fixed-wrong  a finding within K lines in the same file was fixed
  seen-dismissed    a finding within K lines was skipped, left open, rejected or a nit
  seen-elsewhere    another finding in the same file
  not-reviewed      the file is in no credited run's diff
  overlooked        the file was reviewed and holds no finding

`escape` holds file, line and branch. `credit` is the result of the credit lookup. Raises MissReasonError when the
bucket cannot be decided: a credited run with no diff_base, no credited run, or a git failure.
"""

import pathlib
import sys

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parent)]
import script_utils
from credited_review import ReviewRows

NEAR_LINES = 5
SEEN_FIXED_WRONG = "seen-fixed-wrong"
SEEN_DISMISSED = "seen-dismissed"
SEEN_ELSEWHERE = "seen-elsewhere"
NOT_REVIEWED = "not-reviewed"
OVERLOOKED = "overlooked"
FIXED = "fixed"
DISMISSING_ACTIONS = ("skipped_fp", "deferred", "none")
REJECTED = "rejected"
NIT = "nit"


class MissReasonError(Exception):
    """The bucket of an escape cannot be decided."""


def is_near(finding, line):
    finding_line = finding.get("line")
    if not isinstance(finding_line, int):
        return False

    return abs(finding_line - line) <= NEAR_LINES


def is_dismissal(finding):
    if finding.get("actioned") in DISMISSING_ACTIONS:
        return True

    if finding.get("ask_outcome") == REJECTED:
        return True

    return finding.get("disposition") == NIT


def seen_bucket(findings, escape):
    """The seen-* bucket of the findings in the escape's file, or None when the file has none."""
    in_file = [finding for finding in findings if finding.get("file") == escape["file"]]
    if not in_file:
        return None

    near = [finding for finding in in_file if is_near(finding, escape["line"])]
    if any(finding.get("actioned") == FIXED for finding in near):
        return SEEN_FIXED_WRONG

    if any(is_dismissal(finding) for finding in near):
        return SEEN_DISMISSED

    return SEEN_ELSEWHERE


def reviewed_paths(repo, run):
    """Paths named by the run's diff; None when the run holds no diff_base or reviewed tree."""
    diff_base = run.get("diff_base")
    reviewed = run.get("snapshot") or run.get("head")
    if not diff_base or not reviewed:
        return None

    names = script_utils.git_output(repo, "diff", "--name-only", "-z", str(diff_base), str(reviewed))
    if names is None:
        raise MissReasonError(f"git diff --name-only {diff_base} {reviewed} failed")

    return set(names.split("\0"))


def unreviewed_bucket(run_paths, file_path):
    """OVERLOOKED when a credited run's diff names the file, NOT_REVIEWED when none does and every run could say."""
    any_runs = False
    undecidable = False
    for paths in run_paths:
        any_runs = True
        if paths is None:
            undecidable = True
        elif file_path in paths:
            return OVERLOOKED

    if undecidable or not any_runs:
        raise MissReasonError("a credited run holds no diff_base, so whether the file was reviewed is unknown")

    return NOT_REVIEWED


class MissReasons:
    def __init__(self, repo, rows):
        self.repo = repo
        self.rows = rows
        self.windows = {}
        self.paths_by_run = {}

    def bucket(self, escape, credit):
        """The miss-reason bucket of `escape`. Raises MissReasonError."""
        if self.rows.problem:
            raise MissReasonError(self.rows.problem)
        branch = escape["branch"]
        run_ids = tuple(credit.get("run_id", []))
        window_key = (branch, credit["credit_at"], credit.get("window_start"), run_ids)
        if window_key not in self.windows:
            runs = self.rows.credited_runs(branch, run_ids)
            findings = self.rows.window_findings(branch, credit, runs)
            self.windows[window_key] = (runs, findings)
        runs, findings = self.windows[window_key]
        seen = seen_bucket(findings, escape)
        if seen is not None:
            return seen
        if len(runs) != len(run_ids):
            raise MissReasonError("a stamped run id is missing from the review-findings stream")
        return unreviewed_bucket((self.paths_of(run) for run in runs), escape["file"])

    def paths_of(self, run):
        run_id = run["run_id"]
        if run_id not in self.paths_by_run:
            self.paths_by_run[run_id] = reviewed_paths(self.repo, run)
        return self.paths_by_run[run_id]


def bucket(repo, escape, credit):
    """Classify one escape. Batch callers share a MissReasons instead."""
    root = pathlib.Path(repo)
    return MissReasons(root, ReviewRows(root)).bucket(escape, credit)
