#!/usr/bin/env python3
"""Harness-agnostic branch push primitive: protected-branch check, then fetch and integrate the remote branch with
no stash, then the review-credit check, then push.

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
import direct_edit_repo
import full_check_base
import full_check_receipt
import git_calls
import git_preflight
import git_subcommand_options
import lane_entries
import review_credit
import script_utils
import suites_on_github

GIT_TIMEOUT_SECONDS = review_credit.GIT_TIMEOUT_SECONDS
DEFAULT_REMOTE = "origin"


class PushBranchError(Exception):
    """Expected refusal or git failure during push_branch."""


class PushDecision(NamedTuple):
    """Eligibility result for pushing a branch."""
    allowed: bool
    reason: str


def _protected_branch_reason(top, remote, branch):
    if branch.startswith("worktree-"):
        return f"branch '{branch}' still carries the auto-generated worktree- prefix; rename it first"
    if direct_edit_repo.is_direct_edit_repo(top):
        return None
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


def _is_suites_on_github_lane(top, remote, branch, suites_source):
    try:
        setting = suites_on_github.read_setting(suites_source)
        if not setting.on or remote != DEFAULT_REMOTE:
            return False
        if branch.lower() in setting.never_exempt or not git_calls.is_linked_git_folder(str(top)):
            return False
        lane = lane_entries.entry_containing(str(top))
        return lane is not None and lane.get("branch") == branch
    except (lane_entries.LaneFileError, OSError, ValueError, KeyError, TypeError):
        return False


def judge_push(top, remote, branch, *, base_ref=None, suites_source=suites_on_github.DEFAULT_SOURCE):
    """Determine whether `top` on `branch` may push to `remote`."""
    if _is_suites_on_github_lane(top, remote, branch, suites_source):
        return PushDecision(True, "suites-on-github-lane")
    if not base_ref and review_credit.pushes_default_branch(top, remote, branch):
        return PushDecision(True, "default-branch")
    decision = _credit_decision(top, remote, base_ref)
    if decision.allowed or not _first_push_for_ci(top, remote, branch):
        return decision
    return PushDecision(True, "first-push-for-ci")


def _first_push_for_ci(top, remote, branch):
    """True when the branch has no <remote>/<branch> yet and the newest full check of its tree deferred to CI:
    this push starts the GitHub run that the review credit waits on."""
    tracking = f"refs/remotes/{remote}/{branch}"
    if script_utils.git_output(top, "rev-parse", "--verify", "--quiet", tracking, timeout=GIT_TIMEOUT_SECONDS):
        return False
    problem, finished = full_check_receipt.latest_receipt(top, accepts_skipped=True)
    return problem is None and finished.get("result") == full_check_base.NOT_RUN_CI


def _credit_decision(top, remote, base_ref):
    credit = review_credit.check_credit(top, base_ref=base_ref)
    if credit.status == review_credit.CREDIT_CHANGED:
        changes_code = review_credit.changes_code(top, base_ref=base_ref)
        if changes_code is False:
            return PushDecision(True, "no-code-change")
        return PushDecision(False, "code paths changed since the last recorded review; re-run review before pushing")
    if credit.status == review_credit.CREDIT_MATCHED:
        return PushDecision(True, "reviewed")
    unreviewed = review_credit.unreviewed_push(top, remote=remote, base_ref=base_ref)
    if unreviewed.problem:
        return PushDecision(False, unreviewed.problem)
    return PushDecision(True, unreviewed.allowed_by or "no-code-change")


def _integrate_remote_branch(top, remote, branch):
    """Fetch through the preflight, then integrate the remote branch when it moved: merge it when the local branch
    holds merge commits, so their resolved conflicts are not replayed, else rebase onto it. Never stashes: a dirty
    tracked tree with a moved remote stops."""
    problems = git_preflight.check_push_conflicts(str(top), remote=remote, remote_branch=branch)
    if problems:
        raise PushBranchError("; ".join(problems))
    tracking = f"refs/remotes/{remote}/{branch}"
    if not script_utils.git_output(top, "rev-parse", "--verify", "--quiet", tracking, timeout=GIT_TIMEOUT_SECONDS):
        return
    if script_utils.is_ancestor(top, tracking, "HEAD", timeout=GIT_TIMEOUT_SECONDS):
        return
    dirty = script_utils.git_output(top, "status", "--porcelain", "--untracked-files=no", timeout=GIT_TIMEOUT_SECONDS)
    if dirty is None:
        raise PushBranchError(f"git status failed in {top}")
    if dirty:
        raise PushBranchError(f"the work tree has uncommitted changes and {remote}/{branch} moved: "
                              "commit your work, then rerun")
    local_merges = script_utils.git_output(top, "rev-list", "--merges", f"{tracking}..HEAD",
                                           timeout=GIT_TIMEOUT_SECONDS)
    integrate = ["merge", "--no-edit"] if local_merges else ["rebase", "--no-autostash"]
    script_utils.run_or_raise(["git", "-C", str(top), *integrate, tracking], PushBranchError, check=True)


def push_branch(repo_dir, *, remote=DEFAULT_REMOTE, base_ref=None, no_pull=False, dry_run=False,
                suites_source=suites_on_github.DEFAULT_SOURCE):
    """Run the protected-branch check, optional integrate, eligibility judgment, and push. Returns a
    JSON-serializable dict."""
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
        _integrate_remote_branch(top, remote, branch)

    decision = judge_push(top, remote, branch, base_ref=base_ref, suites_source=suites_source)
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
    parser = argparse.ArgumentParser(description="Pull, check review credit, and push a branch.")
    parser.add_argument("repo", help="Path inside the git repository or worktree.")
    parser.add_argument("--remote", default=DEFAULT_REMOTE, help="Remote name (default: origin).")
    parser.add_argument("--base", default=None, help="Base ref for merge-base review credit.")
    parser.add_argument("--no-pull", action="store_true", help="Skip the pull before push.")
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
