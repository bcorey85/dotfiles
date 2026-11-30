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


def is_plan_file_entry(entry, plan_entry_prefix):
    """An untracked file under the plan folder. A directory entry (ending in `/`, a nested repo) is not one."""
    return entry.startswith(plan_entry_prefix) and not entry.endswith("/")


def is_ignored_plan_entry(entry, folder):
    """A `!! ` status entry for the plan folder, a file or folder inside it, or a folder that holds it
    (such as an ignored `docs/plans/`)."""
    if not entry.startswith("!! "):
        return False
    ignored = entry[3:]
    return ignored.startswith(folder) or (ignored.startswith(PLAN_ROOT) and folder.startswith(ignored))


def untracked_plan_files(tree):
    """The untracked files (relative to the tree, ignored ones left out) under the tree's plan folder, or the
    reason they cannot be listed as a string."""
    folder = plan_folder(tree)
    listed = git(tree.path, "ls-files", "--others", "--exclude-standard", "-z", "--", folder)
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
