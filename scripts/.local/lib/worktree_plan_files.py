"""The untracked and git-ignored plan files a finished lane leaves in its worktree, for herdr-worktree-prune."""
from __future__ import annotations

import dataclasses
import pathlib

from worktree_git import git

PLAN_ROOT = "docs/plans/"


def plan_folder(tree):
    """The plan folder (the plan root plus `<lane>/`) a finished lane leaves plan files in. <lane> is the last `/`
    segment of the tree's branch."""
    lane = tree.branch.rsplit("/", 1)[-1]
    return f"{PLAN_ROOT}{lane}/"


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


def is_lane_plan_file(tree, name):
    """True for a listed file inside the tree's own plan folder; a name ending in `/` is a nested repository."""
    return name.startswith(plan_folder(tree)) and not name.endswith("/")


def untracked_plan_files(tree):
    """The untracked and ignored files (relative to the tree) under the tree's plan folder, or the reason they
    cannot be listed as a string."""
    names = plan_root_files(tree)
    if isinstance(names, str):
        return names
    folder = plan_folder(tree)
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
