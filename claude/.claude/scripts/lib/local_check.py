"""A repo's quality check, whether CI runs its full suite, and the branches that push without review, named in the
machine-local `CLAUDE.local.md`, never in the repo.

One entry per line: ``Quality check (<repo name>): `<command>` ``, `Full suite (<repo name>): CI` or
`Push without review (<repo name>): <branch>[, <branch>]`, as a bare line or a list item. The repo name is the folder
name of the repo's main checkout, found through the git common dir, so a linked worktree with another folder
name matches the same entry. HOME comes from the environment."""

import os
import pathlib
import re
import sys

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parent)]

import script_utils

LOCAL_FILE = pathlib.Path(".claude") / "CLAUDE.local.md"
# group 1 is the repo name, group 2 the command.
LOCAL_CHECK_LINE = re.compile(r"^\s*[-*]?\s*Quality check \(([^)]+)\):\s*`([^`]+)`", re.I | re.M)
# group 1 is the repo name.
LOCAL_SUITE_IN_CI_LINE = re.compile(r"^\s*[-*]?\s*Full suite \(([^)]+)\):\s*`?CI`?\s*$", re.I | re.M)
# group 1 is the repo name, group 2 the comma-separated branch names.
LOCAL_UNREVIEWED_PUSH_LINE = re.compile(r"^\s*[-*]?\s*Push without review \(([^)]+)\):[ \t]*(.*)$", re.I | re.M)


def main_checkout_name(repo):
    """The folder name of the main checkout of the repo that holds `repo`: that of a linked worktree's main checkout
    too. Outside git, or with a git that cannot answer, the folder name of `repo` itself."""
    repo_path = pathlib.Path(repo).resolve()
    main_dir = script_utils.main_checkout_dir(repo_path)
    if main_dir is None:
        return repo_path.name
    if main_dir.is_bare:
        return main_dir.folder.name.removesuffix(".git")
    return main_dir.folder.name


def _local_file_text(repo):
    """(the text of the home folder's CLAUDE.local.md, the repo's entry name), or (None, None) with no such file."""
    home = pathlib.Path(os.environ.get("HOME") or pathlib.Path.home())
    local_file = home / LOCAL_FILE
    if not local_file.is_file():
        return None, None

    return local_file.read_text(errors="replace"), main_checkout_name(repo)


def local_check_command(repo):
    """The command of the repo's entry in the home folder's CLAUDE.local.md, or None when the file or the entry is
    missing."""
    text, repo_name = _local_file_text(repo)
    if text is None:
        return None

    for match in LOCAL_CHECK_LINE.finditer(text):
        if match.group(1).strip() == repo_name:
            return match.group(2)
    return None


def local_full_suite_in_ci(repo):
    """True when the home folder's CLAUDE.local.md holds the repo's `Full suite (<repo name>): CI` entry."""
    text, repo_name = _local_file_text(repo)
    if text is None:
        return False

    return any(match.group(1).strip() == repo_name for match in LOCAL_SUITE_IN_CI_LINE.finditer(text))


def local_unreviewed_push_branches(repo):
    """The branch names the repo's `Push without review (<repo name>): <branch>[, <branch>]` entries in the home
    folder's CLAUDE.local.md list; empty when the file or the entry is missing."""
    text, repo_name = _local_file_text(repo)
    if text is None:
        return frozenset()

    branches = set()
    for match in LOCAL_UNREVIEWED_PUSH_LINE.finditer(text):
        if match.group(1).strip() != repo_name:
            continue
        names = (name.strip().strip("`") for name in match.group(2).split(","))
        branches.update(name for name in names if name)
    return frozenset(branches)
