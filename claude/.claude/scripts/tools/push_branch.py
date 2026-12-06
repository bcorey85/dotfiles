#!/usr/bin/env python3
"""Harness-agnostic branch push primitive: pull + preflight + review-credit/asks check + push.

Replaces hand-assembled `pull && git push` shell chains so both Claude Code and Antigravity (`agy`)
run one deterministic push path with zero bash-string parsing.

Usage:
  push_branch.py <repo> [--remote origin] [--base REF] [--no-pull] [--dry-run]
"""
import argparse
import json
import pathlib
import sys
from typing import NamedTuple

TOOLS_DIR = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(TOOLS_DIR.parent / "lib"), str(TOOLS_DIR.parent / "review"), str(TOOLS_DIR)]
import git_preflight
import git_raw_diff
import git_subcommand_options
import lane_entries
import notes_paths
import push_asks
import review_credit
import reviewed_tree
import script_utils
import suites_on_github

GIT_TIMEOUT_SECONDS = reviewed_tree.GIT_TIMEOUT_SECONDS
DEFAULT_REMOTE = "origin"
NOTES_NEUTRAL_PREFIXES = review_credit.DEFAULT_EXCLUDE_PREFIXES


class PushBranchError(Exception):
    """Expected refusal or git failure during push_branch."""


class PushDecision(NamedTuple):
    """Eligibility result for pushing a branch."""
    allowed: bool
    reason: str
    note: str | None = None


def _is_linked_worktree(top):
    git_dir = script_utils.git_output(top, "rev-parse", "--git-dir", timeout=GIT_TIMEOUT_SECONDS)
    common_dir = script_utils.git_output(top, "rev-parse", "--git-common-dir", timeout=GIT_TIMEOUT_SECONDS)
    if not git_dir or not common_dir:
        return False
    return (pathlib.Path(top) / git_dir).resolve() != (pathlib.Path(top) / common_dir).resolve()


def _protected_branch_reason(top, remote, branch):
    if branch.startswith("worktree-"):
        return f"branch '{branch}' still carries the auto-generated worktree- prefix; rename it first"
    lowered = branch.lower()
    if lowered in git_subcommand_options.PROTECTED_BRANCHES:
        return f"refusing to push protected branch '{branch}' directly"
    try:
        default = script_utils.remote_default_branch(top, PushBranchError)
    except PushBranchError:
        default = None
    if default and default.startswith(f"{remote}/") and lowered == default.removeprefix(f"{remote}/").lower():
        return f"refusing to push remote default branch '{branch}' directly"
    return None


def _is_notes_only_push(top, remote, branch):
    tracking = f"refs/remotes/{remote}/{branch}"
    target = script_utils.git_output(top, "rev-parse", "--verify", "--quiet", f"{tracking}^{{commit}}",
                                     timeout=GIT_TIMEOUT_SECONDS)
    if not target:
        return False
    listing = script_utils.git_output(top, "rev-list", "--parents", f"{target}..HEAD", timeout=GIT_TIMEOUT_SECONDS)
    if not listing:
        return False
    entries = notes_paths.target_notes_entries(top, "push-branch", target, timeout=GIT_TIMEOUT_SECONDS)
    if entries is None:
        return False
    for line in listing.splitlines():
        fields = line.split()
        if len(fields) > 2:
            return False
        raw = script_utils.git_output(
            top, "diff-tree", "--raw", "-z", "-r", "--root", "--no-renames",
            "--ignore-submodules=none", "--no-commit-id", fields[0], timeout=GIT_TIMEOUT_SECONDS,
        )
        if raw is None:
            return False
        try:
            paths = [path for entry in git_raw_diff.raw_entries(raw) for path in entry.paths]
        except git_raw_diff.RawDiffError:
            return False
        for path in paths:
            is_neutral = any(script_utils.path_is_under(path, prefix) for prefix in NOTES_NEUTRAL_PREFIXES)
            if not is_neutral and not notes_paths.is_notes_path(path, entries):
                return False
    return True


def _is_suites_on_github_lane(top, remote, branch, suites_source):
    try:
        setting = suites_on_github.read_setting(suites_source)
        if not setting.on or remote != DEFAULT_REMOTE:
            return False
        if branch.lower() in setting.never_exempt or not _is_linked_worktree(top):
            return False
        lane = lane_entries.entry_containing(str(top))
        return lane is not None and lane.get("branch") == branch
    except (lane_entries.LaneFileError, OSError, ValueError, KeyError, TypeError):
        return False


def judge_push(top, remote, branch, *, base_ref=None, suites_source=suites_on_github.DEFAULT_SOURCE):
    """Determine whether `top` on `branch` may push to `remote`."""
    protected = _protected_branch_reason(top, remote, branch)
    if protected:
        return PushDecision(False, protected)

    if _is_notes_only_push(top, remote, branch):
        return PushDecision(True, "notes-only")

    if _is_suites_on_github_lane(top, remote, branch, suites_source):
        return PushDecision(True, "suites-on-github-lane")

    credit = review_credit.check_credit(top, base_ref=base_ref, timeout=GIT_TIMEOUT_SECONDS)
    if credit.status == review_credit.CREDIT_MATCHED:
        state = reviewed_tree.PUSH_REVIEWED
    elif credit.status == review_credit.CREDIT_CHANGED:
        state = reviewed_tree.PUSH_CHANGED
    else:
        state = reviewed_tree.push_review_state(top)

    if state == reviewed_tree.PUSH_CHANGED:
        return PushDecision(False, "code paths changed since the last recorded review; re-run review before pushing")

    standing = push_asks.asks_against_push(str(top))
    if standing.denial:
        return PushDecision(False, standing.denial, standing.note)

    reason = "reviewed" if state == reviewed_tree.PUSH_REVIEWED else "no-review-record"
    return PushDecision(True, reason, standing.note)


def _pull_upstream_if_present(top, remote, branch):
    problems = git_preflight.check_push_conflicts(str(top), remote=remote, remote_branch=branch)
    if problems:
        raise PushBranchError("; ".join(problems))
    upstream = f"refs/remotes/{remote}/{branch}"
    if not script_utils.git_output(top, "rev-parse", "--verify", "--quiet", upstream, timeout=GIT_TIMEOUT_SECONDS):
        return
    script_utils.run_or_raise(
        ["git", "-C", str(top), "pull", "--rebase=merges", "--autostash", remote, branch],
        PushBranchError,
        check=True,
    )


def push_branch(repo_dir, *, remote=DEFAULT_REMOTE, base_ref=None, no_pull=False, dry_run=False,
                suites_source=suites_on_github.DEFAULT_SOURCE):
    """Run preflight, optional pull, eligibility judgment, and push. Returns JSON-serializable dict."""
    top = script_utils.repo_root(repo_dir, timeout=GIT_TIMEOUT_SECONDS)
    if top is None:
        raise PushBranchError(f"not a git repository: {repo_dir}")
    branch = script_utils.current_branch(top, timeout=GIT_TIMEOUT_SECONDS)
    if not branch:
        raise PushBranchError(f"detached HEAD in {top}; checkout a branch first")

    protected = _protected_branch_reason(top, remote, branch)
    if protected:
        return {"pushed": False, "allowed": False, "branch": branch, "remote": remote, "reason": protected}

    if not no_pull and not dry_run:
        _pull_upstream_if_present(top, remote, branch)

    decision = judge_push(top, remote, branch, base_ref=base_ref, suites_source=suites_source)
    if decision.note:
        print(decision.note, file=sys.stderr)
    head = script_utils.head_commit(top, timeout=GIT_TIMEOUT_SECONDS)
    payload = {
        "allowed": decision.allowed,
        "branch": branch,
        "head": head,
        "pushed": False,
        "reason": decision.reason,
        "remote": remote,
    }
    if not decision.allowed or dry_run:
        return payload

    script_utils.run_or_raise(
        ["git", "-C", str(top), "push", "-u", remote, f"HEAD:{branch}"],
        PushBranchError,
        check=True,
    )
    payload["pushed"] = True
    return payload


def _push_branch_parser():
    parser = argparse.ArgumentParser(description="Pull, check review credit/asks, and push a branch.")
    parser.add_argument("repo", help="Path inside the git repository or worktree.")
    parser.add_argument("--remote", default=DEFAULT_REMOTE, help="Remote name (default: origin).")
    parser.add_argument("--base", default=None, help="Base ref for merge-base review credit.")
    parser.add_argument("--no-pull", action="store_true", help="Skip pull --rebase=merges --autostash before push.")
    parser.add_argument("--dry-run", action="store_true", help="Check eligibility without pulling or pushing.")
    return parser


def main(argv=None):
    args = _push_branch_parser().parse_args(argv)
    try:
        result = push_branch(args.repo, remote=args.remote, base_ref=args.base,
                             no_pull=args.no_pull, dry_run=args.dry_run)
    except PushBranchError as error:
        print(json.dumps({"allowed": False, "pushed": False, "reason": str(error)}, sort_keys=True))
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0 if result["allowed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
