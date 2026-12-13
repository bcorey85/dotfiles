"""Read a branch's reflog to tell a commit a lane made itself from a fast-forward or a reset."""

from __future__ import annotations

import re

from worktree_git import HEADS_PREFIX, git

OWN_COMMIT_PREFIXES = ("commit", "cherry-pick", "revert:", "am:")
CLEAN_MERGE_MARK = ": Merge made by"
# `rebase (finish): ...`, and a pull that rebased: `pull --rebase=merges ... (finish): ...`, `pull (finish): ...`.
# A pull merge or fast-forward has no `(finish)` before its colon.
FINISHED_REBASE = re.compile(r"^(rebase|pull)\b[^:]*\(finish\):")


def is_own_commit_subject(subject):
    """True for the reflog subject of a commit, cherry-pick, revert, `git am` or clean merge made on the branch."""
    return subject.startswith(OWN_COMMIT_PREFIXES) or CLEAN_MERGE_MARK in subject


def has_own_commit(folder, branch):
    """True when the branch's reflog holds a commit made on it that is still part of the branch: its hash is an
    ancestor of the tip, or a finished rebase is newer than it (a rebase rewrites the hash). A commit the lane
    reset away does not count, unless a finished rebase is newer than the reset. False when the reflog cannot
    be read or is empty, so the caller keeps what it would delete."""
    listed = git(folder, "reflog", "show", "--format=%H %gs", f"{HEADS_PREFIX}{branch}")
    if listed.returncode != 0:
        return False
    entries = [line.partition(" ") for line in listed.stdout.splitlines()]
    if not entries:
        return False
    tip = entries[0][0]
    rebased_since = False
    for commit_hash, _, subject in entries:
        if FINISHED_REBASE.match(subject):
            rebased_since = True
            continue
        if not is_own_commit_subject(subject):
            continue
        if rebased_since:
            return True
        ancestry = git(folder, "merge-base", "--is-ancestor", commit_hash, tip)
        if ancestry.returncode == 0:
            return True
    return False
