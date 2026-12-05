#!/usr/bin/env python3
"""Read-only pre-flight check before handing the user a git apply, commit, or push command.

Verifies every common hand-off failure mode without mutating the working tree:
  --patch <file>     run `git apply --check <file>`
  --commit           run the repo's active pre-commit hook checks (or dry-run dotfiles change-file-check / rule-anchors)
  --push             fetch origin/<branch> and run `git merge-tree --write-tree` to catch rebase/merge conflicts
  --no-direct-trunk  refuse when HEAD is directly on master or main

Exit 0 when every requested check passes; exit 1 with actionable failure lines otherwise.
"""
import argparse
import os
import pathlib
import subprocess
import sys

TRUNK_BRANCHES = frozenset({"main", "master"})


def preflight_git(repo, *args, check=False):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=check)


def check_patch(repo, patch_path):
    if not os.path.isfile(patch_path):
        return [f"patch: file not found: {patch_path}"]
    done = preflight_git(repo, "apply", "--check", patch_path)
    if done.returncode != 0:
        detail = (done.stderr or done.stdout).strip()
        return [f"patch: git apply --check failed: {detail}"]
    return []


def check_no_direct_trunk(repo):
    branch = preflight_git(repo, "branch", "--show-current").stdout.strip()
    if branch in TRUNK_BRANCHES:
        return [f"trunk: HEAD is directly on '{branch}'; use a branch or worktree instead"]
    return []


def check_commit_hooks(repo):
    problems = []
    repo_path = pathlib.Path(repo)
    change_check = repo_path / ".githooks" / "change-file-check"
    if change_check.is_file() and os.access(change_check, os.X_OK):
        # Include tracked changes plus untracked files (as `A\0<path>\0`) so new change notes count before `git add`.
        diff = subprocess.run(
            ["git", "-C", str(repo), "diff", "HEAD", "--name-status", "-z", "--no-renames"],
            capture_output=True,
            check=False,
        )
        untracked = subprocess.run(
            ["git", "-C", str(repo), "ls-files", "--others", "--exclude-standard", "-z"],
            capture_output=True,
            check=False,
        )
        payload = diff.stdout if diff.returncode == 0 else b""
        if untracked.returncode == 0 and untracked.stdout:
            for item in untracked.stdout.split(b"\0"):
                if item:
                    payload += b"A\0" + item + b"\0"
        if payload:
            checked = subprocess.run(
                [str(change_check)],
                input=payload,
                capture_output=True,
                cwd=str(repo),
                check=False,
            )
            if checked.returncode != 0:
                detail = (checked.stderr.decode(errors="replace") or checked.stdout.decode(errors="replace")).strip()
                problems.append(f"commit-hook: {detail}")

    rule_anchors = repo_path / "claude" / ".claude" / "scripts" / "tools" / "rule-anchors.sh"
    if rule_anchors.is_file() and (repo_path / "docs" / "rule-anchors.md").is_file():
        checked = subprocess.run(
            ["bash", str(rule_anchors), "check"],
            capture_output=True,
            text=True,
            cwd=str(repo),
            check=False,
        )
        if checked.returncode != 0:
            detail = (checked.stdout or checked.stderr).strip().splitlines()[:6]
            problems.append("commit-hook: rule-anchors.sh check failed:\n  " + "\n  ".join(detail))
    return problems


def check_push_conflicts(repo, remote="origin", remote_branch=None, *, no_fetch=False):
    branch = remote_branch or preflight_git(repo, "branch", "--show-current").stdout.strip()
    if not branch:
        return ["push: detached HEAD; specify --branch"]

    if not no_fetch:
        fetched = preflight_git(repo, "fetch", remote, branch)
        if fetched.returncode != 0:
            # First push of a brand-new branch: remote ref does not exist yet -> no conflict.
            if "couldn't find remote ref" in fetched.stderr:
                return []
            return [f"push: git fetch {remote} {branch} failed: {fetched.stderr.strip()}"]

    upstream = f"{remote}/{branch}"
    if preflight_git(repo, "rev-parse", "-q", "--verify", upstream).returncode != 0:
        return []

    merged = preflight_git(repo, "merge-tree", "--write-tree", "--name-only", "HEAD", upstream)
    if merged.returncode == 0:
        return []
    if merged.returncode == 1:
        lines = [line.strip() for line in merged.stdout.splitlines() if line.strip()]
        # Line 0 is the tree OID; subsequent non-empty lines before blank/CONFLICT messages are conflicted paths.
        conflicts = [
            line for line in lines[1:]
            if not line.startswith("CONFLICT ") and not line.startswith("Auto-merging ")
        ]
        conflict_list = ", ".join(conflicts) if conflicts else "unknown files"
        return [f"push: merge/rebase against {upstream} would conflict in: {conflict_list}"]
    return [f"push: git merge-tree failed: {merged.stderr.strip()}"]


def main(argv=None):
    parser = argparse.ArgumentParser(description="Read-only pre-flight checks before user-facing git commands.")
    parser.add_argument("--repo", default=".", help="Repository path (default: cwd)")
    parser.add_argument("--patch", default=None, help="Verify a patch file with git apply --check")
    parser.add_argument("--commit", action="store_true", help="Verify pre-commit hook requirements")
    parser.add_argument("--push", action="store_true", help="Dry-run fetch + merge-tree for conflicts")
    parser.add_argument("--branch", default=None, help="Remote branch name for --push (default: current branch)")
    parser.add_argument("--no-fetch", action="store_true", help="Skip git fetch in --push (for offline/unit tests)")
    parser.add_argument("--no-direct-trunk", action="store_true", help="Fail if HEAD is on main or master")
    args = parser.parse_args(argv)

    repo = pathlib.Path(args.repo).resolve()
    problems = []
    if args.patch is not None:
        problems += check_patch(repo, args.patch)
    if args.no_direct_trunk:
        problems += check_no_direct_trunk(repo)
    if args.commit:
        problems += check_commit_hooks(repo)
    if args.push:
        problems += check_push_conflicts(repo, remote_branch=args.branch, no_fetch=args.no_fetch)

    if problems:
        for problem in problems:
            print(f"PREFLIGHT FAIL: {problem}", file=sys.stderr)
        return 1
    print("PREFLIGHT OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
