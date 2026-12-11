"""credited_review.py: the review credit an escaped defect got past, and the review runs that earned it.

`lookup(repo, branch, before, line_commit=None)` walks every credit in the store, under every worktree top, newest
first, and returns the first that proves it belongs to the branch:
  {"credit_at", "run_id": [...]}      the credit and the credited session's run rows on the branch, in its window
  {"credit_at", "failed": ["run_id"]} a qualifying credit with no run rows in its window
  {"pre_credit": True}                no credit qualifies
Times compare at second precision, as run rows hold seconds and credits milliseconds.
"""
import datetime
import os
import pathlib
import sys
from typing import NamedTuple

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parent)]
import iso_time
import review_credit
import script_utils

RUN_KIND = "run"
FINDING_KIND = "finding"
SECOND_KEY = "_second"
PRE_CREDIT = {"pre_credit": True}


class StoredCredit(NamedTuple):
    at_text: str
    at: datetime.datetime
    by: str
    merge_base: str
    previous_at: datetime.datetime | None


class Window(NamedTuple):
    """The credit's run window: after `start` (None: open), up to and including `end`."""
    start: datetime.datetime | None
    end: datetime.datetime


def findings_path():
    override = os.environ.get("REVIEW_FINDINGS_FILE")
    if override:
        return pathlib.Path(override)

    return pathlib.Path.home() / ".claude" / "review-findings.jsonl"


def whole_second(text):
    """The datetime of an ISO text cut to the second; None when the text is not a zoned timestamp."""
    if not isinstance(text, str):
        return None

    try:
        return iso_time.parse_zoned_iso_timestamp(text).replace(microsecond=0)
    except iso_time.IsoTimestampError:
        return None


def dated_rows(kind):
    """The review-findings rows of `kind` whose `date` reads, each with its second under SECOND_KEY."""
    rows = []
    for row in script_utils.read_jsonl(findings_path()):
        if row.get("kind") != kind:
            continue

        moment = whole_second(row.get("date"))
        if moment is None:
            continue

        rows.append({**row, SECOND_KEY: moment})
    return rows


def parse_top(rows):
    """The StoredCredits of one worktree top's rows, oldest first, each with the credit before it."""
    parsed = []
    for row in rows:
        if not isinstance(row, dict):
            continue

        at_text, by, merge_base = row.get("at"), row.get("by"), row.get("merge_base")
        if not (isinstance(at_text, str) and isinstance(by, str) and isinstance(merge_base, str)):
            continue

        try:
            moment = iso_time.parse_zoned_iso_timestamp(at_text)
        except iso_time.IsoTimestampError:
            continue

        parsed.append((moment, at_text, by, merge_base))
    parsed.sort(key=lambda entry: entry[0])

    credits = []
    previous_at = None
    for moment, at_text, by, merge_base in parsed:
        credits.append(StoredCredit(at_text, moment, by, merge_base, previous_at))
        previous_at = moment
    return credits


def stored_credits():
    """Every credit of every top, newest first."""
    store = script_utils.read_json_object(review_credit.credit_store_path())
    credits = []
    for rows in store.values():
        if isinstance(rows, list):
            credits.extend(parse_top(rows))

    credits.sort(key=lambda credit: credit.at, reverse=True)
    return credits


def merge_base_fits(repo, merge_base, target):
    """Whether the credit's merge base exists in `repo` and is an ancestor of `target`."""
    known = script_utils.git_output(repo, "rev-parse", "--verify", "--quiet", f"{merge_base}^{{commit}}")
    if not known:
        return False

    return script_utils.is_ancestor(repo, merge_base, target)


def window_of(credit):
    previous = credit.previous_at.replace(microsecond=0) if credit.previous_at else None
    return Window(previous, credit.at.replace(microsecond=0))


def in_window(row, window):
    moment = row[SECOND_KEY]
    if window.start is not None and moment <= window.start:
        return False

    return moment <= window.end


def on_branch(row, repo_name, branch):
    return row.get("repo") == repo_name and row.get("branch") == branch


def credit_runs(credit, runs, repo_name, branch):
    """None when the credit is not proven to belong to the branch; else its run rows on the branch, in its window."""
    window = window_of(credit)
    own = [row for row in runs if row.get("session") == credit.by]
    candidates = runs
    if own:
        until_credit = [row for row in own if row[SECOND_KEY] <= window.end]
        if not until_credit:
            return None

        newest = max(until_credit, key=lambda row: row[SECOND_KEY])
        if not on_branch(newest, repo_name, branch):
            return None

        candidates = own

    found = [row for row in candidates if on_branch(row, repo_name, branch) and in_window(row, window)]
    if not own and not found:
        return None

    return sorted(found, key=lambda row: row[SECOND_KEY])


def lookup(repo, branch, before, line_commit=None):
    """The credit escape-row fields for a defect on `branch` seen at `before`, a zoned datetime; the credit's merge
    base must be an ancestor of `line_commit` (HEAD when None)."""
    target = line_commit or "HEAD"
    repo_name = script_utils.repo_name(repo)
    runs = dated_rows(RUN_KIND)
    for credit in stored_credits():
        if credit.at >= before:
            continue

        if not merge_base_fits(repo, credit.merge_base, target):
            continue

        found = credit_runs(credit, runs, repo_name, branch)
        if found is None:
            continue

        run_ids = [row["run_id"] for row in found if row.get("run_id")]
        if not run_ids:
            return {"credit_at": credit.at_text, "failed": ["run_id"]}

        return {"credit_at": credit.at_text, "run_id": run_ids}
    return dict(PRE_CREDIT)


def credit_window(credit_at):
    """The Window of the stored credit written at `credit_at`; open at the start when the store no longer holds it."""
    for credit in stored_credits():
        if credit.at_text == credit_at:
            return window_of(credit)

    return Window(None, whole_second(credit_at))


def credited_runs(credit):
    """The run rows `lookup` named in `credit`."""
    wanted = set(credit.get("run_id", []))
    return [row for row in dated_rows(RUN_KIND) if row.get("run_id") in wanted]


def window_findings(repo, branch, credit):
    """The newest row per finding of the credited loop: the sessions of its run rows, on `branch`, in its window."""
    sessions = {row.get("session") for row in credited_runs(credit)}
    window = credit_window(credit["credit_at"])
    repo_name = script_utils.repo_name(repo)
    newest = {}
    for index, row in enumerate(dated_rows(FINDING_KIND)):
        if row.get("session") not in sessions or not on_branch(row, repo_name, branch):
            continue

        if not in_window(row, window):
            continue

        newest[row.get("finding_id") or f"row-{index}"] = row
    return list(newest.values())
