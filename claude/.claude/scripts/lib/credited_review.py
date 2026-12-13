"""The review credit an escaped defect got past, and the review runs that earned it.

Run windows use second precision; credit eligibility compares the stored credit timestamp and escape edge at their
available precision. The seed saves the chosen run ids and window so credit replacement cannot change attribution.
"""

import datetime
import pathlib
import sys
from collections import defaultdict
from typing import NamedTuple

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parent)]
import iso_time
import review_credit
import script_utils
from review_findings_file import findings_path

SECOND_KEY = "_second"


class StoredCredit(NamedTuple):
    at_text: str
    at: datetime.datetime
    by: str
    merge_base: str
    previous_at: datetime.datetime | None
    by_label: bool


class Window(NamedTuple):
    """After start (None: open), up to and including end."""

    start: datetime.datetime | None
    end: datetime.datetime


def whole_second(text):
    """The second of an ISO timestamp, or None when the text is not a zoned timestamp."""
    if not isinstance(text, str):
        return None
    try:
        return iso_time.parse_zoned_iso_timestamp(text).replace(microsecond=0)
    except iso_time.IsoTimestampError:
        return None


def parse_top(rows):
    """A worktree top's credits, oldest first, each with the credit before it."""
    parsed = []
    for row in rows:
        at_text, by, merge_base = row["at"], row["by"], row["merge_base"]
        if not all(isinstance(value, str) and value for value in (at_text, by, merge_base)):
            raise ValueError("at, by and merge_base must be nonempty strings")
        moment = iso_time.parse_zoned_iso_timestamp(at_text)
        label = review_credit.is_credit_label(row)
        parsed.append(StoredCredit(at_text, moment, by, merge_base, None, label))
    parsed.sort(key=lambda credit: credit.at)

    previous = None
    for credit in parsed:
        yield credit._replace(previous_at=previous)
        previous = credit.at


def stored_credits():
    """Every credit of every top, newest first; raises on a damaged store."""
    store = script_utils.read_json_object(review_credit.credit_store_path(), strict=True)
    credits = []
    for top, rows in store.items():
        if not isinstance(rows, list):
            raise ValueError(f"{top}: expected a list of credits")
        try:
            credits.extend(parse_top(rows))
        except (ValueError, KeyError, TypeError, AttributeError) as error:
            raise ValueError(f"{top}: invalid credit: {error}") from error
    return sorted(credits, key=lambda credit: credit.at, reverse=True)


def merge_base_fits(repo, merge_base, target):
    known = script_utils.git_output(repo, "rev-parse", "--verify", "--quiet", f"{merge_base}^{{commit}}")
    if not known:
        return False

    ancestry = script_utils.run_git(repo, "merge-base", "--is-ancestor", merge_base, target)
    if ancestry.returncode not in (0, 1):
        detail = ancestry.stderr.strip() or f"exit {ancestry.returncode}"
        raise script_utils.GitCallError(f"cannot check ancestry from {merge_base} to {target}: {detail}")
    return ancestry.returncode == 0


def window_of(credit):
    previous = credit.previous_at.replace(microsecond=0) if credit.previous_at else None
    return Window(previous, credit.at.replace(microsecond=0))


def in_window(row, window):
    moment = row[SECOND_KEY]
    return moment <= window.end and (window.start is None or moment > window.start)


class ReviewRows:
    """One read of the review-findings stream, shared by all lookups and miss reasons in a command."""

    def __init__(self, repo):
        self.repo_name = script_utils.repo_name(repo)
        self.runs_by_session = defaultdict(list)
        self.runs_by_branch = defaultdict(list)
        self.runs_by_id = {}
        self.findings_by_branch = defaultdict(list)
        self.findings_by_id = {}
        self.problem = None
        path = findings_path()
        if not path.is_absolute():
            path = repo / path
        try:
            rows = script_utils.read_jsonl(path, strict_read=True)
        except OSError as error:
            self.problem = f"{path}: {error}"
            return
        for row in rows:
            self.index_row(row)

    def index_row(self, row):
        branch = row.get("branch")
        moment = whole_second(row.get("date"))
        if row.get("kind") == "run" and moment is not None:
            run = {**row, SECOND_KEY: moment}
            self.runs_by_session[row.get("session")].append(run)
            if row.get("repo") == self.repo_name:
                self.runs_by_branch[branch].append(run)
                self.runs_by_id[(branch, row.get("run_id"))] = run
        if row.get("kind") == "finding" and row.get("repo") == self.repo_name:
            if row.get("finding_id"):
                self.findings_by_id[(branch, row["finding_id"])] = row
            if moment is not None:
                self.findings_by_branch[branch].append({**row, SECOND_KEY: moment})

    def credit_runs(self, credit, branch):
        """None when the credit cannot be tied to the branch; otherwise the runs in its window."""
        window = window_of(credit)
        own = self.runs_by_session.get(credit.by, [])
        candidates = self.runs_by_branch.get(branch, [])
        if own:
            until_credit = [row for row in own if row[SECOND_KEY] <= window.end]
            if not until_credit:
                return None
            newest = max(until_credit, key=lambda row: row[SECOND_KEY])
            if (newest.get("repo"), newest.get("branch")) != (self.repo_name, branch):
                return None
            candidates = [row for row in own if row.get("repo") == self.repo_name and row.get("branch") == branch]
        elif not credit.by_label:
            return None

        found = [row for row in candidates if in_window(row, window)]
        if not own and not found:
            return None
        return sorted(found, key=lambda row: row[SECOND_KEY])

    def credited_runs(self, branch, run_ids):
        return [self.runs_by_id[(branch, run_id)] for run_id in run_ids if (branch, run_id) in self.runs_by_id]

    def window_findings(self, branch, credit, runs):
        """The latest finding rows from the credited sessions within the selected run window."""
        sessions = {row.get("session") for row in runs}
        end = iso_time.parse_zoned_iso_timestamp(credit["credit_at"]).replace(microsecond=0)
        window = Window(whole_second(credit.get("window_start")), end)
        newest = {}
        for index, row in enumerate(self.findings_by_branch.get(branch, [])):
            if row.get("session") in sessions and in_window(row, window):
                newest[row.get("finding_id") or f"row-{index}"] = row
        return list(newest.values())


class CreditLookup:
    def __init__(self, repo, rows):
        self.repo = repo
        self.rows = rows
        self.credits = []
        self.selected = {}
        self.problem = None
        try:
            self.credits = stored_credits()
        except (OSError, ValueError) as error:
            self.problem = f"{review_credit.credit_store_path()}: {error}"

    def lookup(self, branch, before, line_commit):
        key = (branch, before, line_commit)
        if key not in self.selected:
            self.selected[key] = self.select(branch, before, line_commit)
        return self.selected[key]

    def select(self, branch, before, line_commit):
        if self.problem:
            return {"failed": ["credit"], "problem": self.problem}
        target = line_commit or "HEAD"
        if not script_utils.git_output(self.repo, "rev-parse", "--verify", "--quiet", f"{target}^{{commit}}"):
            return {"failed": ["credit"], "problem": f"cannot resolve attribution commit {target} in {self.repo}"}
        try:
            return self.select_for_target(branch, before, target)
        except (script_utils.GitCallError, OSError) as error:
            return {"failed": ["credit"], "problem": str(error)}

    def select_for_target(self, branch, before, target):
        for credit in self.credits:
            if credit.at >= before or not merge_base_fits(self.repo, credit.merge_base, target):
                continue
            if self.rows.problem:
                return {"failed": ["credit", "run_id"], "problem": self.rows.problem}
            runs = self.rows.credit_runs(credit, branch)
            if runs is not None:
                return credit_fields(credit, runs)
        return {"pre_credit": True}


def credit_fields(credit, runs):
    fields = {"credit_at": credit.at_text}
    if credit.previous_at is not None:
        fields["window_start"] = credit.previous_at.isoformat()
    run_ids = [row["run_id"] for row in runs if row.get("run_id")]
    if run_ids:
        fields["run_id"] = run_ids
    else:
        fields["failed"] = ["run_id"]
        fields["problem"] = f"credit {credit.at_text} has no run ids in its window"
    return fields


def lookup(repo, branch, before, line_commit=None):
    """Look up one defect's credit. Batch callers share a CreditLookup instead."""
    root = pathlib.Path(repo)
    return CreditLookup(root, ReviewRows(root)).lookup(branch, before, line_commit)
