"""Whether a branch's commits are on any branch of origin, asked of origin now."""

from __future__ import annotations

import dataclasses
import string

from worktree_git import FETCH_TIMEOUT_SECONDS, HEADS_PREFIX, git

HASH_LENGTHS = (40, 64)


@dataclasses.dataclass
class PushedVerdict:
    """`unpushed_count` is the commits of the tip that no head of origin holds; None when `error` says why not."""

    unpushed_count: int | None = None
    error: str | None = None


def parse_head_line(line):
    """(ref, hash) of one `git ls-remote --heads` line, or None when the line is not `<hash>\\t<refs/heads/...>`."""
    object_id, tab, ref = line.partition("\t")
    if not tab or len(object_id) not in HASH_LENGTHS or not set(object_id) <= set(string.hexdigits.lower()):
        return None
    if not ref.startswith(HEADS_PREFIX):
        return None
    return ref, object_id


def listed_heads(repo):
    """({ref: hash}, None) for the heads origin lists now, or (None, why) when it cannot be read."""
    listed = git(repo.main_path, "ls-remote", "--heads", "origin", timeout=FETCH_TIMEOUT_SECONDS)
    if listed.returncode != 0:
        return None, f"git ls-remote --heads origin failed: {listed.stderr.strip() or listed.returncode}"
    heads = {}
    for line in listed.stdout.splitlines():
        parsed = parse_head_line(line)
        if parsed is None:
            return None, f"git ls-remote --heads origin printed a line that is not `<hash><tab><ref>`: {line!r}"
        ref, object_id = parsed
        heads[ref] = object_id
    return heads, None


def pushed_verdict(repo, branch, tip):
    """How many commits of `tip` (the tip of `branch`) are on no head that origin lists now.

    Origin's head of the same branch name is fetched when origin lists it, so that head's object is local
    and a remote that is ahead or force-pushed is excluded; no ref is written (`--refmap=`). A head whose
    object stays absent locally is ignored by rev-list. Any failed
    step is an error: nothing is then known about the push."""
    resolved = git(repo.main_path, "rev-parse", "--verify", "--quiet", f"{tip}^{{commit}}")
    if resolved.returncode != 0:
        return PushedVerdict(error=f"the tip {tip[:8]} does not resolve to a commit")
    commit = resolved.stdout.strip()
    heads, error = listed_heads(repo)
    if error is not None:
        return PushedVerdict(error=error)
    own_ref = f"{HEADS_PREFIX}{branch}"
    if own_ref in heads:
        fetched = git(
            repo.main_path,
            "fetch",
            "--quiet",
            "--no-tags",
            "--refmap=",
            "origin",
            own_ref,
            timeout=FETCH_TIMEOUT_SECONDS,
        )
        if fetched.returncode != 0:
            return PushedVerdict(
                error=f"git fetch origin {own_ref} failed: {fetched.stderr.strip() or fetched.returncode}"
            )
    hashes = list(heads.values())
    exclusion = ["--not", *hashes] if hashes else []
    counted = git(repo.main_path, "rev-list", "--count", "--ignore-missing", commit, *exclusion)
    count = counted.stdout.strip()
    if counted.returncode != 0 or not count.isdigit():
        return PushedVerdict(error=f"git rev-list --count failed: {counted.stderr.strip() or count}")
    return PushedVerdict(unpushed_count=int(count))
