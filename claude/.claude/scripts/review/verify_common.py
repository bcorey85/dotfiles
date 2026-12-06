"""Shared helpers for verify-prep and verify-log: git, plan/ticket parsing, the review signal, the saved run context."""
import functools
import json
import os
import pathlib
import shutil
import sys
import typing

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parent / folder) for folder in (".", "../lib")]
import branch_ci
import ci_run
import full_check_base
import full_check_receipt
import ledger_cli
import plan_format
import reviewed_tree
import script_utils

TOOLKIT_DIR = pathlib.Path(__file__).resolve().parents[2]
STATE_ROOT = pathlib.Path.home() / ".claude" / "state"
REVIEW_MARKER = "verify-branch"
REVIEW_GATE = "code-reviewer"
# The saved-context key verify-log writes on a --asks-ruled run that prints CLEAN:
# the tree on which the user ruled on the open review asks.
REVIEW_ASKS_RULED_TREE = "reviewAsksRuledTree"
# The saved-context keys verify-log writes for the tree a branch review logged and for the asks it left open.
REVIEW_LOGGED_TREE = "reviewLoggedTree"
REVIEW_ASKS = "reviewAsks"
# review_ran's reason when the ledger lists branch reviews on other trees only; review_state reads it to tell that
# case from "no branch review logged".
TREE_DIFFERS_REASON = "the tree differs from the one reviewed"
COVERED_BY_COMMIT_REVIEW_REASON = "branch review logged on an earlier tree; a converged /review covers this tree"


class VerifyError(Exception):
    """A loud, expected failure: message to stderr, exit code `code`."""

    def __init__(self, message, code=2):
        super().__init__(message)
        self.code = code


run = functools.partial(script_utils.run_or_raise, error_type=VerifyError)
# Folders whose files never make a logged branch review stale: a change note records the work, it is not the work.
# Only the folder named here is neutral; a change to any other path, docs/ or not, changes the fingerprint.
REVIEW_NEUTRAL_FOLDERS = ("docs/changes/",)
tree_fingerprint = functools.partial(reviewed_tree.tree_fingerprint, error_type=VerifyError,
                                     exclude_prefixes=REVIEW_NEUTRAL_FOLDERS)


def script_path(env_name, installed_relative):
    return os.environ.get(env_name) or str(TOOLKIT_DIR / installed_relative)


# ---------- markdown parsing ----------

def raising_verify_error(plan_reader):
    """The reader, with the PlanFormatError it raises raised as a VerifyError."""
    @functools.wraps(plan_reader)
    def read(*args):
        try:
            return plan_reader(*args)
        except plan_format.PlanFormatError as error:
            raise VerifyError(str(error)) from error
    return read


parse_criteria_file = raising_verify_error(plan_format.parse_criteria_file)


@raising_verify_error
def branch_ticket_criteria(ticket_text, ticket_name="ticket", criteria_entries=None):
    """The ticket's criteria, labelled `Ticket #n`. A ticket with no Acceptance, Requirements or Done when heading
    (criteria under topical headings) takes `criteria_entries` instead (the non-manual entries parsed from
    acceptance-criteria.md), each labelled by its id; with no entries it raises the missing-heading error."""
    try:
        return plan_format.ticket_criteria(ticket_text, ticket_name)
    except plan_format.NoCriteriaHeadingError:
        if not criteria_entries:
            raise
        return criteria_entries_as_labelled(criteria_entries)


def criteria_entries_as_labelled(criteria_entries):
    """The criteria-file entries as ticket-shaped entries, each labelled by its id."""
    return [{"number": number, "label": entry["id"], "text": entry["text"]}
            for number, entry in enumerate(criteria_entries, 1)]


def branch_criteria_entries(ticket_text, ticket_name, criteria_entries, criteria_name):
    """The labelled criteria of a run. `ticket_text` None (plan-only run) takes the criteria file's non-manual entries,
    each labelled by its id, and raises when there are none; otherwise branch_ticket_criteria."""
    if ticket_text is None:
        if not criteria_entries:
            raise VerifyError(f"{criteria_name} holds no criterion outside its manual-only section")
        return criteria_entries_as_labelled(criteria_entries)
    return branch_ticket_criteria(ticket_text, ticket_name, criteria_entries)


@raising_verify_error
def branch_criteria_owner(ticket_path, plan_path):
    """Who owns the criteria: plan_format.criteria_owner's record for the ticket. With no ticket (plan-only run) the
    record is plan_format.plan_criteria_owner's for the plan."""
    if ticket_path is None:
        return plan_format.plan_criteria_owner(plan_path)
    return plan_format.criteria_owner(ticket_path)


def ticket_label(ticket):
    """The ticket as printed: its path, or `none (plan-only)` when the run has no ticket."""
    return ticket if ticket else "none (plan-only)"


@raising_verify_error
def branch_ticket_comments(ticket_text, ticket_name="ticket"):
    """The ticket's comments, labelled `Comment #n`."""
    return plan_format.ticket_comments(ticket_text, ticket_name)


@raising_verify_error
def manual_items(plan_text, name):
    """Unchecked Manual Verification items in a plan, tagged human-only from the heading or the item.

    The items of a phase moved to another ticket (`[-]` in Phase Status) are not listed: this branch does not owe them.
    The section grammar is plan_format's; a line it does not parse, and a moved line with no ticket key or no Plan
    Deviations line, raise VerifyError with `name:line`."""
    parsed = plan_format.manual_verification(plan_text, name)
    moved_ids = {entry["number"] for entry in plan_format.moved_phases(plan_text, name)}
    return [{"text": item["text"], "humanOnly": item["humanOnly"]} for item in parsed
            if not item["checked"] and item["phase"] not in moved_ids]


@raising_verify_error
def moved_phase_notes(plan_text, name):
    """One line per phase moved to another ticket: `Phase <id> moved to <KEY>`, with the count of its unchecked Manual
    Verification items, which move with it. [] when no phase is moved."""
    parsed = plan_format.manual_verification(plan_text, name)
    moved_entries = plan_format.moved_phases(plan_text, name)
    notes = []
    for entry in moved_entries:
        unchecked = sum(1 for item in parsed if item["phase"] == entry["number"] and not item["checked"])
        notes.append(f"Phase {entry['number']} moved to {entry['movedTo']}: {unchecked} unchecked Manual Verification "
                     "item(s) go with it")
    return notes


# ---------- git ----------

def repo_top(cwd, timeout=None):
    """The repo top level as a resolved path. Raises VerifyError outside a repository."""
    top = script_utils.repo_root(cwd, timeout=timeout)
    if top is None:
        raise VerifyError("not inside a git repository")
    return top.resolve()


DEFAULT_BASE_REFS = ("origin/master", "origin/main", "master", "main")


def find_base(top, override=None):
    """(ref, mergeBaseSha). An explicit override wins; otherwise origin/master, origin/main, master, main, then the
    remote's default branch (origin/HEAD)."""
    if override:
        refs = [override]
    else:
        refs = list(DEFAULT_BASE_REFS)
        remote_default = script_utils.remote_default_branch(top, VerifyError)
        if remote_default and remote_default not in refs:
            refs.append(remote_default)
    for ref in refs:
        done = run(["git", "merge-base", "HEAD", ref], cwd=top)
        if done.returncode == 0 and done.stdout.strip():
            return ref, done.stdout.strip()
    tried = list(refs)
    if not override and len(refs) == len(DEFAULT_BASE_REFS):
        tried.append("origin/HEAD (not set)")
    raise VerifyError(f"no base found (tried {', '.join(tried)}); pass --base <ref>")


def require_branch(top, timeout=None):
    branch = script_utils.current_branch(top, timeout=timeout)
    if not branch:
        raise VerifyError("detached HEAD: check out the branch")
    return branch


def review_ran(repo, branch, fingerprint):
    """(ran, reason). A branch-exit code-reviewer run row that verify-log wrote (it carries REVIEW_MARKER and a tree
    fingerprint) counts when its fingerprint equals `fingerprint`. `ledger yield --review-trees` lists the
    fingerprints of the checkout the process runs in, so `repo` and `branch` come from that checkout. Raises
    ledger_cli.LedgerUnreadError when the ledger is not installed, stays busy after the shared wait, or fails."""
    try:
        listed = ledger_cli.read_ledger(["yield", "--review-trees"])
    except OSError as error:
        raise ledger_cli.LedgerUnreadError(f"ledger yield --review-trees: cannot run ledger: {error}") from error

    if listed.returncode != 0:
        raise ledger_cli.LedgerUnreadError(
            f"ledger yield --review-trees: {ledger_cli.ledger_failure_reason(listed)}")

    trees = listed.stdout.splitlines()[1:]
    if not trees:
        return False, f"no {REVIEW_GATE} branch-exit run row from verify-log for {repo}@{branch}"
    if fingerprint in trees:
        return True, f"{REVIEW_GATE} run row in the ledger, tree unchanged since"
    return False, TREE_DIFFERS_REASON


def review_records_read(review):
    """The phrase naming the records that decided the review when the ledger was unread."""
    if review.get("coveredByCommitReview"):
        return "this checkout's record and the shared reviewed record"
    return "this checkout's record"


def review_state(repo, branch, fingerprint, logged_tree, top):
    """{"read", "ran", "reason"} for the context's `review`. read is True when the ledger answered. When it gives no
    answer (not installed, busy or failing), read is False, and the review counts as ran only when verify-log logged
    one for this same tree from this branch's saved context (`logged_tree` is the fingerprint it saved there).
    A branch review logged on an earlier tree (a ledger row for this branch on another tree, or, with the ledger
    unread, a saved `logged_tree`) also counts when a converged /review covers the work tree's uncommitted change
    against HEAD, or, on a tree with no change against HEAD, the last commit's change against HEAD~1 (not when HEAD
    is a merge; reviewed_tree.shared_record_covers); a converged review with no branch review logged earlier does
    not. That case adds "coveredByCommitReview": True, so the asks the earlier branch review left open stay open."""
    try:
        ran, reason = review_ran(repo, branch, fingerprint)
    except ledger_cli.LedgerUnreadError as error:
        logged_here = logged_tree == fingerprint
        if not logged_here and logged_tree and reviewed_tree.shared_record_covers(top):
            return {"read": False, "ran": True, "reason": f"{error}; {COVERED_BY_COMMIT_REVIEW_REASON}",
                    "coveredByCommitReview": True}
        record = ("verify-log logged a review of this tree from this checkout" if logged_here
                  else "no review of this tree was logged from this checkout")
        return {"read": False, "ran": logged_here, "reason": f"{error}; {record}"}
    if not ran and reason == TREE_DIFFERS_REASON and reviewed_tree.shared_record_covers(top):
        return {"read": True, "ran": True, "reason": COVERED_BY_COMMIT_REVIEW_REASON, "coveredByCommitReview": True}
    return {"read": True, "ran": ran, "reason": reason}


def _github_run_result(run_row, passed):
    run_id_str = str(run_row["databaseId"])
    run_sha = run_row["headSha"]
    status = str(run_row.get("status") or "")
    conclusion = str(run_row.get("conclusion") or "")
    if passed:
        return {"valid": True, "passed": True, "source": "github", "runId": run_id_str,
                "status": status, "conclusion": conclusion,
                "reason": f"GitHub run {run_id_str} passed on {run_sha[:10]}"}
    state_label = conclusion or status or "unknown"
    return {"valid": False, "passed": False, "source": "github", "runId": run_id_str,
            "status": status, "conclusion": conclusion,
            "reason": f"GitHub run {run_id_str} is {state_label} on {run_sha[:10]}"}


def _matching_workflow_runs(top, runs):
    sha_matches = {}
    newest_by_workflow = {}
    for run_row in runs:
        if not isinstance(run_row, dict):
            continue
        run_sha = run_row.get("headSha")
        run_id = run_row.get("databaseId")
        if not isinstance(run_sha, str) or not run_sha or run_id is None:
            continue
        if run_sha not in sha_matches:
            tree = full_check_receipt.notes_free_tree(top, run_sha)
            sha_matches[run_sha] = tree == reviewed_tree.NO_CHANGE_FINGERPRINT
        if not sha_matches[run_sha] or str(run_row.get("conclusion") or "") == branch_ci.SKIPPED:
            continue
        workflow = run_row.get("workflowName") or run_row.get("name") or str(run_id)
        newest_by_workflow.setdefault(workflow, run_row)
    return list(newest_by_workflow.values())


def _github_full_check_state(top):
    """GitHub Actions full-check state for `top` when `gh` reports runs on HEAD or on a commit that differs from the
    current work tree only in notes paths; None when `gh` is absent, fails, or reports no matching run. Passes only
    when every workflow with an unskipped run on a matching commit succeeded."""
    if shutil.which("gh") is None:
        return None
    branch = script_utils.current_branch(top)
    if not branch:
        return None
    runs, why = ci_run.read_gh_json(
        top,
        ["run", "list", "--branch", branch, "--limit", str(branch_ci.RUN_LIMIT), "--json",
         "databaseId,status,conclusion,headSha,name,workflowName"],
        ci_run.GH_TIMEOUT_SECONDS,
    )
    if why or not isinstance(runs, list):
        return None
    workflows = _matching_workflow_runs(top, runs)
    if not workflows:
        return None
    failed = [row for row in workflows
              if row.get("status") == branch_ci.COMPLETED and row.get("conclusion") not in ("", branch_ci.SUCCESS)
              and row.get("conclusion") not in branch_ci.NO_VERDICT_CONCLUSIONS]
    if failed:
        return _github_run_result(failed[0], passed=False)
    not_passed = [row for row in workflows
                  if not (row.get("status") == branch_ci.COMPLETED and row.get("conclusion") == branch_ci.SUCCESS)]
    if not_passed:
        return _github_run_result(not_passed[0], passed=False)
    return _github_run_result(workflows[0], passed=True)


def full_check_state(top):
    """{"valid", "reason", ...} for the context's `fullCheck`: valid is True when a local full-check receipt
    (written only by review/full_check.py) or a passing GitHub Actions run covers the work tree at `top`. A
    `not run (CI)` receipt defers to GitHub rather than short-circuiting as valid."""
    problem, finished = full_check_receipt.latest_receipt(top)
    if problem is None and finished.get("result") != full_check_base.NOT_RUN_CI:
        return {"valid": True, "reason": f"latest full check: {finished['result']}"}
    github = _github_full_check_state(top)
    if github is not None:
        return github
    if problem is None:
        return {"valid": False, "reason": f"latest full check: {finished['result']}"}
    return {"valid": False, "reason": problem}


def context_path(repo, branch):
    state_dir = pathlib.Path(os.environ.get("VERIFY_STATE_DIR") or STATE_ROOT / "verify-branch")
    return script_utils.state_file_path(state_dir, f"{repo}-{branch}", ".json")


def save_context(path, context):
    path.parent.mkdir(parents=True, exist_ok=True)
    script_utils.write_text_atomically(path, json.dumps(context, indent=1))


def load_context(path):
    if not path.is_file():
        raise VerifyError(f"no verify-prep context at {path}; run verify-prep first")
    return json.loads(path.read_text())


def context_fingerprint(context, top, timeout=None):
    """The fingerprint of the tree at `top` as a saved context measures it. Every reader of a context hashes through
    here, so the logged value and the value checked later cannot drift apart."""
    # A context saved before notes entries were stored has no key: it fingerprints as it did then.
    return tree_fingerprint(top, context["mergeBase"], context["excludeRel"], timeout=timeout,
                            notes_entries=context.get("notesEntries"))


class BranchCredit(typing.NamedTuple):
    """covers: a logged branch review credits the tree. problem: why the saved record could not be read (None when it
    was read), for the caller to report under its own name. merge_base: the base the credited review measured from
    (None when the saved context holds none)."""
    covers: bool
    problem: str | None = None
    merge_base: str | None = None


def branch_review_covers(repo_dir, timeout=None):
    """A BranchCredit: covers is True when verify-log logged a branch review of the tree at repo_dir as it stands and
    left no ask open. The saved context is the record: its `top` is this checkout, its `reviewLoggedTree` equals the
    fingerprint computed now, and its `reviewAsks` is empty or `reviewAsksRuledTree` equals the logged tree
    (saved by a verify-log --asks-ruled run that printed CLEAN). Fails closed: no repo, a detached HEAD or no
    saved context is `covers` False with no problem; a bad context or a failed fingerprint is False with
    `problem` set, so the caller keeps asking for a review and can print the problem. repo_top,
    require_branch and the fingerprint's git calls may each run `timeout` seconds;
    repo_name keeps its own 10 s limit. A git call that times out in repo_top or require_branch reads as no repo
    or a detached HEAD, so it is `covers` False with no problem too."""
    try:
        top = repo_top(repo_dir, timeout=timeout)
        branch = require_branch(top, timeout=timeout)
    except VerifyError:
        return BranchCredit(False)

    try:
        path = context_path(script_utils.repo_name(top), branch)
        if not path.is_file():
            return BranchCredit(False)
        context = load_context(path)
        logged_tree = context.get(REVIEW_LOGGED_TREE)
        if context.get("top") != str(top) or not logged_tree:
            return BranchCredit(False)
        ask_open = bool(context.get(REVIEW_ASKS)) and context.get(REVIEW_ASKS_RULED_TREE) != logged_tree
        if ask_open:
            return BranchCredit(False)
        covers = logged_tree == context_fingerprint(context, top, timeout=timeout)
        return BranchCredit(covers, merge_base=context.get("mergeBase"))
    except (VerifyError, OSError, ValueError, KeyError, TypeError) as error:
        return BranchCredit(False, f"verify credit unread: {error}")


def die(error):
    print(f"{pathlib.Path(sys.argv[0]).name}: {error}", file=sys.stderr)
    sys.exit(error.code)
