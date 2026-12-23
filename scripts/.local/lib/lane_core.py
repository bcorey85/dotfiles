"""lane_core.py: harness-agnostic git worktree + lane lifecycle core.

Zero herdr, tuios, or Claude dependencies. Both Claude Code and agy (and thin
terminal wrappers like herdr-worktree, herdr-lane-resume, herdr-lane-sweep)
share this single evaluator and worktree lifecycle.
"""

import pathlib
import re
import subprocess
import sys
import time
from typing import NamedTuple

from first_output_line import first_output_line
from quiet_git import run_quiet_git

COMMAND_TIMEOUT_SECONDS = 120
DEFAULT_DEADLINE_SECONDS = 60.0
DEADLINE_REASON = "sweep deadline"
TICKET_PREFIX_RE = re.compile(r"^([A-Za-z]+-[0-9]+)(?:-|$)")


class LaneCoreError(Exception):
    """Any git, state-file, or lifecycle error from lane_core."""


class LaneInspection(NamedTuple):
    name: str
    worktree: str
    branch: str
    main_checkout: str
    worktree_exists: bool
    on_branch: bool
    tip: str | None
    base_commit: str | None
    clean: bool
    merged: bool | None
    can_close: bool
    keep_reason: str | None


def _toolkit_lib_dir():
    repo_root = pathlib.Path(__file__).resolve().parents[3]
    for candidate in (
        repo_root / "agent-toolkit" / "claude" / ".claude" / "scripts" / "lib",
        repo_root / "claude" / ".claude" / "scripts" / "lib",
        pathlib.Path.home() / ".claude" / "scripts" / "lib",
    ):
        if candidate.is_dir():
            return candidate
    return repo_root / "agent-toolkit" / "claude" / ".claude" / "scripts" / "lib"


def lane_entries_module():
    """Import claude/.claude/scripts/lib/lane_entries.py without polluting top-level import order."""
    lib_dir = str(_toolkit_lib_dir())
    if lib_dir not in sys.path:
        sys.path.insert(0, lib_dir)
    import lane_entries

    return lane_entries


def run_git(folder, *args, timeout=COMMAND_TIMEOUT_SECONDS, deadline_fn=None):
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


def compare_branch_names(main_checkout, timeout=COMMAND_TIMEOUT_SECONDS, deadline_fn=None):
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


def fetch_compare_refs(main_checkout, timeout=COMMAND_TIMEOUT_SECONDS, deadline_fn=None):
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

    def __init__(self, timeout_fn=None, command_timeout=COMMAND_TIMEOUT_SECONDS):
        self.results = {}
        self._timeout_fn = timeout_fn
        self._command_timeout = command_timeout

    def _timeout(self):
        if self._timeout_fn is None:
            return self._command_timeout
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


def base_in_history(main_checkout, tip, base_commit, timeout=COMMAND_TIMEOUT_SECONDS):
    """True when `base_commit` is an ancestor of `tip`."""
    based = run_git(main_checkout, "merge-base", "--is-ancestor", base_commit, tip, timeout=timeout)
    if based.returncode == 0:
        return True
    if based.returncode == 1:
        return False
    raise LaneCoreError(f"cannot compare {tip} with its base commit: {first_output_line(based.stderr)}")


def is_merged(main_checkout, tip, compare_refs, timeout=COMMAND_TIMEOUT_SECONDS):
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


def _keep(lane, *, exists, on_branch=False, tip=None, clean=False, merged=None, reason):
    return LaneInspection(
        name=lane["name"],
        worktree=lane["worktree"],
        branch=lane["branch"],
        main_checkout=lane["main_checkout"],
        worktree_exists=exists,
        on_branch=on_branch,
        tip=tip,
        base_commit=lane.get("base_commit"),
        clean=clean,
        merged=merged,
        can_close=False,
        keep_reason=reason,
    )


def _check_worktree_git(lane, timeout):
    """Check worktree branch, tip commit, and dirty status; returns (tip, on_branch, clean, keep_reason)."""
    worktree = lane["worktree"]
    main_checkout = lane["main_checkout"]
    branch = lane["branch"]

    head_ref = run_git(worktree, "symbolic-ref", "--quiet", "HEAD", timeout=timeout)
    if head_ref.stdout.strip() != f"refs/heads/{branch}":
        return None, False, False, f"worktree is not on {branch}"

    tip_found = run_git(
        main_checkout,
        "rev-parse",
        "--verify",
        "--quiet",
        f"refs/heads/{branch}^{{commit}}",
        timeout=timeout,
    )
    if tip_found.returncode != 0:
        return None, True, False, f"branch {branch} is missing in {main_checkout}"
    tip = tip_found.stdout.strip()

    status = run_git(worktree, "status", "--porcelain=v1", "--untracked-files=normal", timeout=timeout)
    if status.returncode != 0:
        return tip, True, False, f"git status failed: {first_output_line(status.stderr)}"
    if status.stdout.strip():
        return tip, True, False, "uncommitted changes"
    return tip, True, True, None


def inspect_lane(lane, compare_refs=None, *, timeout=COMMAND_TIMEOUT_SECONDS, check_merge=True):
    """Single canonical evaluator of a lane's git/worktree/merge state."""
    worktree = lane["worktree"]
    main_checkout = lane["main_checkout"]
    if not pathlib.Path(worktree).is_dir():
        return LaneInspection(
            name=lane["name"],
            worktree=worktree,
            branch=lane["branch"],
            main_checkout=main_checkout,
            worktree_exists=False,
            on_branch=False,
            tip=None,
            base_commit=lane.get("base_commit"),
            clean=True,
            merged=None,
            can_close=True,
            keep_reason=None,
        )

    if caller_runs_inside(worktree):
        return _keep(lane, exists=True, reason="caller runs inside it")
    if not pathlib.Path(main_checkout).is_dir():
        return _keep(lane, exists=True, reason=f"main checkout {main_checkout} is gone")

    tip, on_branch, clean, git_reason = _check_worktree_git(lane, timeout)
    if git_reason is not None:
        return _keep(lane, exists=True, on_branch=on_branch, tip=tip, clean=clean, reason=git_reason)

    base_commit = lane.get("base_commit")
    if base_commit is None:
        return _keep(lane, exists=True, on_branch=True, tip=tip, clean=True, reason="no base commit recorded")
    if tip == base_commit:
        reason = f"no commit since base {base_commit[:12]}"
        return _keep(lane, exists=True, on_branch=True, tip=tip, clean=True, reason=reason)
    if not base_in_history(main_checkout, tip, base_commit, timeout=timeout):
        return _keep(
            lane,
            exists=True,
            on_branch=True,
            tip=tip,
            clean=True,
            reason=f"base {base_commit[:12]} is not in the history of {lane['branch']}",
        )

    if not check_merge:
        return LaneInspection(
            name=lane["name"],
            worktree=worktree,
            branch=lane["branch"],
            main_checkout=main_checkout,
            worktree_exists=True,
            on_branch=True,
            tip=tip,
            base_commit=base_commit,
            clean=True,
            merged=None,
            can_close=False,
            keep_reason=None,
        )

    if compare_refs is not None:
        refs = compare_refs.for_checkout(main_checkout)
    else:
        refs = fetch_compare_refs(main_checkout, timeout=timeout)
    merged = is_merged(main_checkout, tip, refs, timeout=timeout)
    return LaneInspection(
        name=lane["name"],
        worktree=worktree,
        branch=lane["branch"],
        main_checkout=main_checkout,
        worktree_exists=True,
        on_branch=True,
        tip=tip,
        base_commit=base_commit,
        clean=True,
        merged=merged,
        can_close=merged,
        keep_reason=None if merged else "unmerged commits",
    )


def worktree_slug(branch):
    """Derive the sibling folder suffix from a branch name (matching herdr-worktree's convention)."""
    trimmed = branch
    for prefix in ("feature/", "fix/"):
        if trimmed.startswith(prefix):
            trimmed = trimmed.removeprefix(prefix)
            break
    ticket = TICKET_PREFIX_RE.match(trimmed)
    if ticket:
        return ticket.group(1)
    return trimmed.replace("/", "-")


def resolve_main_checkout(repo_dir):
    """Return the main checkout root for any git working tree or repo directory."""
    common = run_git(repo_dir, "rev-parse", "--path-format=absolute", "--git-common-dir")
    if common.returncode != 0:
        raise LaneCoreError(f"not a git repository: {repo_dir}")
    common_path = pathlib.Path(common.stdout.strip())
    if common_path.name == ".git":
        return str(common_path.parent)
    top = run_git(repo_dir, "rev-parse", "--show-toplevel")
    if top.returncode != 0:
        raise LaneCoreError(f"cannot find repo root for {repo_dir}")
    return top.stdout.strip()


def pick_worktree_path(main_checkout, branch):
    """Choose `<parent>/<repo>-<slug>` beside `main_checkout`, falling back to full branch slug if taken."""
    main_path = pathlib.Path(main_checkout)
    slug = worktree_slug(branch)
    candidate = main_path.parent / f"{main_path.name}-{slug}"
    if not candidate.exists():
        return str(candidate)
    fallback = main_path.parent / f"{main_path.name}-{branch.replace('/', '-')}"
    if not fallback.exists():
        return str(fallback)
    raise LaneCoreError(f"worktree path already exists: {candidate}")


def _link_python_version(main_checkout, worktree):
    src = pathlib.Path(main_checkout) / ".python-version"
    dst = pathlib.Path(worktree) / ".python-version"
    if src.is_file() and not dst.exists():
        dst.symlink_to(src)


def create_lane(repo_dir, branch, *, base=None, brief="", reports_to="", orchestrator=None, push=False):
    """Create a sibling worktree + branch, link .python-version, and record a lane entry."""
    main_checkout = resolve_main_checkout(repo_dir)
    base_ref = base or "HEAD"
    base_commit_res = run_git(main_checkout, "rev-parse", "--verify", f"{base_ref}^{{commit}}")
    if base_commit_res.returncode != 0:
        raise LaneCoreError(f"base ref does not resolve: {base_ref}")
    base_commit = base_commit_res.stdout.strip()

    base_branch_res = run_git(main_checkout, "rev-parse", "--abbrev-ref", base_ref)
    base_branch = base_branch_res.stdout.strip() if base_branch_res.returncode == 0 else None
    if base_branch == "HEAD":
        base_branch = None

    worktree = pick_worktree_path(main_checkout, branch)
    branch_exists = run_git(main_checkout, "show-ref", "--verify", "--quiet", f"refs/heads/{branch}").returncode == 0
    if branch_exists:
        added = run_git(main_checkout, "worktree", "add", worktree, branch)
    else:
        added = run_git(main_checkout, "worktree", "add", "-b", branch, worktree, base_commit)
    if added.returncode != 0:
        raise LaneCoreError(f"git worktree add failed: {first_output_line(added.stderr)}")

    _link_python_version(main_checkout, worktree)

    if push:
        has_origin = run_git(main_checkout, "remote", "get-url", "origin").returncode == 0
        if has_origin:
            pushed = run_git(worktree, "push", "-u", "origin", branch)
            if pushed.returncode != 0:
                raise LaneCoreError(f"git push failed: {first_output_line(pushed.stderr)}")

    name = pathlib.Path(worktree).name
    lane_entries = lane_entries_module()
    entry = lane_entries.add_entry(
        name=name,
        worktree=worktree,
        main_checkout=main_checkout,
        branch=branch,
        brief=brief or f"lane {branch}",
        reports_to=reports_to,
        base_commit=base_commit,
        base_branch=base_branch,
        orchestrator=orchestrator,
    )
    return entry


def resolve_lane_entry(name_or_path):
    """Look up a lane entry by lane name or by a path inside its worktree."""
    lane_entries = lane_entries_module()
    if "/" in name_or_path:
        entry = lane_entries.entry_containing(name_or_path)
        if entry is None:
            raise LaneCoreError(f"no lane containing {name_or_path}")
        return entry
    entry = lane_entries.entry(name_or_path)
    if entry is None:
        raise LaneCoreError(f"no lane named {name_or_path}")
    return entry


def close_lane(name_or_path, *, wait=0, check_only=False, delete_branch=True):
    """Atomically verify and remove a finished lane's worktree, branch (if merged), and lane entry."""
    entry = resolve_lane_entry(name_or_path)
    name = entry["name"]
    worktree = entry["worktree"]
    main_checkout = entry["main_checkout"]
    branch = entry["branch"]
    lane_entries = lane_entries_module()

    inspection = inspect_lane(entry)
    if not inspection.worktree_exists:
        if check_only:
            return {"name": name, "verdict": "remove", "reason": None, "worktree_exists": False}
        lane_entries.remove_entry(name)
        return {"name": name, "closed": True, "worktree_removed": False, "branch_deleted": False, "entry_removed": True}

    if not inspection.can_close:
        if check_only:
            return {"name": name, "verdict": "keep", "reason": inspection.keep_reason, "worktree_exists": True}
        raise LaneCoreError(f"kept {name}: {inspection.keep_reason}")

    if check_only:
        return {"name": name, "verdict": "remove", "reason": None, "worktree_exists": True}

    if wait > 0:
        import worktree_processes

        worktree_processes.wait_for_processes_to_leave(worktree, wait)

    removed = run_git(main_checkout, "worktree", "remove", worktree)
    if removed.returncode != 0:
        raise LaneCoreError(f"git worktree remove failed: {first_output_line(removed.stderr)}")

    branch_deleted = False
    if delete_branch and inspection.merged and inspection.tip:
        deleted = run_git(main_checkout, "update-ref", "-d", f"refs/heads/{branch}", inspection.tip)
        branch_deleted = deleted.returncode == 0

    lane_entries.remove_entry(name)
    return {
        "name": name,
        "closed": True,
        "worktree_removed": True,
        "branch_deleted": branch_deleted,
        "entry_removed": True,
    }


def _default_closer(lane):
    try:
        close_lane(lane["name"])
    except LaneCoreError as error:
        return "kept", str(error)
    return "closed", None


def sweep_lanes(
    lanes,
    *,
    deadline_seconds=DEFAULT_DEADLINE_SECONDS,
    command_timeout=COMMAND_TIMEOUT_SECONDS,
    closer=None,
):
    """Evaluate every lane through `inspect_lane` and close finished ones until the deadline."""
    deadline = time.monotonic() + deadline_seconds

    def seconds_left():
        return deadline - time.monotonic()

    compare_refs = CompareRefs(timeout_fn=seconds_left, command_timeout=command_timeout)
    close_fn = closer if closer is not None else _default_closer
    results = []
    for lane in lanes:
        name = lane["name"]
        try:
            remaining = seconds_left()
            if remaining <= 0 and pathlib.Path(lane["worktree"]).is_dir():
                raise LaneCoreError(DEADLINE_REASON)
            step_timeout = min(command_timeout, max(0.1, remaining))
            inspection = inspect_lane(lane, compare_refs=compare_refs, timeout=step_timeout)
            reason = inspection.keep_reason
        except LaneCoreError as error:
            reason = str(error)

        if reason is not None:
            results.append((name, "kept", reason))
            continue
        if seconds_left() <= 0:
            results.append((name, "kept", DEADLINE_REASON))
            continue
        outcome, detail = close_fn(lane)
        results.append((name, outcome, detail))
    return results
