"""Find a git repository nested inside a folder."""

from __future__ import annotations

import os


def _raise_walk_error(error):
    raise error


def find_nested_repo(tree_path, ignored):
    """The folder (relative to the tree, ending in `/`) of the first `.git` entry under the ignored folder, or None.

    `git status --ignored` prints an ignored folder with a trailing `/` and an ignored file without one; a file
    is skipped. Symlinks are not followed. A `.git` file or folder both count: git worktree remove would delete
    the repository with the folder. Raises OSError when a folder under `ignored` cannot be read."""
    if not ignored.endswith("/"):
        return None
    top = os.path.join(tree_path, ignored)
    for folder, subfolders, files in os.walk(top, followlinks=False, onerror=_raise_walk_error):
        subfolders.sort()
        if ".git" in subfolders or ".git" in files:
            relative = os.path.relpath(folder, tree_path)
            return relative + "/"
    return None
