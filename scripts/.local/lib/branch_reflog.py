"""Read a branch's reflog to tell a commit a lane made itself from a fast-forward or a reset."""
from __future__ import annotations

import subprocess

from quiet_git import run_quiet_git

OWN_COMMIT_PREFIXES = ("commit", "cherry-pick")


def reflog_subjects(folder, branch):
    """The reflog subjects of refs/heads/<branch>, newest first, or None when git cannot read them (no such
    branch, no reflog, git failed)."""
    ref = f"refs/heads/{branch}"
    try:
        done = run_quiet_git(folder, "reflog", "show", "--format=%gs", ref)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if done.returncode != 0:
        return None
    return [line for line in done.stdout.splitlines() if line]


def has_own_commit(folder, branch):
    """True when the branch's reflog holds a commit or cherry-pick made on it. False when the reflog cannot be
    read or is empty, so the caller keeps what it would otherwise delete."""
    if not branch:
        return False
    subjects = reflog_subjects(folder, branch)
    if not subjects:
        return False
    return any(subject.startswith(OWN_COMMIT_PREFIXES) for subject in subjects)
