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
import source_text
import stray_guard

# Transaction control and lock words. A `transaction` that is not called is left out: it is a common model name.
GUARD_WORD = re.compile(
    r"transaction\.(?:atomic|non_atomic_requests|on_commit|commit|rollback|savepoint\w*|begin\w*)"
    r"|(?-i:(?<!\w)\$?transaction(?=\s*\(|\s+do\b))|\.begin\(\)|^begin(?: transaction)?;"
    r"|(?<![a-z_])atomic(?![a-z])|transactional|for_update|for update|savepoint|begin_nested|begintx"
    r"|mutex|semaphore|synchronized|flock|(?<![a-z])lock|(?-i:(?<=[a-zR])Lock)",
    re.IGNORECASE,
)


SQL_LOCK_FORM = re.compile(r"for update|savepoint", re.IGNORECASE)
IMPORT_LINE = re.compile(r"(?:import|from\s+\S+\s+import)\s")


def guard_words(line):
    return Counter(match.group(0).lower().removeprefix("transaction.") for match in GUARD_WORD.finditer(line))


def prose_lines(text, rel_path):
    """The stripped comment and triple-quoted lines of a source file. A Python triple-quoted line with an SQL row lock
    is left out: it can be a query."""
    style = source_text.comment_style_of(rel_path)
    if style is None:
        return set()
    lines = text.splitlines()
    numbers = source_text.comment_line_numbers(lines, style)
    prose = {lines[number - 1].strip() for number in numbers}
    if style != "hash_triple":
        return prose
    return {line for line in prose if line.startswith("#") or not SQL_LOCK_FORM.search(line)}


def tree_text(repo, tree, rel_path):
    return script_utils.git_output(repo, "show", f"{tree}:{rel_path}") or ""


def removed_guards(repo, from_tree, to_tree):
    """The (path, line) source lines of `from_tree` that `to_tree` no longer holds and that name a transaction or
    a lock, tests left out. A word the pass also wrote in a code line, in any file, is a move or a rewrite, and is
    not counted."""
    removed_lines = []
    written_words = Counter()
    for rel_path in stray_guard.changed_paths(repo, from_tree, to_tree):
        if source_paths.is_test_path(rel_path) or not source_paths.counts_toward_size(rel_path):
            continue
        before_text = tree_text(repo, from_tree, rel_path)
        after_text = tree_text(repo, to_tree, rel_path)
        added_prose = prose_lines(after_text, rel_path)
        for line in change_removal.added_lines(before_text, after_text, rel_path).elements():
            if line in added_prose:
                continue
            written_words += guard_words(line)
        removed_prose = prose_lines(before_text, rel_path)
        for line in change_removal.added_lines(after_text, before_text, rel_path).elements():
            if line in removed_prose or IMPORT_LINE.match(line):
                continue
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
    if not state.get("accepted_tree") and not state.get("review_tree"):
        return [], None
    accepted = stray_guard.accepted_tree(state)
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
