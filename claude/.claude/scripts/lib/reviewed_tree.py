"""Tree identity: the fingerprint of the working tree a review covered.

A tree is its fingerprint, `tree_fingerprint`: "sha256:" and the
hash of `git diff --binary --no-renames --diff-filter=a <base> -- .` (git's raw output bytes, never decoded)
followed by, for each file the tree adds against base (committed since base, staged as new, or untracked and
non-ignored) in name order, `\0untracked\0<name>\0<git hash-object>`. An added submodule stays in the diff part; an
added symlink, staged, committed or untracked, is hashed as `\0symlink\0<name>\0<link text>`. An untracked
nested repository raises.
A `git add` of a new file, a new symlink or a staged move leaves the value as it was; `git rm --cached` changes it.
The reviewed tree leaves the repo's notes paths (notes_paths.py) out of both parts, so an edit of a plan or note
after the review keeps the credit and any other edit voids it.
Verify stores a `tree_fingerprint` value (its context and review rows), not the reviewed value,
taken against the merge base, with the context's `excludeRel` and the notes paths (see `notes_paths.py` for how saved
`notesEntries` are used) left out of both parts; a context with no `notesEntries` key leaves out only
`excludeRel`.
A tree whose added paths are all untracked regular files keeps its old value; a tree that adds a file through the
index or a commit since base hashes differently, so the branch review reruns once there.

The review credit record itself lives in review_credit.py; `review_gate_dir` names its state folder.
"""

import hashlib
import os
import pathlib

import git_raw_diff
import notes_paths
import script_utils

GIT_TIMEOUT_SECONDS = 10
# Added submodules (160000) are not hashed as files; they stay in the patch. Symlinks (120000) are hashed by link text.
SYMLINK_MODE = "120000"
# The fingerprint of a work tree with no change against its base: nothing was hashed.
NO_CHANGE_FINGERPRINT = "sha256:" + hashlib.sha256().hexdigest()


class TreeFingerprintError(Exception):
    """git failed, or the tree holds a file name that cannot be fingerprinted."""


def review_gate_dir():
    override = os.environ.get("REVIEW_GATE_DIR")
    if override:
        return pathlib.Path(override)
    return pathlib.Path.home() / ".claude" / "state" / "review-gate"


def _fingerprint_pathspecs(exclude_rel, exclude_prefixes, notes_entries):
    """Git pathspec arguments for `tree_fingerprint`, excluding `exclude_rel`, `exclude_prefixes` and notes paths."""
    pathspecs = ["--", "."]
    if exclude_rel:
        pathspecs.append(f":(exclude,literal){exclude_rel}")
    pathspecs += [f":(exclude,literal){prefix.rstrip('/')}" for prefix in exclude_prefixes]
    if notes_entries is not None:
        pathspecs += notes_paths.exclude_pathspecs(notes_entries)
    return pathspecs


def is_excluded_path(name, exclude_rel, exclude_prefixes, notes_entries):
    """True when path `name` (raw bytes or text) falls under `exclude_rel`, `exclude_prefixes`, or `notes_entries`."""
    path = os.fsdecode(name)
    if exclude_rel and script_utils.path_is_under(path, exclude_rel):
        return True
    if any(script_utils.path_is_under(path, prefix) for prefix in exclude_prefixes):
        return True
    return notes_entries is not None and notes_paths.is_notes_path(path, notes_entries)


def _added_names_and_links(top, added, added_links, listing, is_excluded, error_type):
    """(sorted non-excluded added/untracked names, set of symlink names). Raises on nested repos or newline names."""
    untracked = [name for name in listing.split(b"\0") if name]
    nested = [name for name in untracked if name.endswith(b"/") and not is_excluded(name)]
    if nested:
        raise error_type("an untracked nested repository cannot be fingerprinted: " + os.fsdecode(nested[0]))

    # Every symlink, staged, committed or untracked, is hashed by its link text: hash-object would follow it.
    link_names = set(added_links)
    for name in untracked:
        if os.path.islink(os.path.join(top, os.fsdecode(name))):
            link_names.add(name)
    names = sorted(name for name in {*added, *untracked} if not is_excluded(name))
    if any(b"\n" in name for name in names):
        raise error_type("an added file name holds a newline; rename it so the tree can be fingerprinted")
    return names, link_names


def _hash_added_files(git, file_names, target, blobs, error_type):
    """{raw path bytes: object hash bytes} for each regular added/untracked file in `file_names`."""
    if target is not None:
        # A committed file's blob id is the hash `git hash-object` gives the same content in the working tree.
        return {name: blobs[name].encode() for name in file_names}
    if not file_names:
        return {}
    paths_input = b"\n".join(file_names) + b"\n"
    hashed = git(["hash-object", "--stdin-paths"], stdin=paths_input)
    file_hashes = hashed.stdout.split()
    if len(file_hashes) != len(file_names):
        raise error_type(f"git hash-object returned {len(file_hashes)} hashes for {len(file_names)} added files")
    # The label stays "untracked" for staged and committed files too: stored values hold these bytes.
    return dict(zip(file_names, file_hashes, strict=True))


def _link_text(git, top, name, target, blobs):
    """Raw link target bytes for an added or untracked symlink."""
    if target is None:
        return os.fsencode(os.readlink(os.path.join(top, os.fsdecode(name))))
    return git(["cat-file", "blob", blobs[name]]).stdout


def tree_fingerprint(
    top,
    base="HEAD",
    exclude_rel=None,
    error_type=TreeFingerprintError,
    timeout=None,
    notes_entries=None,
    target=None,
    exclude_prefixes=(),
):
    """Content fingerprint of the working tree at `top` as it stands: `git diff <base>` without added files, plus the
    hash of each file the tree adds against `base` (committed since `base`, staged as new, or untracked), as
    "sha256:<hex>"; an added submodule stays in the diff, an added symlink is hashed by its link text whether staged,
    committed or untracked, and an untracked nested repository raises.

    Equal fingerprints mean equal content, whatever the mtimes or renames in between, and a `git add` of a new file,
    a new symlink or a staged move leaves the value as it was. `git rm --cached` of a tracked file changes it.
    `exclude_rel` (a path relative to the top level) leaves a file or directory out of both parts, as does each
    folder in `exclude_prefixes` (repo-relative, ending in `/`). `notes_entries`,
    a list of `.claude/notes-paths` entries, leaves every notes path they and docs/ name out of both parts; None
    leaves them in. `target`, a commit, fingerprints that commit's tree in place of the working tree: the value equals
    the working tree's when the two hold the same content, and untracked files are not read. Each git call may run
    `timeout` seconds (None: no limit). Raises error_type when git fails or runs past it, or an added file name holds
    a newline."""

    def git(argv, stdin=None):
        return script_utils.run_or_raise(
            ["git", *argv], error_type, cwd=top, check=True, stdin=stdin, timeout=timeout, as_bytes=True
        )

    def is_excluded(name):
        return is_excluded_path(name, exclude_rel, exclude_prefixes, notes_entries)

    digest = hashlib.sha256()
    revisions = [base] if target is None else [base, target]
    pathspecs = _fingerprint_pathspecs(exclude_rel, exclude_prefixes, notes_entries)
    # Lowercase `a` leaves added files out of the diff: they are hashed below as whole files, so a staged new file
    # and an untracked one give the same value. --no-renames makes a staged move read as a delete plus an add.
    # diff.mnemonicPrefix would hash c/ and w/ for the work tree but a/ and b/ for the same commit.
    diff_flags = [
        "--binary",
        "--no-color",
        "--no-ext-diff",
        "--no-textconv",
        "--no-renames",
        "--src-prefix=a/",
        "--dst-prefix=b/",
    ]
    digest.update(git(["diff", *diff_flags, "--diff-filter=a", *revisions, *pathspecs]).stdout)

    raw = git(["diff", "--raw", "-z", "--no-abbrev", "--no-renames", "--diff-filter=A", *revisions, *pathspecs]).stdout
    added, added_links, in_patch, blobs = added_paths(raw)
    added = [*added, *added_links]
    listing = b"" if target is not None else git(["ls-files", "--others", "--exclude-standard", "-z"]).stdout

    # An added submodule is a directory, so it stays in the patch instead of being hashed as a whole file.
    kept_in_patch = sorted(name for name in in_patch if not is_excluded(name))
    if kept_in_patch:
        patch_specs = ["--", *[":(literal)" + os.fsdecode(name) for name in kept_in_patch]]
        digest.update(git(["diff", *diff_flags, "--diff-filter=A", *revisions, *patch_specs]).stdout)

    names, link_names = _added_names_and_links(top, added, added_links, listing, is_excluded, error_type)
    file_names = [name for name in names if name not in link_names]
    file_entries = _hash_added_files(git, file_names, target, blobs, error_type)
    for name in names:
        if name in link_names:
            digest.update(b"\0symlink\0" + name + b"\0" + _link_text(git, top, name, target, blobs))
        else:
            digest.update(b"\0untracked\0" + name + b"\0" + file_entries[name])
    return "sha256:" + digest.hexdigest()


def added_paths(raw):
    """(files, links, in_patch, blobs) from `git diff --raw -z --no-abbrev --diff-filter=A` output: the added paths to
    hash as whole files, the added symlinks, which are hashed by their link text, the added submodules, which stay in
    the patch, and each added path's new object id (all zeros for a working-tree file)."""
    files = []
    links = []
    in_patch = []
    blobs = {}
    for entry in git_raw_diff.raw_entries(raw):
        name = entry.path
        blobs[name] = entry.new_sha
        if entry.new_mode == git_raw_diff.SUBMODULE_MODE:
            in_patch.append(name)
        elif entry.new_mode == SYMLINK_MODE:
            links.append(name)
        else:
            files.append(name)
    return files, links, in_patch, blobs


def fingerprint_base(top, timeout=None):
    """(head, base) for fingerprinting the work tree at `top`: HEAD's commit as both, or "unborn" and the empty tree
    for a repo with no commit yet. A failed HEAD lookup counts as no commit; None only when git cannot name the
    empty tree."""
    head = script_utils.head_commit(top, timeout=timeout)
    if head is not None:
        return head, head

    empty_tree = script_utils.git_output(top, "hash-object", "-t", "tree", os.devnull, timeout=timeout)
    if empty_tree is None:
        return None
    return "unborn", empty_tree


def work_tree_fingerprint(repo, log=None, base=None, notes_entries=None):
    """The fingerprint of the work tree that holds `repo` as it stands, against `base` (default `fingerprint_base`),
    with the file `log` left out when it lies inside the tree, and the notes paths too when `notes_entries` is given;
    None when `repo` is in no work tree. Raises TreeFingerprintError when git cannot name the base tree or cannot
    fingerprint the tree."""
    top = script_utils.repo_root(repo, timeout=GIT_TIMEOUT_SECONDS)
    if top is None:
        return None

    top = top.resolve()
    exclude_rel = None
    if log:
        log_path = pathlib.Path(log).resolve()
        exclude_rel = log_path.relative_to(top).as_posix() if log_path.is_relative_to(top) else None

    if base is None:
        found = fingerprint_base(top, timeout=GIT_TIMEOUT_SECONDS)
        if found is None:
            raise TreeFingerprintError("git could not name the base tree")
        _, base = found
    return tree_fingerprint(
        top, base=base, exclude_rel=exclude_rel, timeout=GIT_TIMEOUT_SECONDS, notes_entries=notes_entries
    )


def fingerprint(repo_dir):
    """(repo top level, whole-tree fingerprint of its working tree against HEAD), or None when repo_dir is not in a
    work tree, has no commit yet, git fails, an added file name holds a newline, or the tree holds an untracked
    nested repository."""
    top = script_utils.repo_root(repo_dir, timeout=GIT_TIMEOUT_SECONDS)
    if top is None:
        return None

    try:
        tree_hash = tree_fingerprint(top, timeout=GIT_TIMEOUT_SECONDS)
    except TreeFingerprintError:
        return None
    return str(top), tree_hash


def reviewed_fingerprint(repo_dir, base="HEAD"):
    """`fingerprint` with the notes paths the repo's committed list and docs/ name left out: the tree a review
    credits, taken against `base`. A bad committed list is named on stderr and leaves only docs/ out. None as
    `fingerprint`."""
    top = script_utils.repo_root(repo_dir, timeout=GIT_TIMEOUT_SECONDS)
    if top is None:
        return None

    entries = notes_paths.reported_notes_list(top, "reviewed-tree", timeout=GIT_TIMEOUT_SECONDS)
    try:
        tree_hash = tree_fingerprint(top, base=base, timeout=GIT_TIMEOUT_SECONDS, notes_entries=entries)
    except TreeFingerprintError:
        return None
    return str(top), tree_hash
