"""The untracked plan files a finished lane leaves in its worktree, for herdr-worktree-prune."""
from __future__ import annotations

import dataclasses
import pathlib

from worktree_git import git

PLAN_ROOT = "docs/plans/"


def plan_folder(tree):
    """`docs/plans/<lane>/`, the folder a finished lane leaves untracked plan files in. <lane> is the last `/`
    segment of the tree's branch."""
    lane = tree.branch.rsplit("/", 1)[-1]
    return f"{PLAN_ROOT}{lane}/"


def holds_plan_files(tree):
    """True when the tree has a file anywhere under the plan root."""
    plan_root = pathlib.Path(tree.path) / PLAN_ROOT
    return any(item.is_file() for item in plan_root.rglob("*"))


def is_plan_entry(entry, tree):
    """A `git status` entry the plan files account for: an untracked file under the plan folder (a `?? ` entry
    ending in `/` is a nested repo, not one), or an ignored entry for the folder, something inside it, or an
    ancestor of it. An ignored ancestor of the plan root (such as `docs/`) counts only when the tree holds files
    under the plan root."""
    folder = plan_folder(tree)
    if entry.startswith("?? "):
        return entry.startswith(f"?? {folder}") and not entry.endswith("/")
    if not entry.startswith("!! "):
        return False
    ignored = entry[3:]
    if ignored.startswith(folder):
        return True
    if not folder.startswith(ignored):
        return False
    return ignored.startswith(PLAN_ROOT) or holds_plan_files(tree)


def untracked_plan_files(tree):
    """The files (relative to the tree, ignored ones included) under the tree's plan folder that git does not
    track, or the reason they cannot be listed as a string."""
    folder = plan_folder(tree)
    listed = git(tree.path, "ls-files", "--others", "-z", "--", folder)
    if listed.returncode != 0:
        return f"git ls-files failed: {listed.stderr.strip()}"
    return [name for name in listed.stdout.split("\0") if name]


@dataclasses.dataclass
class PlanFileDeletion:
    deleted: list
    failure: str | None


def delete_plan_files(tree):
    """Delete the untracked files under the tree's plan folder. Names the files removed and why it stopped, if so."""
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
