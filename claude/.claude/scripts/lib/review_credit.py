#!/usr/bin/env python3
"""Harness-agnostic review credit keyed by merge-base code-path fingerprint.

One contract shared by push checks, merge_gate.py, Claude Code, and Antigravity (`agy`).
A review records the SHA-256 fingerprint (`reviewed_tree.tree_fingerprint`) of code paths against
`merge-base(base_ref, HEAD)`, excluding `.claude/notes-paths`, `docs/**/*.md`, and `docs/changes/`.

Because the diff is taken against `merge-base(base_ref, HEAD)`:
  - A clean merge of `base_ref` advances the merge-base and leaves the code-path diff identical -> credit holds.
  - A hand edit inside a merge commit or any new code commit changes the diff -> credit is void.
  - A post-review doc, plan, or change-note commit touches only excluded paths -> credit holds.

State: `$TOOLKIT_STATE_DIR/review-credit.json` when set, else `~/.claude/state/review-gate/credits.json`.

CLI:
  review_credit.py record <repo> [--base REF] [--open-asks N] [--by LABEL] [--committed]
  review_credit.py check  <repo> [--base REF] [--require-no-open-asks] [--worktree]
"""
import argparse
import datetime
import json
import os
import pathlib
import sys
from typing import NamedTuple

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parent)]
import file_lock
import iso_time
import notes_paths
import reviewed_tree
import script_utils

STATE_DIR_ENV = "TOOLKIT_STATE_DIR"
CREDIT_FILE_NAME = "credits.json"
ALT_CREDIT_FILE_NAME = "review-credit.json"
CREDIT_LIMIT = 50
GIT_TIMEOUT_SECONDS = reviewed_tree.GIT_TIMEOUT_SECONDS
LOCK_TIMEOUT_SECONDS = reviewed_tree.LOCK_TIMEOUT_SECONDS
DEFAULT_EXCLUDE_PREFIXES = ("docs/changes/",)
FALLBACK_BASE_REFS = ("origin/master", "origin/main", "master", "main")

CREDIT_NO_RECORD = "no-record"
CREDIT_MATCHED = "matched"
CREDIT_OPEN_ASKS = "open-asks"
CREDIT_CHANGED = "changed"


class ReviewCreditError(Exception):
    """Git or fingerprint failure while computing review credit."""


class CreditFingerprint(NamedTuple):
    """Code-path fingerprint of a repo against the merge-base of a base ref."""
    top: str
    base_ref: str
    merge_base: str
    fingerprint: str


class CreditCheck(NamedTuple):
    """Result of checking a repo against recorded review credits."""
    status: str
    record: dict | None
    problem: str | None


def credit_store_path():
    """Path to the review-credit JSON store."""
    override = os.environ.get(STATE_DIR_ENV)
    if override:
        return pathlib.Path(override).expanduser() / ALT_CREDIT_FILE_NAME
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
    base_commit = script_utils.git_output(top, "merge-base", base_ref, tip, timeout=timeout)
    return base_commit or None


def code_fingerprint(repo_dir, base_ref, *, target="HEAD", exclude_prefixes=DEFAULT_EXCLUDE_PREFIXES,
                     timeout=GIT_TIMEOUT_SECONDS):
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
    notes_entries = notes_paths.reported_notes_list(top, "review-credit", timeout=timeout)
    try:
        tree_hash = reviewed_tree.tree_fingerprint(
            top,
            base=merge_base,
            timeout=timeout,
            notes_entries=notes_entries,
            target=target,
            exclude_prefixes=exclude_prefixes,
        )
    except reviewed_tree.TreeFingerprintError:
        return None
    return CreditFingerprint(str(top), base_ref, merge_base, tree_hash)


def _load_store(store_path):
    raw = script_utils.read_json_object(store_path)
    return raw if isinstance(raw, dict) else {}


def _utc_now_text():
    return iso_time.utc_millisecond_text(datetime.datetime.now(datetime.timezone.utc))


def whole_branch_base_ref(top, base_ref, timeout=GIT_TIMEOUT_SECONDS):
    """The ref a credit is recorded against for a review measured from `base_ref`: the default base ref when the
    review started at or before the branch's merge-base with it (a whole-branch review, so a later clean merge of
    the base keeps the credit), else `base_ref` itself, so a narrower review never credits the commits before it."""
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


def write_credit(repo_dir, *, base_ref=None, open_asks=0, by="review", target=None,
                  timeout=GIT_TIMEOUT_SECONDS):
    """Record a merge-base code-path review credit for `repo_dir`. Returns the written record, or None."""
    top = script_utils.repo_root(repo_dir, timeout=timeout)
    if top is None:
        return None
    top = top.resolve()
    resolved_base = whole_branch_base_ref(top, base_ref, timeout=timeout)
    if not resolved_base:
        return None
    computed = code_fingerprint(top, resolved_base, target=target, timeout=timeout)
    if computed is None:
        return None

    record = {
        "at": _utc_now_text(),
        "base_ref": computed.base_ref,
        "by": by,
        "fingerprint": computed.fingerprint,
        "merge_base": computed.merge_base,
        "open_asks": int(open_asks),
    }
    store_path = credit_store_path()
    store_path.parent.mkdir(parents=True, exist_ok=True)
    with file_lock.hold_exclusive(store_path.with_suffix(".lock"), LOCK_TIMEOUT_SECONDS):
        store = _load_store(store_path)
        existing = store.get(computed.top)
        rows = [row for row in existing if isinstance(row, dict)] if isinstance(existing, list) else []
        rows = [
            row for row in rows
            if not (row.get("base_ref") == computed.base_ref and row.get("fingerprint") == computed.fingerprint)
        ]
        store[computed.top] = [*rows, record][-CREDIT_LIMIT:]
        script_utils.write_text_atomically(store_path, json.dumps(store, indent=2, sort_keys=True) + "\n")
    return record


def _matching_record(top, rows, *, base_ref=None, target="HEAD", timeout=GIT_TIMEOUT_SECONDS):
    """Newest record in `rows` whose fingerprint matches `code_fingerprint(top, ref, target=target)`."""
    cache = {}
    for row in reversed(rows):
        if not isinstance(row, dict):
            continue
        ref = base_ref or row.get("base_ref")
        expected = row.get("fingerprint")
        if not isinstance(ref, str) or not isinstance(expected, str):
            continue
        stored_merge_base = row.get("merge_base")
        measured_elsewhere = not base_ref and isinstance(stored_merge_base, str)
        if measured_elsewhere and not script_utils.is_ancestor(top, stored_merge_base, target, timeout=timeout):
            continue
        if ref not in cache:
            cache[ref] = code_fingerprint(top, ref, target=target, timeout=timeout)
        computed = cache[ref]
        if computed is not None and computed.fingerprint == expected:
            return row
    return None


def check_credit(repo_dir, *, base_ref=None, target="HEAD", require_no_open_asks=False,
                 timeout=GIT_TIMEOUT_SECONDS):
    """Check whether `repo_dir` has a matching merge-base code-path review credit."""
    top = script_utils.repo_root(repo_dir, timeout=timeout)
    if top is None:
        return CreditCheck(CREDIT_NO_RECORD, None, "not a git repository")
    top = top.resolve()
    store = _load_store(credit_store_path())
    rows = store.get(str(top))
    if not isinstance(rows, list) or not rows:
        return CreditCheck(CREDIT_NO_RECORD, None, "no review credit recorded for this repo")

    matched = _matching_record(top, rows, base_ref=base_ref, target=target, timeout=timeout)
    if matched is None:
        return CreditCheck(CREDIT_CHANGED, None, "code paths changed since the last recorded review")

    open_asks = matched.get("open_asks", 0)
    if require_no_open_asks and isinstance(open_asks, int) and open_asks > 0:
        return CreditCheck(CREDIT_OPEN_ASKS, matched, f"recorded review still has {open_asks} open ask(s)")
    return CreditCheck(CREDIT_MATCHED, matched, None)


def _build_parser():
    parser = argparse.ArgumentParser(description="Record or check harness-agnostic merge-base review credit.")
    sub = parser.add_subparsers(dest="command", required=True)

    rec = sub.add_parser("record", help="Record review credit for a repo.")
    rec.add_argument("repo", help="Path inside the git repository.")
    rec.add_argument("--base", default=None, help="Base ref (default: origin/HEAD or master/main).")
    rec.add_argument("--open-asks", type=int, default=0, help="Count of open asks at review end.")
    rec.add_argument("--by", default="review", help="Label of the writer (e.g. review-core, agy, claude).")
    rec.add_argument("--committed", action="store_true", help="Fingerprint HEAD instead of the working tree.")

    chk = sub.add_parser("check", help="Check whether a repo's code paths match a recorded review credit.")
    chk.add_argument("repo", help="Path inside the git repository.")
    chk.add_argument("--base", default=None, help="Override base ref to measure merge-base from.")
    chk.add_argument("--require-no-open-asks", action="store_true", help="Fail when open_asks > 0.")
    chk.add_argument("--worktree", action="store_true", help="Fingerprint the working tree instead of HEAD.")
    return parser


def main(argv=None):
    args = _build_parser().parse_args(argv)
    if args.command == "record":
        target = "HEAD" if args.committed else None
        recorded = write_credit(args.repo, base_ref=args.base, open_asks=args.open_asks, by=args.by, target=target)
        if recorded is None:
            print(json.dumps({"recorded": False}))
            return 1
        print(json.dumps({"recorded": True, "credit": recorded}, sort_keys=True))
        return 0

    target = None if args.worktree else "HEAD"
    result = check_credit(args.repo, base_ref=args.base, target=target,
                          require_no_open_asks=args.require_no_open_asks)
    payload = {"status": result.status, "problem": result.problem, "credit": result.record}
    print(json.dumps(payload, sort_keys=True))
    return 0 if result.status == CREDIT_MATCHED else 1


if __name__ == "__main__":
    raise SystemExit(main())
