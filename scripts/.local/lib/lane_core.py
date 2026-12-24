"""lane_core.py: judges which lanes are finished and sweeps them, for herdr-lane-sweep.

The caller passes the lane entries and the function that closes one.
"""

import pathlib
import subprocess
import time

from branch_reflog import has_own_commit
from first_output_line import first_output_line
from quiet_git import run_quiet_git
from worktree_git import Worktree
from worktree_plan_files import (
    held_plan_files,
    held_plan_files_reason,
    is_plan_file_entry,
    plan_root_files,
)

DEADLINE_REASON = "sweep deadline"


class LaneCoreError(Exception):
    """A git error or a missed deadline while judging a lane."""


def run_git(folder, *args, timeout, deadline_fn=None):
    """Run git in `folder` via run_quiet_git; raises LaneCoreError on failure to start or timeout."""
    if deadline_fn is not None and deadline_fn() <= 0:
        raise LaneCoreError(DEADLINE_REASON)
    try:
        return run_quiet_git(str(folder), *args, timeout=timeout, errors="replace")
    except subprocess.TimeoutExpired as error:
        if deadline_fn is not None and deadline_fn() <= 0:
            raise LaneCoreError(DEADLINE_REASON) from error
        raise LaneCoreError(f"git {args[0]} did not run: {error}") from error
    except (OSError, subprocess.SubprocessError) as error:
        raise LaneCoreError(f"git {args[0]} did not run: {error}") from error


def compare_branch_names(main_checkout, timeout, deadline_fn=None):
    """Branch names on origin to fetch and compare against (origin's default + main checkout's branch)."""
    names = []
    default = run_git(
        main_checkout,
        "symbolic-ref",
        "--quiet",
        "--short",
        "refs/remotes/origin/HEAD",
        timeout=timeout,
        deadline_fn=deadline_fn,
    )
    if default.returncode == 0:
        names.append(default.stdout.strip().removeprefix("origin/"))

    current = run_git(
        main_checkout,
        "symbolic-ref",
        "--quiet",
        "--short",
        "HEAD",
        timeout=timeout,
        deadline_fn=deadline_fn,
    )
    current_name = current.stdout.strip()
    if current.returncode != 0 or not current_name or current_name in names:
        return names

    on_origin = run_git(
        main_checkout,
        "ls-remote",
        "--exit-code",
        "--heads",
        "origin",
        f"refs/heads/{current_name}",
        timeout=timeout,
        deadline_fn=deadline_fn,
    )
    if on_origin.returncode == 2:
        return names
    names.append(current_name)
    return names


def fetch_compare_refs(main_checkout, timeout, deadline_fn=None):
    """Fetch origin's compare branches once for `main_checkout` and return their remote-tracking refs."""
    names = compare_branch_names(main_checkout, timeout=timeout, deadline_fn=deadline_fn)
    if not names:
        raise LaneCoreError(
            "no origin default branch (git remote set-head origin --auto) and no origin copy of the current branch"
        )
    refs = []
    for name in names:
        fetched = run_git(
            main_checkout,
            "fetch",
            "--quiet",
            "origin",
            f"+refs/heads/{name}:refs/remotes/origin/{name}",
            timeout=timeout,
            deadline_fn=deadline_fn,
        )
        if fetched.returncode != 0:
            raise LaneCoreError(f"fetch of origin/{name} failed: {first_output_line(fetched.stderr)}")
        refs.append(f"refs/remotes/origin/{name}")
    return refs


class CompareRefs:
    """Compare refs cached per main checkout so each remote branch is fetched at most once per run."""

    def __init__(self, timeout_fn, command_timeout):
        self.results = {}
        self._timeout_fn = timeout_fn
        self._command_timeout = command_timeout

    def _timeout(self):
        remaining = self._timeout_fn()
        if remaining <= 0:
            raise LaneCoreError(DEADLINE_REASON)
        return min(self._command_timeout, remaining)

    def for_checkout(self, main_checkout):
        if main_checkout not in self.results:
            try:
                self.results[main_checkout] = fetch_compare_refs(
                    main_checkout,
                    timeout=self._timeout(),
                    deadline_fn=self._timeout_fn,
                )
            except LaneCoreError as error:
                self.results[main_checkout] = error
        result = self.results[main_checkout]
        if isinstance(result, LaneCoreError):
            raise result
        return result


def base_in_history(main_checkout, tip, base_commit, timeout):
    """True when `base_commit` is an ancestor of `tip`."""
    based = run_git(main_checkout, "merge-base", "--is-ancestor", base_commit, tip, timeout=timeout)
    if based.returncode == 0:
        return True
    if based.returncode == 1:
        return False
    raise LaneCoreError(f"cannot compare {tip} with its base commit: {first_output_line(based.stderr)}")


def is_merged(main_checkout, tip, compare_refs, timeout):
    """True when `tip` is an ancestor of any ref in `compare_refs`."""
    for ref in compare_refs:
        contained = run_git(main_checkout, "merge-base", "--is-ancestor", tip, ref, timeout=timeout)
        if contained.returncode == 0:
            return True
        if contained.returncode != 1:
            raise LaneCoreError(f"cannot compare with {ref}: {first_output_line(contained.stderr)}")
    return False


def caller_runs_inside(worktree):
    """True when cwd is `worktree` or inside it, compared as resolved paths."""
    try:
        current = pathlib.Path.cwd().resolve()
    except FileNotFoundError:
        return False
    return current.is_relative_to(pathlib.Path(worktree).resolve())


def _check_worktree_git(lane, timeout):
    """Check worktree branch, tip commit, and dirty status; returns (tip, keep_reason)."""
    worktree = lane["worktree"]
    main_checkout = lane["main_checkout"]
    branch = lane["branch"]

    head_ref = run_git(worktree, "symbolic-ref", "--quiet", "HEAD", timeout=timeout)
    if head_ref.stdout.strip() != f"refs/heads/{branch}":
        return None, f"worktree is not on {branch}"

    tip_found = run_git(
        main_checkout,
        "rev-parse",
        "--verify",
        "--quiet",
        f"refs/heads/{branch}^{{commit}}",
        timeout=timeout,
    )
    if tip_found.returncode != 0:
        return None, f"branch {branch} is missing in {main_checkout}"
    tip = tip_found.stdout.strip()

    status = run_git(worktree, "status", "--porcelain=v1", "-z", "--untracked-files=all", timeout=timeout)
    if status.returncode != 0:
        return tip, f"git status failed: {first_output_line(status.stderr)}"
    # Untracked plan files are judged apart, once the branch is known to be merged.
    entries = [entry for entry in status.stdout.split("\0") if entry]
    if any(not is_plan_file_entry(entry) for entry in entries):
        return tip, "uncommitted changes"
    return tip, None


def _plan_files_keep_reason(tree):
    """Why the plan files of a merged lane's worktree keep it, or None."""
    names = plan_root_files(tree)
    if isinstance(names, str):
        return names
    held = held_plan_files(tree, names, leftover=lambda: has_own_commit(tree.path, tree.branch))
    if not held:
        return None
    return held_plan_files_reason(held)


def lane_keep_reason(lane, compare_refs, *, timeout):
    """Why the lane's git/worktree/merge state keeps it open, or None when it can close."""
    worktree = lane["worktree"]
    main_checkout = lane["main_checkout"]
    if not pathlib.Path(worktree).is_dir():
        return None

    if caller_runs_inside(worktree):
        return "caller runs inside it"
    if not pathlib.Path(main_checkout).is_dir():
        return f"main checkout {main_checkout} is gone"

    tip, git_reason = _check_worktree_git(lane, timeout)
    if git_reason is not None:
        return git_reason

    base_commit = lane.get("base_commit")
    if base_commit is None:
        return "no base commit recorded"
    if tip == base_commit:
        return f"no commit since base {base_commit[:12]}"
    if not base_in_history(main_checkout, tip, base_commit, timeout=timeout):
        return f"base {base_commit[:12]} is not in the history of {lane['branch']}"

    refs = compare_refs.for_checkout(main_checkout)
    if not is_merged(main_checkout, tip, refs, timeout=timeout):
        return "unmerged commits"
    tree = Worktree(path=worktree, head=tip, branch=lane["branch"])
    return _plan_files_keep_reason(tree)


def sweep_lanes(
    lanes,
    *,
    closer,
    deadline_seconds,
    command_timeout,
):
    """Evaluate every lane through `lane_keep_reason` and close finished ones until the deadline."""
    deadline = time.monotonic() + deadline_seconds

    def seconds_left():
        return deadline - time.monotonic()

    compare_refs = CompareRefs(timeout_fn=seconds_left, command_timeout=command_timeout)
    results = []
    for lane in lanes:
        name = lane["name"]
        try:
            remaining = seconds_left()
            if remaining <= 0 and pathlib.Path(lane["worktree"]).is_dir():
                raise LaneCoreError(DEADLINE_REASON)
            step_timeout = min(command_timeout, max(0.1, remaining))
            reason = lane_keep_reason(lane, compare_refs=compare_refs, timeout=step_timeout)
        except LaneCoreError as error:
            reason = str(error)

        if reason is not None:
            results.append((name, "kept", reason))
            continue
        if seconds_left() <= 0:
            results.append((name, "kept", DEADLINE_REASON))
            continue
        outcome, detail = closer(lane)
        results.append((name, outcome, detail))
    return results
