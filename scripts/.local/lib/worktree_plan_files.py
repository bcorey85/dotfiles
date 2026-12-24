"""The untracked and git-ignored plan files a finished lane leaves in its worktree, for herdr-worktree-prune and
lane_core."""

from __future__ import annotations

import dataclasses
import pathlib

from worktree_git import git

PLAN_ROOT = "docs/plans/"
PLAN_FILES_NAMED = 3


def plan_folder(tree):
    """The plan folder a finished lane leaves plan files in: the plan root plus the last `/` segment of the tree's
    branch."""
    last_segment = tree.branch.rsplit("/", 1)[-1]
    return f"{PLAN_ROOT}{last_segment}/"


def folder_of(name):
    """The plan folder (the plan root plus one segment and `/`) that the listed name sits in, or None for a name
    directly under the plan root."""
    segment, slash, _ = name.removeprefix(PLAN_ROOT).partition("/")
    if not slash:
        return None
    return f"{PLAN_ROOT}{segment}/"


def tip_commit_time(tree):
    """The commit time (epoch seconds) of the tree's HEAD, or None when git cannot read it."""
    shown = git(tree.path, "log", "-1", "--format=%ct", "HEAD")
    if shown.returncode != 0 or not shown.stdout.strip().isdigit():
        return None
    return int(shown.stdout.strip())


def written_before(tree, names, moment):
    """True when every listed name was last modified no later than `moment` (epoch seconds)."""
    tree_root = pathlib.Path(tree.path)
    try:
        return all((tree_root / name).stat().st_mtime <= moment for name in names)
    except OSError:
        return False


def own_plan_folder(tree, names):
    """The plan folder of the tree's lane among the listed names: the folder named for the branch, or else the only
    folder they sit in when no file in it changed after the tip commit. A plan named for a ticket, not the branch,
    is then still the lane's own."""
    named = plan_folder(tree)
    folders = {folder_of(name) for name in names}
    if named in folders or len(folders) != 1:
        return named
    only = folders.pop()
    if only is None:
        return named
    tip_time = tip_commit_time(tree)
    if tip_time is None or not written_before(tree, names, tip_time):
        return named
    return only


def is_plan_file_entry(entry):
    """A `git status` entry for one untracked file under the plan root; plan_root_files lists it. An entry
    ending in `/` is a nested repository, not one."""
    return entry.startswith(f"?? {PLAN_ROOT}") and not entry.endswith("/")


def plan_root_files(tree):
    """Every file under the plan root that git does not track, ignored ones included (a nested repository is
    listed as a name ending in `/`), or the reason they cannot be listed as a string."""
    listed = git(tree.path, "ls-files", "--others", "-z", "--", PLAN_ROOT)
    if listed.returncode != 0:
        return f"git ls-files failed: {listed.stderr.strip()}"
    return [name for name in listed.stdout.split("\0") if name]


def lane_plan_files(tree, names):
    """The listed files inside the tree's own plan folder; a name ending in `/` is a nested repository."""
    folder = own_plan_folder(tree, names)
    return [name for name in names if name.startswith(folder) and not name.endswith("/")]


def held_plan_files(tree, names, *, leftover):
    """The listed plan files that keep the tree: those outside its own plan folder, and every one while `leftover()`
    says the lane's own may not be deleted yet."""
    lane_files = lane_plan_files(tree, names)
    if lane_files and not leftover():
        return names
    return [name for name in names if name not in lane_files]


def held_plan_files_reason(held):
    shown = ", ".join(held[:PLAN_FILES_NAMED])
    more = f" and {len(held) - PLAN_FILES_NAMED} more" if len(held) > PLAN_FILES_NAMED else ""
    return f"uncommitted changes: {len(held)} plan files stay: {shown}{more}"


def untracked_plan_files(tree):
    """The untracked and ignored files (relative to the tree) under the tree's plan folder, or the reason they
    cannot be listed as a string."""
    names = plan_root_files(tree)
    if isinstance(names, str):
        return names
    folder = own_plan_folder(tree, names)
    return [name for name in names if name.startswith(folder)]


@dataclasses.dataclass
class PlanFileDeletion:
    deleted: list
    failure: str | None


def delete_plan_files(tree):
    """Delete the untracked and ignored files under the tree's plan folder. Names the files removed and why
    it stopped, if so."""
    names = untracked_plan_files(tree)
    if isinstance(names, str):
        return PlanFileDeletion([], names)
    directories = [name for name in names if name.endswith("/")]
    if directories:
        return PlanFileDeletion([], f"it holds a nested repository: {directories[0]}")
    tree_root = pathlib.Path(tree.path)
    deleted = []
    for name in names:
        try:
            (tree_root / name).unlink()
        except OSError as error:
            return PlanFileDeletion(deleted, f"cannot delete {name}: {error}")
        deleted.append(name)
    return PlanFileDeletion(deleted, None)
