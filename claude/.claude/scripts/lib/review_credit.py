#!/usr/bin/env python3
"""Harness-agnostic review credit keyed by merge-base code-path fingerprint.

One contract shared by push checks, merge_gate.py, Claude Code, and Antigravity (`agy`).
A review records the SHA-256 fingerprint (`reviewed_tree.tree_fingerprint`) of code paths against
`merge-base(base_ref, HEAD)`, excluding notes paths defined by `notes_paths.py` and `docs/changes/`.

Because the diff is taken against `merge-base(base_ref, HEAD)`:
  - A clean merge of `base_ref` advances the merge-base and leaves the code-path diff identical -> credit holds.
  - A hand edit inside a merge commit or any new code commit changes the diff -> credit is void.
  - A post-review doc, plan, or change-note commit touches only excluded paths -> credit holds.

State: `~/.claude/state/review-gate/credits.json` (`reviewed_tree.review_gate_dir()`).

CLI (neither command writes credit records):
  review_credit.py check  <repo> [--base REF] [--worktree]
  review_credit.py standalone-base <repo>   -> {"base": "<commit>", "reason": "..."}
"""

import argparse
import datetime
import json
import pathlib
import sys
from typing import NamedTuple

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parent)]
import file_lock
import git_calls
import iso_time
import local_check
import merge_free_base
import notes_paths
import reviewed_tree
import script_utils

CREDIT_FILE_NAME = "credits.json"
CREDIT_LIMIT = 50
GIT_TIMEOUT_SECONDS = reviewed_tree.GIT_TIMEOUT_SECONDS
LOCK_TIMEOUT_SECONDS = 5
DEFAULT_EXCLUDE_PREFIXES = ("docs/changes/",)
FALLBACK_BASE_REFS = ("origin/master", "origin/main", "master", "main")

CREDIT_NO_RECORD = "no-record"
CREDIT_MATCHED = "matched"
CREDIT_CHANGED = "changed"
LISTED_UNREVIEWED_BRANCH = "listed-unreviewed-branch"


class ReviewCreditError(Exception):
    """Git or fingerprint failure while computing review credit."""


class CreditFingerprint(NamedTuple):
    """Code-path fingerprint of a repo against the merge-base of a base ref."""

    top: str
    base_ref: str
    merge_base: str
    fingerprint: str


# The step whose review loop records branch credit; a push reminder names it.
BRANCH_CREDIT_STEP = "/close-branch"


class UnreviewedPush(NamedTuple):
    """Whether a push from a repo with no credit row may go: `problem` is None when no code check flags the push,
    else the reason it is flagged for review; `readable` is False when no base ref resolves or the tree cannot be
    fingerprinted; `allowed_by` names the setting that let it go without a code check, such as
    LISTED_UNREVIEWED_BRANCH."""

    problem: str | None
    readable: bool
    allowed_by: str | None = None


class CreditCheck(NamedTuple):
    """Result of checking a repo against recorded review credits."""

    status: str
    record: dict | None
    problem: str | None


def credit_store_path():
    """Path to the review-credit JSON store."""
    return reviewed_tree.review_gate_dir() / CREDIT_FILE_NAME


def _ref_exists(top, ref, timeout=GIT_TIMEOUT_SECONDS):
    verified = script_utils.git_output(top, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}", timeout=timeout)
    return bool(verified)


def default_base_ref(top, timeout=GIT_TIMEOUT_SECONDS):
    """Resolve the branch's default base ref (e.g. `origin/master`), never returning the checked-out local branch."""
    try:
        remote_default = script_utils.remote_default_branch(top, ReviewCreditError)
    except ReviewCreditError:
        remote_default = None
    if remote_default and _ref_exists(top, remote_default, timeout=timeout):
        return remote_default

    current = script_utils.current_branch(top, timeout=timeout)
    for candidate in FALLBACK_BASE_REFS:
        if candidate == current:
            continue
        if _ref_exists(top, candidate, timeout=timeout):
            return candidate
    return None


def compute_merge_base(top, base_ref, target="HEAD", timeout=GIT_TIMEOUT_SECONDS):
    """Merge-base commit of `base_ref` and `target` (or HEAD when target is None), else None."""
    tip = "HEAD" if target is None else target
    base_commit = script_utils.git_output(top, "merge-base", "--", base_ref, tip, timeout=timeout)
    return base_commit or None


def counts_for_credit(path, notes_entries):
    """True when a change to the repo-relative `path` moves the credit fingerprint."""
    return not reviewed_tree.is_excluded_path(path, None, DEFAULT_EXCLUDE_PREFIXES, notes_entries)


def code_fingerprint(
    repo_dir, base_ref, *, target="HEAD", exclude_prefixes=DEFAULT_EXCLUDE_PREFIXES, timeout=GIT_TIMEOUT_SECONDS
):
    """Compute CreditFingerprint of code paths against `merge-base(base_ref, target)`; None when unreadable."""
    top = script_utils.repo_root(repo_dir, timeout=timeout)
    if top is None:
        return None
    top = top.resolve()
    current = script_utils.current_branch(top, timeout=timeout)
    if current and base_ref == current:
        return None
    merge_base = compute_merge_base(top, base_ref, target=target, timeout=timeout)
    if merge_base is None:
        return None
    tree_hash = _code_tree_hash(top, merge_base, target, timeout, exclude_prefixes)
    if tree_hash is None:
        return None
    return CreditFingerprint(str(top), base_ref, merge_base, tree_hash)


def _code_tree_hash(top, base, target, timeout, exclude_prefixes=DEFAULT_EXCLUDE_PREFIXES):
    """The tree_fingerprint of the code paths `target` changes against `base`; None when it cannot be read."""
    notes_entries = notes_paths.reported_notes_list(top, "review-credit", timeout=timeout)
    try:
        return reviewed_tree.tree_fingerprint(
            top,
            base=base,
            timeout=timeout,
            notes_entries=notes_entries,
            target=target,
            exclude_prefixes=exclude_prefixes,
        )
    except reviewed_tree.TreeFingerprintError:
        return None


def changes_code(repo_dir, *, base_ref=None, target="HEAD", timeout=GIT_TIMEOUT_SECONDS):
    """True when `target` (None: the work tree) changes a code path against its merge base with `base_ref` (None:
    the default base ref), False when it changes none, None when no base ref resolves or the tree cannot be
    fingerprinted."""
    top = script_utils.repo_root(repo_dir, timeout=timeout)
    if top is None:
        return None
    top = top.resolve()
    resolved_base = base_ref or default_base_ref(top, timeout=timeout)
    if not resolved_base:
        return None
    computed = code_fingerprint(top, resolved_base, target=target, timeout=timeout)
    if computed is None:
        return None
    return computed.fingerprint != reviewed_tree.NO_CHANGE_FINGERPRINT


def adds_own_code(top, start, base_ref, *, target="HEAD", timeout=GIT_TIMEOUT_SECONDS):
    """True when `target` (None: the work tree) changes a code path against `start` with the newest `base_ref`
    commit that `target` holds merged in, so commits reachable from `base_ref` never count; a conflicted merge leaves
    its markers in, so a hand resolution counts. False when it changes none, None when git cannot read it."""
    merged = start
    if base_ref:
        base_commit = compute_merge_base(top, base_ref, target=target, timeout=timeout)
        if base_commit is None:
            return None
        try:
            finished = script_utils.run_or_raise(
                ["git", "merge-tree", "--write-tree", start, base_commit],
                ReviewCreditError,
                cwd=top,
                check=True,
                ok_codes=(0, 1),
                timeout=timeout,
            )
        except ReviewCreditError:
            return None
        merged = finished.stdout.split("\n", 1)[0]
    fingerprint = _code_tree_hash(top, merged, target, timeout)
    if fingerprint is None:
        return None
    return fingerprint != reviewed_tree.NO_CHANGE_FINGERPRINT


def peeled_heads(top, base_ref, target="HEAD", timeout=GIT_TIMEOUT_SECONDS):
    """Yield, newest first, each commit `target` reaches along first parents by peeling a trailing commit, merge or
    not, that adds no code of its own beyond `base_ref` (adds_own_code), stopping at the first commit `base_ref`
    holds."""
    commit = script_utils.git_output(top, "rev-parse", "--verify", "--quiet", target, timeout=timeout)
    while commit and not script_utils.is_ancestor(top, commit, base_ref, timeout=timeout):
        first_parent = script_utils.git_output(top, "rev-parse", "--verify", "--quiet", f"{commit}^1", timeout=timeout)
        if not first_parent or adds_own_code(top, first_parent, base_ref, target=commit, timeout=timeout) is not False:
            return
        commit = first_parent
        yield commit


def pushes_default_branch(top, remote, branch, timeout=GIT_TIMEOUT_SECONDS):
    """True when `branch` is the default base ref's own branch: it has no branch diff for a review to credit."""
    default_ref = default_base_ref(top, timeout=timeout)
    return bool(default_ref) and default_ref.removeprefix(f"{remote}/") == branch


def unreviewed_push(
    repo_dir, *, remote="origin", base_ref=None, target="HEAD", over_upstream=True, timeout=GIT_TIMEOUT_SECONDS
):
    """The UnreviewedPush decision for a push from a repo with no review credit row. The default branch with no
    `base_ref`, and a push that adds no code, may go. A branch with a `<remote>/<branch>` tracking ref is judged on
    what the push adds over it, leaving out commits reachable from `base_ref` (None: the default base ref); one
    without, or any branch with `over_upstream` False (a pull request), is judged against `base_ref`. A branch the
    repo's `Push without review` entry in the machine-local CLAUDE.local.md lists (lib/local_check.py) may push too,
    but not with `over_upstream` False."""
    top = script_utils.repo_root(repo_dir, timeout=timeout)
    if top is None:
        return UnreviewedPush("no review is recorded and the folder is not a git repository", False)
    top = top.resolve()
    branch = script_utils.current_branch(top, timeout=timeout)
    if branch and not base_ref and pushes_default_branch(top, remote, branch, timeout=timeout):
        return UnreviewedPush(None, True)
    listed_branches = local_check.local_unreviewed_push_branches(top)
    if over_upstream and branch and branch in listed_branches:
        return UnreviewedPush(None, True, LISTED_UNREVIEWED_BRANCH)
    has_upstream = over_upstream and bool(branch) and git_calls.has_tracking_ref(top, remote, branch, timeout=timeout)
    if has_upstream:
        tracking_ref = git_calls.tracking_ref_name(remote, branch)
        landed_ref = base_ref or default_base_ref(top, timeout=timeout)
        adds_code = adds_own_code(top, tracking_ref, landed_ref, target=target, timeout=timeout)
    else:
        adds_code = changes_code(top, base_ref=base_ref, target=target, timeout=timeout)
    if adds_code is None:
        return UnreviewedPush(
            "no review is recorded for this branch and its code change cannot be read: no base ref "
            "resolves, or the tree cannot be fingerprinted; rerun with --base <ref>",
            False,
        )
    if adds_code:
        return UnreviewedPush(
            "no review is recorded for this branch and it changes code against its base: run "
            f"{BRANCH_CREDIT_STEP} before merge",
            True,
        )
    return UnreviewedPush(None, True)


def review_base(repo_dir, timeout=GIT_TIMEOUT_SECONDS):
    """The sha of `merge-base(default base ref, HEAD)`; None with no repo, no default ref or no merge base."""
    top = script_utils.repo_root(repo_dir, timeout=timeout)
    if top is None:
        return None
    top = top.resolve()
    default_ref = default_base_ref(top, timeout=timeout)
    if not default_ref:
        return None
    return compute_merge_base(top, default_ref, timeout=timeout)


def last_reviewed_commit(repo_dir, timeout=GIT_TIMEOUT_SECONDS, *, branch_base=None):
    """The newest first-parent commit between the branch's merge base and HEAD whose tree a recorded credit matches;
    None with no credit row, no merge base or no such commit. `branch_base` is the already resolved merge base."""
    if not credit_rows(repo_dir):
        return None
    base = branch_base or review_base(repo_dir, timeout=timeout)
    if base is None:
        return None
    listed = script_utils.git_output(repo_dir, "rev-list", "--first-parent", f"{base}..HEAD", timeout=timeout)
    for commit in (listed or "").split():
        checked = check_credit(repo_dir, target=commit, timeout=timeout)
        if checked.status == CREDIT_MATCHED:
            return commit
    return None


def standalone_base(repo_dir):
    """(Folded commit, explanation) for a new standalone review, or (None, problem) without a branch base.
    A conflict folding the reviewed commit widens the review to the whole branch. Other fold failures propagate."""
    branch_base = review_base(repo_dir)
    if branch_base is None:
        return None, f"no merge base with the default branch in {repo_dir}"

    reviewed = last_reviewed_commit(repo_dir, branch_base=branch_base)
    fallback = ""
    if reviewed:
        try:
            folded = merge_free_base.merge_free_base(repo_dir, reviewed)
        except merge_free_base.MergeConflictError as error:
            fallback = f"the newest reviewed commit {reviewed} cannot be folded ({str(error).rstrip('.')}); "
        else:
            return folded, f"reviewing every change since {reviewed}, the newest commit whose tree was reviewed."

    folded = merge_free_base.merge_free_base(repo_dir, branch_base)
    return folded, (
        f"{fallback}reviewing every change since {branch_base}, the branch's merge base with the "
        "default branch (the whole branch)."
    )


def credit_rows(repo_dir):
    """The dict rows stored for the repo's top level, oldest first; empty with no repo or no rows."""
    top = script_utils.repo_root(repo_dir, timeout=GIT_TIMEOUT_SECONDS)
    if top is None:
        return []
    store = script_utils.read_json_object(credit_store_path())
    rows = store.get(str(top.resolve()))
    if not isinstance(rows, list):
        return []
    return [row for row in rows if isinstance(row, dict)]


def whole_branch_base_ref(top, base_ref, timeout=GIT_TIMEOUT_SECONDS, default_ref=None):
    """The ref a credit is recorded against for a review measured from `base_ref`: the default base ref when the
    review started at or before the branch's merge-base with it (a whole-branch review, so a later clean merge of
    the base keeps the credit), else `base_ref` itself, so a narrower review never credits the commits before it.
    `default_ref` is the already-resolved default base ref (None: resolved here)."""
    if default_ref is None:
        default_ref = default_base_ref(top, timeout=timeout)
    if not base_ref or not default_ref:
        return base_ref or default_ref
    # A folded base with a later merge of the default ref has several best merge bases; every one must predate
    # the branch start, or the review is narrower than the branch.
    reviewed_from = script_utils.git_output(top, "merge-base", "--all", base_ref, "HEAD", timeout=timeout)
    branch_start = compute_merge_base(top, default_ref, timeout=timeout)
    if not reviewed_from or branch_start is None:
        return base_ref
    for commit in reviewed_from.split():
        if not script_utils.is_ancestor(top, commit, branch_start, timeout=timeout):
            return base_ref
    return default_ref


def is_credit_label(row):
    """Explicit CLI labels and the built-in writers' legacy labels, not arbitrary session ids."""
    by = row["by"]
    if row.get("by_label") is True:
        return True
    return by in {"review", "review-loop", "review-core", "agy", "claude"} or by.startswith("review-driver/")


def write_credit(
    repo_dir, *, base_ref=None, by="review", target=None, review=None, timeout=GIT_TIMEOUT_SECONDS, by_label=False
):
    """Record a merge-base code-path review credit for `repo_dir`. Returns the written record, or None.
    A narrow review stores its merge-base sha as `base_ref`, so the row resolves after git prunes the folded base.
    `review` ({scope, reviewers}) names the loop's scope and the reviewers that ran, an empty list included."""
    top = script_utils.repo_root(repo_dir, timeout=timeout)
    if top is None:
        return None
    top = top.resolve()
    default_ref = default_base_ref(top, timeout=timeout)
    resolved_base = whole_branch_base_ref(top, base_ref, timeout=timeout, default_ref=default_ref)
    if not resolved_base:
        return None
    computed = code_fingerprint(top, resolved_base, target=target, timeout=timeout)
    if computed is None:
        return None

    stored_base_ref = computed.base_ref
    if computed.base_ref != default_ref:
        stored_base_ref = computed.merge_base
    record = {
        "at": iso_time.utc_millisecond_text(datetime.datetime.now(datetime.timezone.utc)),
        "base_ref": stored_base_ref,
        "by": by,
        "fingerprint": computed.fingerprint,
        "merge_base": computed.merge_base,
    }
    if by_label:
        record["by_label"] = True
    if review is not None:
        record["review"] = review
    store_path = credit_store_path()
    store_path.parent.mkdir(parents=True, exist_ok=True)
    with file_lock.hold_exclusive(store_path.with_suffix(".lock"), LOCK_TIMEOUT_SECONDS):
        store = script_utils.read_json_object(store_path)
        existing = store.get(computed.top)
        rows = [row for row in existing if isinstance(row, dict)] if isinstance(existing, list) else []
        rows = [
            row
            for row in rows
            if not (row.get("base_ref") == stored_base_ref and row.get("fingerprint") == computed.fingerprint)
        ]
        store[computed.top] = [*rows, record][-CREDIT_LIMIT:]
        script_utils.write_json_atomically(store_path, store, sort_keys=True)
    return record


def _matching_record(top, rows, *, base_ref=None, target="HEAD", timeout=GIT_TIMEOUT_SECONDS):
    """Newest record in `rows` whose fingerprint matches `code_fingerprint(top, ref, target=target)`."""
    cache = {}
    tip = "HEAD" if target is None else target
    for row in reversed(rows):
        if not isinstance(row, dict):
            continue
        ref = base_ref or row.get("base_ref")
        expected = row.get("fingerprint")
        if not isinstance(ref, str) or not isinstance(expected, str):
            continue
        stored_merge_base = row.get("merge_base")
        measured_elsewhere = not base_ref and isinstance(stored_merge_base, str)
        if measured_elsewhere and not script_utils.is_ancestor(top, stored_merge_base, tip, timeout=timeout):
            continue
        if ref not in cache:
            cache[ref] = code_fingerprint(top, ref, target=target, timeout=timeout)
        computed = cache[ref]
        if computed is not None and computed.fingerprint == expected:
            return row
    return None


def _matching_peeled_record(top, rows, *, base_ref, target, timeout):
    """Newest record that matches the newest of `target`'s peeled_heads with a match, else None."""
    landed_ref = base_ref or default_base_ref(top, timeout=timeout)
    if not landed_ref:
        return None
    for commit in peeled_heads(top, landed_ref, target, timeout):
        matched = _matching_record(top, rows, base_ref=base_ref, target=commit, timeout=timeout)
        if matched is not None:
            return matched
    return None


def check_credit(repo_dir, *, base_ref=None, target="HEAD", timeout=GIT_TIMEOUT_SECONDS):
    """Check whether `repo_dir` has a matching merge-base code-path review credit."""
    top = script_utils.repo_root(repo_dir, timeout=timeout)
    if top is None:
        return CreditCheck(CREDIT_NO_RECORD, None, "not a git repository")
    top = top.resolve()
    rows = credit_rows(top)
    if not rows:
        return CreditCheck(CREDIT_NO_RECORD, None, "no review credit recorded for this repo")

    matched = _matching_record(top, rows, base_ref=base_ref, target=target, timeout=timeout)
    if matched is None and target:
        matched = _matching_peeled_record(top, rows, base_ref=base_ref, target=target, timeout=timeout)
    if matched is None:
        return CreditCheck(CREDIT_CHANGED, None, "code paths changed since the last recorded review")
    return CreditCheck(CREDIT_MATCHED, matched, None)


def _build_parser():
    parser = argparse.ArgumentParser(description="Check review credit or find the diff base for a standalone review.")
    sub = parser.add_subparsers(dest="command", required=True)

    chk = sub.add_parser("check", help="Check whether a repo's code paths match a recorded review credit.")
    chk.add_argument("repo", help="Path inside the git repository.")
    chk.add_argument("--base", default=None, help="Override base ref to measure merge-base from.")
    chk.add_argument("--worktree", action="store_true", help="Fingerprint the working tree instead of HEAD.")
    base = sub.add_parser("standalone-base", help="Print the diff base for a new standalone review as JSON.")
    base.add_argument("repo", help="Path inside the git repository.")
    return parser


def main(argv=None):
    parser = _build_parser()
    args = parser.parse_args(argv)
    if args.command == "standalone-base":
        try:
            base, reason = standalone_base(args.repo)
        except (merge_free_base.MergeConflictError, merge_free_base.MergeBaseGitError, OSError) as error:
            parser.error(str(error))
        if base is None:
            parser.error(f"{reason}; pass an explicit base=<ref> to /review")
        print(json.dumps({"base": base, "reason": reason}))
        return 0

    target = None if args.worktree else "HEAD"
    result = check_credit(args.repo, base_ref=args.base, target=target)
    payload = {"status": result.status, "problem": result.problem, "credit": result.record}
    print(json.dumps(payload, sort_keys=True))
    return 0 if result.status == CREDIT_MATCHED else 1


if __name__ == "__main__":
    raise SystemExit(main())
