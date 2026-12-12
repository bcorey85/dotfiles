"""miss_reason.py: why the review that was credited did not catch an escaped defect.

`bucket(repo, escape, credit)` puts the escape in the first matching bucket, from the credited loop's review-findings
rows and git, with K lines of reach around the escape line. Finding lines compare as written, with no line mapping
between the reviewed tree and the escape's commit.

  seen-fixed-wrong  a finding within K lines in the same file was fixed
  seen-dismissed    a finding within K lines was skipped, left open, rejected or a nit
  seen-elsewhere    another finding in the same file
  not-reviewed      the file is in no credited run's diff
  overlooked        the file was reviewed and holds no finding

`escape` holds file, line and branch. `credit` is what credited_review.lookup returned. Raises MissReasonError when the
bucket cannot be decided: a credited run with no diff_base, no credited run, or a git failure.
"""
import pathlib
import sys

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parent)]
import credited_review
import script_utils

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


def run_reviews_file(repo, run, file_path):
    """Whether the run's diff names the file; None when the run holds no diff_base or reviewed tree."""
    diff_base = run.get("diff_base")
    reviewed = run.get("snapshot") or run.get("head")
    if not diff_base or not reviewed:
        return None

    names = script_utils.git_output(repo, "diff", "--name-only", str(diff_base), str(reviewed))
    if names is None:
        raise MissReasonError(f"git diff --name-only {diff_base} {reviewed} failed")

    return file_path in names.splitlines()


def unreviewed_bucket(repo, runs, file_path):
    """OVERLOOKED when a credited run's diff names the file, NOT_REVIEWED when none does and every run could say."""
    undecidable = not runs
    for run in runs:
        reviews = run_reviews_file(repo, run, file_path)
        if reviews:
            return OVERLOOKED

        if reviews is None:
            undecidable = True

    if undecidable:
        raise MissReasonError("a credited run holds no diff_base, so whether the file was reviewed is unknown")

    return NOT_REVIEWED


def bucket(repo, escape, credit):
    """The miss-reason bucket of `escape`. Raises MissReasonError."""
    findings = credited_review.window_findings(repo, escape["branch"], credit)
    seen = seen_bucket(findings, escape)
    if seen is not None:
        return seen

    runs = credited_review.credited_runs(credit)
    return unreviewed_bucket(repo, runs, escape["file"])
