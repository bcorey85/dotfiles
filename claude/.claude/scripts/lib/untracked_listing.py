"""The untracked files of a work tree, each read as numbered text lines or marked with why it is not text."""

import base64
import os
from typing import NamedTuple

import change_added_ranges
import script_utils

MAX_SNAPSHOT_BYTES = 256 * 1024


class UntrackedListError(Exception):
    """git could not list the untracked files."""


class UntrackedFile(NamedTuple):
    path: str
    added_lines: list  # (line number, text) pairs; empty unless kind is UNTRACKED_TEXT
    kind: str  # why a file is not read as text (change_added_ranges.UNTRACKED_*); UNTRACKED_TEXT for text


def untracked_files(root, error_type=UntrackedListError):
    """Untracked files git does not ignore, root-relative; a symlink, a non-regular entry or a file that cannot be
    read as UTF-8 text is listed with its kind and no lines. Raises error_type when git cannot list them."""
    names = script_utils.untracked_paths(root)
    if names is None:
        raise error_type(f"git could not list the untracked files in {root}")
    return [classify_untracked(root, name) for name in names]


def classify_untracked(root, name):
    """One untracked file, with its lines when it is a regular UTF-8 text file."""
    read = change_added_ranges.read_untracked(root, name)
    return UntrackedFile(name, read.lines, read.kind)


def snapshot_untracked(repo, paths):
    snap = {}
    for rel_path in paths:
        abs_path = os.path.join(repo, rel_path)
        if not os.path.isfile(abs_path) or os.path.getsize(abs_path) > MAX_SNAPSHOT_BYTES:
            continue
        with open(abs_path, "rb") as handle:
            snap[rel_path] = base64.b64encode(handle.read()).decode("ascii")
    return snap


def restore_deleted_untracked(repo, snapshot, fix_targets):
    restored = []
    for rel_path, encoded in snapshot.items():
        if rel_path in fix_targets:
            continue
        abs_path = os.path.join(repo, rel_path)
        if os.path.exists(abs_path):
            continue
        os.makedirs(os.path.dirname(abs_path), exist_ok=True)
        script_utils.write_text_atomically(abs_path, base64.b64decode(encoded))
        restored.append(rel_path)
    return sorted(restored)
