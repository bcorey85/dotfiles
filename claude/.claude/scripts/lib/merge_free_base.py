"""merge_free_base.py: a base commit for a review diff that leaves out what merge commits brought in.

`merge_free_base(repo, base)` returns `base` itself when `base..HEAD` holds no merge commit. Otherwise it folds each
merged-in parent into the base, oldest merge first: the tree of `git merge-tree --write-tree <base> <parent>` is made a
commit object with `git commit-tree` (no ref, so nothing in the repo points at it). `git diff <that commit>` then shows
the branch's own change and not the merged-in branch's, except as the notes-path rule below says. Only first-parent
merges are listed: a merged-in tip already holds what the merges inside its own branch brought.

If every conflicted path satisfies `notes_paths.is_notes_path` using the list committed at HEAD, the fold
takes the merged-in parent's side of each conflict, or deletes the path when that
parent has no entry; the conflict entries come from `git merge-tree --write-tree -z` and the resolved tree is written
through a temporary index. On a notes page on which a merged-in parent conflicts with the base folded so far, the
base holds only that parent's side of the page, so the diff can also show page changes the base already held: the
branch's own from before the base, or those of an earlier parent that the later parent does not hold. Every git call
of the fold runs at the repo's top level, so the paths read as root-relative. A conflict in any other path raises
MergeConflictError naming the conflicted paths; a conflict that git lists no path for raises it with git's stderr,
or `git named no conflicted path` when stderr is empty.

A merge that comes before the last first-parent merge whose merged-in parent is the base or holds it as an ancestor
was reconciled with the base by that later merge. A parent of such a merge that conflicts with the base (typically a
sibling branch the base took in by squash-merge, then edited) is left out of the fold and raises nothing; one that
folds cleanly is still folded, so a sibling the base never took in stays out of the diff. Every merge after the last
base merge folds or raises as above.

`resolve_base(repo, base, name)` replaces a base that is no ancestor of HEAD with its merge base with HEAD, and
returns a `BaseResolution` that says whether the base moved.
"""

import os
import subprocess
import tempfile
from typing import NamedTuple

import notes_paths
import script_utils

GIT_USER = ("-c", "user.name=review", "-c", "user.email=review@localhost")
MERGE_TREE_CONFLICT_EXIT = 1
GIT_VERSION_NEED = "`git merge-tree --write-tree` needs git 2.38 or later"


class MergeConflictError(Exception):
    """A merged-in parent that does not merge cleanly into the base, in a path that is no notes path or with no
    conflicted path named by git; `merge` is the merge commit that holds it."""

    def __init__(self, merge, parent, detail):
        super().__init__(
            f"merge commit {merge} (its merged-in parent {parent}) does not merge cleanly into the "
            f"review base: {detail}"
        )
        self.merge = merge


class MergeBaseGitError(Exception):
    """A git call that failed for a reason other than a merge conflict."""


class NoMergeBaseError(Exception):
    """A base that shares no history with HEAD, so no merge base exists. The message names the recovery command."""


class BaseResolution(NamedTuple):
    """`given` is the base as the caller named it, `commit` the commit that name resolved to, and `used` the commit
    the review diffs against."""

    given: str
    commit: str
    used: str

    def given_if_moved(self):
        """`given` when `used` is not the commit that `given` named, else None."""
        if self.used == self.commit:
            return None
        return self.given


def _git(repo, *args):
    return subprocess.run(
        ["git", *args],
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
        encoding="utf-8",
        errors="surrogateescape",
    )


def resolve_base(repo, base, name=None):
    """BaseResolution(given, commit, used): `commit` is `base`; `used` is `base` when it is an ancestor of HEAD, else
    `git merge-base HEAD base`, so a base ref whose tip moved ahead does not show its own unmerged commits as
    reverts. Raises NoMergeBaseError when HEAD and `base` share no history, and MergeBaseGitError when git fails.
    `name` is the base as given (`given`, and how the error calls it), `base` when None."""
    name = name or base
    ancestor = _git(repo, "merge-base", "--is-ancestor", base, "HEAD")
    if ancestor.returncode == 0:
        return BaseResolution(name, base, base)
    if ancestor.returncode != 1:
        raise MergeBaseGitError(f"git merge-base --is-ancestor {base} HEAD failed: {ancestor.stderr.strip()}")

    found = _git(repo, "merge-base", "HEAD", base)
    if found.returncode == 1:
        raise NoMergeBaseError(
            f"HEAD and the review base {name} have no merge base, so no diff against it holds only "
            f"the branch's own change. Run `git merge-base HEAD {name}` to confirm, then pass a "
            "--base that shares history with HEAD (fetch it first when it is a remote ref)."
        )
    if found.returncode != 0:
        raise MergeBaseGitError(f"git merge-base HEAD {base} failed: {found.stderr.strip()}")
    return BaseResolution(name, base, found.stdout.strip())


def merge_commits(repo, base):
    """The first-parent merge commits of base..HEAD, oldest first. Raises MergeBaseGitError when git cannot list
    them."""
    listed = _git(repo, "rev-list", "--merges", "--first-parent", "--reverse", f"{base}..HEAD")
    if listed.returncode != 0:
        raise MergeBaseGitError(f"git rev-list --merges {base}..HEAD failed: {listed.stderr.strip()}")
    return listed.stdout.split()


def merged_in_parents(repo, merge):
    """The parents of `merge` after its first. Raises MergeBaseGitError when git cannot list them."""
    listed = _git(repo, "rev-list", "--parents", "-n", "1", merge)
    if listed.returncode != 0:
        raise MergeBaseGitError(f"git rev-list --parents {merge} failed: {listed.stderr.strip()}")
    return listed.stdout.split()[2:]


class ConflictEntry(NamedTuple):
    """One conflicted stage of a path in `git merge-tree` output; stage 3 is the merged-in parent's."""

    mode: str
    object_id: str
    stage: str
    path: str


class MergeTreeResult(NamedTuple):
    """`entries` are the conflicted stages and `conflict_paths` the paths of the CONFLICT messages."""

    tree: str
    entries: list
    conflict_paths: list


def parse_merge_tree(merge_tree_output):
    """The MergeTreeResult of `git merge-tree --write-tree -z` output: the tree id; one `<mode> <id> <stage>TAB<path>`
    entry per conflicted stage, each NUL-ended, up to an empty field; then the message records
    `<count> NUL <paths> NUL <type> NUL <message> NUL`. A clean merge has no entries."""
    fields = merge_tree_output.split("\0")
    position = 1
    entries = []
    while position < len(fields) and fields[position]:
        mode_id_stage, _, path = fields[position].partition("\t")
        mode, object_id, stage = mode_id_stage.split()
        entries.append(ConflictEntry(mode, object_id, stage, path))
        position += 1

    position += 1
    conflict_paths = []
    while position < len(fields) and fields[position]:
        count = int(fields[position])
        paths = fields[position + 1 : position + 1 + count]
        kind = fields[position + 1 + count]
        position += count + 3
        if kind.startswith("CONFLICT"):
            conflict_paths.extend(paths)
    return MergeTreeResult(fields[0], entries, conflict_paths)


def parent_index_records(entries, null_id):
    """The `git update-index --index-info -z` records that set each conflicted path to its stage-3 entry, or remove it
    when the parent has none."""
    parent_entries = {entry.path: entry for entry in entries if entry.stage == "3"}
    records = []
    for path in dict.fromkeys(entry.path for entry in entries):
        parent_entry = parent_entries.get(path)
        if parent_entry is None:
            records.append(f"0 {null_id}\t{path}\0")
            continue
        records.append(f"{parent_entry.mode} {parent_entry.object_id}\t{path}\0")
    return records


def take_parent_side(top, merge_result):
    """The id of the merge tree with each conflicted path set to the parent's entry, written through a temporary index
    so the repo's own index stays as it is."""
    null_id = "0" * len(merge_result.tree)
    index_info = "".join(parent_index_records(merge_result.entries, null_id))
    with tempfile.TemporaryDirectory() as folder:
        env = {**os.environ, "GIT_INDEX_FILE": os.path.join(folder, "index")}
        script_utils.run_or_raise(
            ["git", "read-tree", merge_result.tree], MergeBaseGitError, cwd=top, check=True, env=env
        )
        script_utils.run_or_raise(
            ["git", "update-index", "-z", "--index-info"],
            MergeBaseGitError,
            cwd=top,
            check=True,
            env=env,
            stdin=os.fsencode(index_info),
            as_bytes=True,
        )
        written = script_utils.run_or_raise(["git", "write-tree"], MergeBaseGitError, cwd=top, check=True, env=env)
        return written.stdout.strip()


def resolve_notes_conflicts(top, merge, parent, merge_result, stderr):
    """The tree id of a conflicted merge when every conflicted path is a notes path (notes_paths.is_notes_path, with
    the list committed at HEAD), each taken from `parent`. Raises MergeConflictError, naming the conflicted paths, or
    with git's stderr, or `git named no conflicted path` when stderr is empty and git names no path."""
    named_paths = [entry.path for entry in merge_result.entries] + merge_result.conflict_paths
    conflicted = list(dict.fromkeys(named_paths))
    if not conflicted:
        raise MergeConflictError(merge, parent, stderr.strip() or "git named no conflicted path")
    declared = notes_paths.reported_notes_list(top, "merge-free-base")
    for path in conflicted:
        if not notes_paths.is_notes_path(path, declared):
            raise MergeConflictError(merge, parent, "conflicts in " + ", ".join(conflicted))
    return take_parent_side(top, merge_result)


def commit_of_tree(top, tree, parents, message):
    """A commit object (no ref) with `tree` and `parents`. Raises MergeBaseGitError when git fails."""
    parent_args = [arg for parent in parents for arg in ("-p", parent)]
    made = _git(top, *GIT_USER, "commit-tree", "--no-gpg-sign", tree, *parent_args, "-m", message)
    if made.returncode != 0:
        raise MergeBaseGitError(f"git commit-tree for {tree} failed: {made.stderr.strip()}")
    return made.stdout.strip()


def fold_parent(top, merge, current, parent):
    """The commit that folds `parent` into `current`. A conflict only in notes paths takes `parent`'s side of each
    path. Raises MergeConflictError when any other path conflicts or git names none, and MergeBaseGitError when git
    fails otherwise."""
    merged = _git(top, "merge-tree", "--write-tree", "-z", "--allow-unrelated-histories", current, parent)
    if merged.returncode not in (0, MERGE_TREE_CONFLICT_EXIT):
        raise MergeBaseGitError(
            f"git merge-tree of {current} and {parent} failed (exit {merged.returncode}): "
            f"{merged.stderr.strip()}. {GIT_VERSION_NEED}."
        )
    merge_result = parse_merge_tree(merged.stdout)
    tree = merge_result.tree
    if merged.returncode == MERGE_TREE_CONFLICT_EXIT:
        tree = resolve_notes_conflicts(top, merge, parent, merge_result, merged.stderr)
    return commit_of_tree(top, tree, [current, parent], f"review base: {parent} folded in")


def holds_base(top, base, parent):
    """Whether `parent` is `base` or has `base` as an ancestor. Raises MergeBaseGitError when git fails."""
    ancestor = _git(top, "merge-base", "--is-ancestor", base, parent)
    if ancestor.returncode in (0, 1):
        return ancestor.returncode == 0
    raise MergeBaseGitError(f"git merge-base --is-ancestor {base} {parent} failed: {ancestor.stderr.strip()}")


def reconciled_merge_count(top, base, merges):
    """How many of `merges` (oldest first) come up to and including the last one that merged in the base or a
    descendant of it. Each of those was reconciled with the base by that merge."""
    count = 0
    for position, merge in enumerate(merges, start=1):
        for parent in merged_in_parents(top, merge):
            if holds_base(top, base, parent):
                count = position
    return count


def merge_free_base(repo, base):
    """`base`, or a commit object whose tree has every merged-in parent of base..HEAD folded into `base` (a notes
    page on which a merged-in parent conflicts with the base folded so far keeps only that parent's side; see the
    module docstring). Raises
    MergeConflictError, naming the merge, when a parent conflicts in a path that is no notes path or git names no
    conflicted path, and MergeBaseGitError when git fails or `repo` is in no work tree. A merge up to the last one that
    merged in the base is skipped, not raised, when its parent conflicts (see the module docstring)."""
    top = script_utils.repo_root(repo)
    if top is None:
        raise MergeBaseGitError(f"{repo} is in no git work tree, so no review base can be folded there.")
    current = base
    merges = merge_commits(top, base)
    reconciled_count = reconciled_merge_count(top, base, merges)
    for position, merge in enumerate(merges):
        reconciled = position < reconciled_count
        for parent in merged_in_parents(top, merge):
            try:
                current = fold_parent(top, merge, current, parent)
            except MergeConflictError:
                if not reconciled:
                    raise
    if current == base:
        return base
    # One parent only, so `git merge-base HEAD <it>` stays `base`.
    return commit_of_tree(top, f"{current}^{{tree}}", [base], "review base: parents folded in")
