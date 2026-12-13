#!/usr/bin/env python3
"""Harness-agnostic branch push primitive: protected-branch check, then fetch and integrate the remote branch with
no stash, then the review-credit check (a missing or stale credit adds a "reminder" to the output and never stops the
push), then push.

Replaces hand-assembled `pull && git push` shell chains so both Claude Code and Antigravity (`agy`)
run one deterministic push path with zero bash-string parsing.

Usage:
  push_branch.py <repo> [--expected-branch NAME] [--remote origin] [--base REF] [--no-pull] [--dry-run]
"""

import argparse
import json
import pathlib
import subprocess
import sys
from typing import NamedTuple

TOOLS_DIR = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(TOOLS_DIR.parent / "lib"), str(TOOLS_DIR.parent / "review"), str(TOOLS_DIR)]
import branch_row_store
import direct_edit_repo
import git_calls
import git_preflight
import git_subcommand_options
import lane_entries
import review_credit
import script_utils
import suites_on_github

GIT_TIMEOUT_SECONDS = review_credit.GIT_TIMEOUT_SECONDS
TELEMETRY_DIR = TOOLS_DIR.parent / "telemetry"
LOG_BRANCH_ROW = TELEMETRY_DIR / "log_branch_row.py"
DEFAULT_REMOTE = "origin"
CREDIT_STEP = review_credit.BRANCH_CREDIT_STEP


class PushBranchError(Exception):
    """Expected refusal or git failure during push_branch."""


class PushDecision(NamedTuple):
    """Eligibility result for pushing a branch."""

    allowed: bool
    reason: str
    reminder: str = ""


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
    return _credit_decision(top, remote, base_ref)


def stale_credit_reminder(top, base_ref):
    """Explain a mismatch without substituting another tree or base for the one being pushed."""
    work_tree = review_credit.check_credit(top, base_ref=base_ref, target=None)
    if work_tree.status == review_credit.CREDIT_MATCHED:
        return (
            "review credit matches the work tree, not HEAD; inspect git status --short and files "
            f"changed by the check. Settle what belongs in the commit before rerunning {CREDIT_STEP}"
        )
    if base_ref:
        recorded = review_credit.check_credit(top)
        if recorded.record is not None:
            return (
                f"HEAD matches review credit against {recorded.record['base_ref']}, not --base {base_ref}; "
                f"verify the base and run {CREDIT_STEP} base=<ref> against the intended base before merge"
            )
    return f"no matching review credit for HEAD; check what the full check rewrote and run {CREDIT_STEP} before merge"


def _credit_decision(top, remote, base_ref):
    """The push is always allowed; a missing or stale review credit only adds a reminder."""
    credit = review_credit.check_credit(top, base_ref=base_ref)
    if credit.status == review_credit.CREDIT_CHANGED:
        changes_code = review_credit.changes_code(top, base_ref=base_ref)
        if changes_code is False:
            return PushDecision(True, "no-code-change")
        if changes_code is None:
            reminder = f"cannot compare HEAD to the base; verify it before running {CREDIT_STEP}"
            return PushDecision(True, "unreviewed", reminder)
        return PushDecision(True, "unreviewed", stale_credit_reminder(top, base_ref))
    if credit.status == review_credit.CREDIT_MATCHED:
        return PushDecision(True, "reviewed")
    unreviewed = review_credit.unreviewed_push(top, remote=remote, base_ref=base_ref)
    if unreviewed.problem:
        reminder = unreviewed.problem
        if f"run {CREDIT_STEP}" not in reminder:
            reminder = f"{reminder}; run {CREDIT_STEP} before merge"
        return PushDecision(True, "unreviewed", reminder)
    return PushDecision(True, unreviewed.allowed_by or "no-code-change")


def _integrate_remote_branch(top, remote, branch):
    """Fetch through the preflight, then integrate the remote branch when it moved: merge it when the local branch
    holds merge commits, so their resolved conflicts are not replayed, else rebase onto it. Never stashes: a dirty
    tracked tree with a moved remote stops."""
    problems = git_preflight.check_push_conflicts(str(top), remote=remote, remote_branch=branch)
    if problems:
        raise PushBranchError("; ".join(problems))
    if not git_calls.has_tracking_ref(top, remote, branch, timeout=GIT_TIMEOUT_SECONDS):
        return
    tracking = git_calls.tracking_ref_name(remote, branch)
    if script_utils.is_ancestor(top, tracking, "HEAD", timeout=GIT_TIMEOUT_SECONDS):
        return
    dirty = script_utils.git_output(top, "status", "--porcelain", "--untracked-files=no", timeout=GIT_TIMEOUT_SECONDS)
    if dirty is None:
        raise PushBranchError(f"git status failed in {top}")
    if dirty:
        raise PushBranchError(
            f"the work tree has uncommitted changes and {remote}/{branch} moved: commit your work, then rerun"
        )
    local_merges = script_utils.git_output(
        top, "rev-list", "--merges", f"{tracking}..HEAD", timeout=GIT_TIMEOUT_SECONDS
    )
    integrate = ["merge", "--no-edit"] if local_merges else ["rebase", "--no-autostash"]
    script_utils.run_or_raise(["git", "-C", str(top), *integrate, tracking], PushBranchError, check=True)


def rerun_branch_row(top, branch):
    """After a push, append a recap when a prior row supplies a base. A failure never fails the push."""
    try:
        prior = branch_row_store.newest_row(top, branch)
        base = prior.get("base") if prior else None
        if not base:
            return

        done = subprocess.run(
            [sys.executable, str(LOG_BRANCH_ROW), "--repo", str(top), "--base", str(base)],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError as error:
        print(f"push_branch: branch row not refreshed: {error}", file=sys.stderr)
        return

    if done.returncode == 0:
        return

    problem = branch_refresh_problem(done)
    print(f"push_branch: {problem}", file=sys.stderr)


def branch_refresh_problem(done):
    try:
        report = json.loads(done.stdout) if done.stdout else {}
        appended = report.get("appended") is True
        diagnostics = "; ".join(report.get("problems", []))
    except (AttributeError, TypeError, ValueError) as error:
        return f"branch row not refreshed: invalid append outcome: {error}"

    reason = diagnostics or done.stderr.strip() or f"exit {done.returncode}"
    outcome = "branch row refreshed with source failures" if appended else "branch row not refreshed"
    return f"{outcome}: {'; '.join(reason.splitlines())}"


def push_branch(
    repo_dir,
    *,
    remote=DEFAULT_REMOTE,
    base_ref=None,
    no_pull=False,
    dry_run=False,
    suites_source=suites_on_github.DEFAULT_SOURCE,
    expected_branch=None,
):
    """Run the protected-branch check, optional integrate, eligibility judgment, and push. Returns a
    JSON-serializable dict."""
    top = script_utils.repo_root(repo_dir, timeout=GIT_TIMEOUT_SECONDS)
    if top is None:
        raise PushBranchError(f"not a git repository: {repo_dir}")
    branch = script_utils.current_branch(top, timeout=GIT_TIMEOUT_SECONDS)
    if not branch:
        raise PushBranchError(f"detached HEAD in {top}; checkout a branch first")
    if expected_branch is not None and branch != expected_branch:
        raise PushBranchError(f"expected branch '{expected_branch}' in {top}, found '{branch}'")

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
    if decision.reminder:
        payload["reminder"] = decision.reminder
    if dry_run:
        return payload

    script_utils.run_or_raise(
        ["git", "-C", str(top), "push", "-u", remote, f"refs/heads/{branch}:refs/heads/{branch}"],
        PushBranchError,
        check=True,
    )
    payload["pushed"] = True
    rerun_branch_row(top, branch)
    return payload


def _push_branch_parser():
    parser = argparse.ArgumentParser(description="Pull, remind when review credit is missing, and push a branch.")
    parser.add_argument("repo", help="Path inside the git repository or worktree.")
    parser.add_argument("--remote", default=DEFAULT_REMOTE, help="Remote name (default: origin).")
    parser.add_argument("--base", default=None, help="Base ref for merge-base review credit.")
    parser.add_argument("--no-pull", action="store_true", help="Skip the pull before push.")
    parser.add_argument("--expected-branch", help="Refuse to push unless this branch is checked out.")
    parser.add_argument("--dry-run", action="store_true", help="Check eligibility without pulling or pushing.")
    return parser


def main(argv=None):
    args = _push_branch_parser().parse_args(argv)
    try:
        result = push_branch(
            args.repo,
            remote=args.remote,
            base_ref=args.base,
            no_pull=args.no_pull,
            dry_run=args.dry_run,
            expected_branch=args.expected_branch,
        )
    except PushBranchError as error:
        print(json.dumps({"allowed": False, "pushed": False, "reason": str(error)}, sort_keys=True))
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0 if result["allowed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
