"""The working-tree state of a git repo before and after a command, and the report of what the command changed: a
tracked file it rewrote and a file it created are named, and both stay as they are; restore_deleted puts back the
clean tracked files it deleted. Any repo, any command."""

import hashlib
import json
import os
import pathlib
import shutil
import tempfile

from numstat import changed_lines_by_path
from script_utils import GitCallError, git_output, git_path, repo_root, run_or_raise

UNTRACKED = "??"
# The hash of a file that exists but cannot be read.
UNREADABLE = "unreadable"
# A rename or copy entry in `git status --porcelain -z`, in the index column or the work tree column, is followed by a
# second entry that holds the old path.
RENAME_CODES = ("R", "C")
# How many paths one `git hash-object` call gets, so a big dirty tree stays under the OS argument limit.
HASH_CHUNK_SIZE = 1000
# The three lists changes_since returns, in order.
CHANGE_KINDS = ("changed", "rewrote_edited", "created")


def status_entries(root, strict=False):
    """({path: two-letter status}, {new path: old path} of each rename or copy) of every dirty or untracked file,
    paths relative to the work tree root. A failed `git status` reads as no dirty file, or raises GitCallError with
    `strict`."""
    output = git_output(root, "status", "--porcelain", "-z", "--find-renames", "--untracked-files=all")
    if output is None and strict:
        raise GitCallError(f"`git status` failed in {root}")
    output = output or ""
    entries = output.split("\0")
    codes = {}
    origins = {}
    index = 0
    while index < len(entries):
        entry = entries[index]
        index += 1
        if len(entry) < 4:
            continue

        code, path = entry[:2], entry[3:]
        codes[path] = code
        if code[0] in RENAME_CODES or code[1] in RENAME_CODES:
            origins[path] = entries[index]
            index += 1
    return codes, origins


def status_codes(root, strict=False):
    """{path: two-letter status} of every dirty or untracked file, paths relative to the work tree root. `strict`
    raises GitCallError when `git status` fails."""
    return status_entries(root, strict)[0]


def staged_paths(root):
    """The paths the index holds changes for: the index status column is neither blank nor untracked."""
    return [name for name, code in status_codes(root).items() if code[0] not in " ?"]


def file_hash(root, path):
    """The SHA-256 of the file's bytes, None when it does not exist, or UNREADABLE when it cannot be read."""
    target = root / path
    if not target.is_file():
        return None

    try:
        return hashlib.sha256(target.read_bytes()).hexdigest()
    except OSError:
        return UNREADABLE


def working_tree_changes(root):
    """{path: {"code", "hash", "added", "deleted", "new"}} of every dirty or untracked file against HEAD, from one scan.

    code is the two-letter status. hash is the git blob hash of the content the path reads now (what
    `git hash-object <path>` prints): a symlink to a file hashes as that file's bytes, not as the link text. It is None
    when nothing readable as a file is there: the path is gone, is a folder, or is a symlink to nothing. added and
    deleted are git's numstat counts for a tracked file (0 for a binary one) and, for an untracked file, its whole
    line count as bytes.splitlines counts it (\\n, \\r and \\r\\n each end a line). new is True for an untracked file
    and one added to the index, intent-to-add included. A renamed file is listed under its new path only, with just
    the lines the rename edited: a pure rename adds none."""
    root = pathlib.Path(root)
    codes = status_codes(root)
    counts = changed_lines_by_path(git_output(root, "diff", "--numstat", "-z", "--find-renames", "HEAD") or "")
    existing = [path for path in codes if (root / path).is_file()]

    # An untracked file that cannot be read stops the scan with the OS error.
    for path in existing:
        if codes[path] == UNTRACKED:
            counts[path] = (len((root / path).read_bytes().splitlines()), 0)

    printed_lines = []
    for start in range(0, len(existing), HASH_CHUNK_SIZE):
        printed = git_output(root, "hash-object", "--", *existing[start : start + HASH_CHUNK_SIZE])
        if printed is None:
            raise RuntimeError(f"`git hash-object` failed in {root} for the dirty files")

        printed_lines.extend(printed.splitlines())

    blob_hashes = dict(zip(existing, printed_lines, strict=True))
    changes = {}
    for path, code in codes.items():
        added, deleted = counts.get(path, (0, 0))
        is_new = code == UNTRACKED or "A" in code
        changes[path] = {"code": code, "hash": blob_hashes.get(path), "added": added, "deleted": deleted, "new": is_new}
    return changes


class WorkTreeTreeError(RuntimeError):
    """A git call that work_tree_tree needs failed."""


def work_tree_tree(repo):
    """The tree object id of the work tree as it stands: tracked edits and untracked files included, gitignored files
    left out. If Git cannot resolve the index path, raise WorkTreeTreeError. Otherwise, copy the index if it exists
    or start with an empty scratch index. The real index is never written."""
    root = repo_root(repo)
    if root is None:
        raise WorkTreeTreeError(f"{repo} is not inside a git work tree")

    real_index = git_path(repo, "index")
    if real_index is None:
        raise WorkTreeTreeError(f"`git rev-parse --git-path index` failed in {repo}")

    with tempfile.TemporaryDirectory(prefix="work-tree-tree-") as scratch_folder:
        scratch_index = pathlib.Path(scratch_folder) / "index"
        if real_index.is_file():
            shutil.copyfile(real_index, scratch_index)
        scratch_env = {**os.environ, "GIT_INDEX_FILE": str(scratch_index)}
        run_or_raise(["git", "add", "-A"], WorkTreeTreeError, cwd=repo, check=True, env=scratch_env)
        written = run_or_raise(["git", "write-tree"], WorkTreeTreeError, cwd=repo, check=True, env=scratch_env)
        return written.stdout.strip()


def save_snapshot(repo, ref):
    """The commit that stands for the work tree: HEAD on a clean tree, else a commit of work_tree_tree on HEAD kept
    under `ref`. Raises WorkTreeTreeError, or GitCallError when `git status` fails."""
    root = repo_root(repo)
    if root is None:
        raise WorkTreeTreeError(f"{repo} is not inside a git work tree")

    head = git_output(root, "rev-parse", "--verify", "HEAD")
    if not head:
        raise WorkTreeTreeError(f"`git rev-parse HEAD` failed in {root}")

    if not status_codes(root, strict=True):
        return head

    tree = work_tree_tree(root)
    commit_argv = ["git", "commit-tree", tree, "-p", head, "-m", f"snapshot {ref}"]
    committed = run_or_raise(commit_argv, WorkTreeTreeError, cwd=root, check=True)
    snapshot = committed.stdout.strip()
    run_or_raise(["git", "update-ref", ref, snapshot], WorkTreeTreeError, cwd=root, check=True)
    return snapshot


def take(repo):
    """The state to compare against later: the work tree root, every dirty file's status, and a hash of each dirty
    file, tracked or untracked. None when the repo is not in a git work tree."""
    root = repo_root(repo)
    if root is None:
        return None

    codes = status_codes(root)
    dirty_hashes = {path: file_hash(root, path) for path in codes}
    return {"root": root, "codes": codes, "hashes": dirty_hashes}


def changes_since(before):
    """What a command changed since `before` (from take), as (changed, rewrote_edited, created) paths; nothing is
    undone. A tracked file that was clean and is modified now is changed. A tracked file that was dirty before (it
    holds someone's edits) and now holds other bytes, or is back to the index, is rewrote_edited, and so is an
    untracked file that was there before and now holds other bytes. An untracked file that was not there is created.
    All three lists are sorted and empty for a `before` of None."""
    if before is None:
        return [], [], []

    root = before["root"]
    after = status_codes(root)
    changed = []
    for path, code in after.items():
        is_clean_before = path not in before["codes"]
        is_worktree_change = code != UNTRACKED and code[1] != " "
        if is_clean_before and is_worktree_change:
            changed.append(path)

    rewrote_edited = [path for path, saved_hash in before["hashes"].items() if file_hash(root, path) != saved_hash]
    created = [path for path, code in after.items() if code == UNTRACKED and path not in before["codes"]]
    return sorted(changed), sorted(rewrote_edited), sorted(created)


def restore_deleted(before):
    """Put back from the index each tracked file that was clean at `before` (from take) and is gone now, and return
    those paths. A file that was already dirty or deleted at `before` is never touched."""
    changed, _rewrote_edited, _created = changes_since(before)
    if not changed:
        return []

    root = before["root"]
    deleted = [path for path in changed if not os.path.lexists(root / path)]
    if deleted:
        # Literal pathspecs: a name holding `*` or `[` would otherwise also match, and reset, other files.
        run_or_raise(["git", "--literal-pathspecs", "checkout", "--", *deleted], GitCallError, cwd=root, check=True)
    return deleted


if __name__ == "__main__":
    try:
        print(json.dumps(work_tree_tree(pathlib.Path.cwd())))
    except (WorkTreeTreeError, OSError) as error:
        raise SystemExit(str(error)) from error
