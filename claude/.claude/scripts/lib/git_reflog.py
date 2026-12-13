"""Ref transitions recorded by Git, oldest first."""

from typing import NamedTuple

import script_core


class GitReflogError(RuntimeError):
    """Git could not read a ref's reflog."""


class RefUpdate(NamedTuple):
    before: str | None
    after: str
    subject: str


def ref_updates(repo, ref, since=None):
    """Read updates after the latest reflog entry at `since`, if given."""
    listing = script_core.git_output(repo, "reflog", "show", "--format=%H%x09%gs", ref)
    if listing is None:
        raise GitReflogError(f"git reflog failed for {ref} in {repo}")

    pending = []
    for line in listing.splitlines():
        after, _tab, subject = line.partition("\t")
        if after == since:
            break
        pending.append((after, subject))

    before = since
    for after, subject in reversed(pending):
        yield RefUpdate(before, after, subject)
        before = after


def rebase_onto(subject):
    """Return the onto object from a branch reflog's Git-generated rebase completion."""
    action, _, detail = subject.partition(": ")
    if action.endswith(" (finish)") and action.startswith(("rebase ", "pull ")):
        ref, separator, sha = detail.partition(" onto ")
        if separator and ref.startswith("refs/heads/"):
            return sha
    return None
