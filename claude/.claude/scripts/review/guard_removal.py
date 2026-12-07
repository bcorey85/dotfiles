#!/usr/bin/env python3
"""Guard-removal gate of the review loop: a fix pass that removes a transaction or a lock is put back whole, and the
loop stops for a person. A test runner that wraps each test in a transaction passes with the transaction gone, so the
check cannot show that the code the block wrapped does without it."""

import pathlib
import re
import sys
from collections import Counter

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parent / folder) for folder in (".", "../lib", "../code")]
import change_removal
import script_utils
import source_paths
import stray_guard

# Transaction control and lock words. A bare `transaction` is left out: it is a common model name.
GUARD_WORD = re.compile(
    r"transaction\.(?:atomic|non_atomic_requests|on_commit|commit|rollback|savepoint\w*|begin\w*)"
    r"|(?<![a-z_])atomic(?![a-z])|transactional|select_for_update|for update|savepoint|begin_nested"
    r"|mutex|semaphore|synchronized|flock|(?<![a-z])lock|(?-i:(?<=[a-zR])Lock)",
    re.IGNORECASE,
)


def guard_words(line):
    return Counter(match.group(0).lower() for match in GUARD_WORD.finditer(line))


def tree_text(repo, tree, rel_path):
    return script_utils.git_output(repo, "show", f"{tree}:{rel_path}") or ""


def removed_guards(repo, from_tree, to_tree):
    """The (path, line) source lines of `from_tree` that `to_tree` no longer holds and that name a transaction or
    a lock, tests left out. A word the pass also wrote, in any file, is a move or a rewrite, and is not counted."""
    listing = stray_guard.core_git(repo, "diff", "--name-only", "-z", "--no-renames", from_tree, to_tree)
    removed_lines = []
    written_words = Counter()
    for rel_path in sorted(path for path in listing.split("\0") if path):
        if source_paths.is_test_path(rel_path) or not source_paths.counts_toward_size(rel_path):
            continue
        before_text = tree_text(repo, from_tree, rel_path)
        after_text = tree_text(repo, to_tree, rel_path)
        for line in change_removal.added_lines(before_text, after_text, rel_path).elements():
            written_words += guard_words(line)
        for line in change_removal.added_lines(after_text, before_text, rel_path).elements():
            removed_lines.append((rel_path, line))

    guards = []
    for rel_path, line in removed_lines:
        words = guard_words(line)
        if not words:
            continue
        rewritten = words & written_words
        written_words -= rewritten
        if words - rewritten:
            guards.append((rel_path, line))
    return guards


def put_back_removed_guards(state, state_path, now_tree):
    """(the paths put back, the stop text) when the pass since the last accepted tree removed a transaction or a
    lock; ([], None) otherwise."""
    accepted = state.get("accepted_tree") or state.get("review_tree")
    if not accepted:
        return [], None
    guards = removed_guards(state["repo"], accepted, now_tree)
    if not guards:
        return [], None
    touched, diff_path = stray_guard.put_back_pass(state, state_path)
    named = "; ".join(f"{rel_path}: `{line}`" for rel_path, line in guards)
    blocker = (
        f"the fix pass removed a transaction or a lock ({named}). The code it wrapped may need it, and a suite whose "
        "runner wraps each test in a transaction passes without it. The loop put the work tree back to the last "
        f"tree a verify accepted, and the undone diff is in {diff_path}. Remove the block only by hand, after a "
        "test that runs outside the test transaction passes without it"
    )
    return touched, blocker
