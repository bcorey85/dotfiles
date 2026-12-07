"""The working tree a session's converged review covered, kept per repo so a later commit of that same tree passes.

A review-loop records its tree when it ends clean: the scripted loop at its hand-back
(review_loop_packet.write_handback_rows). git_discipline_gate.py reads it back at push time
(`push_credit_state`, which wraps `push_review_state` and adds the branch credit).
A tree is its fingerprint, `tree_fingerprint`: "sha256:" and the
hash of `git diff --binary --no-renames --diff-filter=a <base> -- .` (git's raw output bytes, never decoded)
followed by, for each file the tree adds against base (committed since base, staged as new, or untracked and
non-ignored) in name order, `\0untracked\0<name>\0<git hash-object>`. An added submodule stays in the diff part; an
added symlink, staged, committed or untracked, is hashed as `\0symlink\0<name>\0<link text>`. An untracked
nested repository raises.
A `git add` of a new file, a new symlink or a staged move leaves the value as it was; `git rm --cached` changes it.
The reviewed tree leaves the repo's notes paths (notes_paths.py) out of both parts, so an edit of a plan or note
after the review keeps the credit and any other edit voids it.
Verify stores a `tree_fingerprint` value (its context and ledger review rows), not the reviewed value,
taken against the merge base, with the context's `excludeRel` and the notes paths (docs/ Markdown and Markdown at the
saved `notesEntries`; notes_paths.py) left out of both parts; a context with no `notesEntries` key leaves out only
`excludeRel`.
A tree whose added paths are all untracked regular files keeps its old value; a tree that adds a file through the
index or a commit since base hashes differently, so verify-prep and the branch review rerun once there.

State: ~/.claude/state/review-gate/<session>.reviewed, one JSON object of repo top level -> fingerprint,
<session>.reviewed-base beside it (the HEAD at record time and the tree fingerprint recorded then, so a reviewed tree
split across commits keeps its credit while that HEAD is an ancestor of the current one),
~/.claude/state/review-gate/reviewed-trees.json, repo top level -> the latest fingerprints any session recorded, and
reviewed-bases.json beside it, repo top level -> the latest {"base", "tree"} pairs any session recorded, which the push
check reads to fingerprint the pushed HEAD against the HEAD of review time. A value
written in the older form for a tree that adds a file through the index or a commit since base never equals a current
one, so that tree counts as not reviewed until it is recorded again; a tree whose added paths are all untracked
regular files keeps its old value.
"""
import argparse
import hashlib
import json
import os
import pathlib
import sys
from typing import NamedTuple

import file_lock
import git_raw_diff
import notes_paths
import script_utils

GIT_TIMEOUT_SECONDS = 10
LOCK_TIMEOUT_SECONDS = 5
REVIEWED_SUFFIX = ".reviewed"
# Per session: repo top level -> {"base": HEAD when recorded, "tree": the fingerprint recorded then}.
BASE_SUFFIX = ".reviewed-base"
# The reviewed trees of every session, so a commit from a fork's parent, a resumed session or a session after /clear
# earns the credit of a review that converged under another session id. It credits only the exact tree reviewed.
SHARED_REVIEWED_NAME = "reviewed-trees.json"
SHARED_LIMIT = 50
# Every session's {"base": HEAD when recorded, "tree": the fingerprint recorded then}, per repo top level: the push
# check fingerprints the pushed HEAD against each base.
SHARED_BASES_NAME = "reviewed-bases.json"
# push_review_state results.
PUSH_NO_RECORD = "no-record"
PUSH_REVIEWED = "reviewed"
PUSH_CHANGED = "changed"
# Added submodules (160000) are not hashed as files; they stay in the patch. Symlinks (120000) are hashed by link text.
SYMLINK_MODE = "120000"
# The fingerprint of a work tree with no change against its base: nothing was hashed.
NO_CHANGE_FINGERPRINT = "sha256:" + hashlib.sha256().hexdigest()


class TreeFingerprintError(Exception):
    """git failed, or the tree holds a file name that cannot be fingerprinted."""


class BranchReviewCredit(NamedTuple):
    """covers: a recorded branch review credits the tree. problem: why the record could not be read (None when read).
    merge_base: the base commit the credited review was measured from (None when none)."""
    covers: bool
    problem: str | None = None
    merge_base: str | None = None


def review_gate_dir():
    override = os.environ.get("REVIEW_GATE_DIR")
    if override:
        return pathlib.Path(override)
    return pathlib.Path.home() / ".claude" / "state" / "review-gate"


def reviewed_file(session):
    return review_gate_dir() / (session + REVIEWED_SUFFIX)


def base_file(session):
    return review_gate_dir() / (session + BASE_SUFFIX)


def shared_reviewed_file():
    return review_gate_dir() / SHARED_REVIEWED_NAME


def shared_bases_file():
    return review_gate_dir() / SHARED_BASES_NAME


def _fingerprint_pathspecs(exclude_rel, exclude_prefixes, notes_entries):
    """Git pathspec arguments for `tree_fingerprint`, excluding `exclude_rel`, `exclude_prefixes` and notes paths."""
    pathspecs = ["--", "."]
    if exclude_rel:
        pathspecs.append(f":(exclude,literal){exclude_rel}")
    pathspecs += [f":(exclude,literal){prefix.rstrip('/')}" for prefix in exclude_prefixes]
    if notes_entries is not None:
        pathspecs += notes_paths.exclude_pathspecs(notes_entries)
    return pathspecs


def _is_excluded_path(name, exclude_rel, exclude_prefixes, notes_entries):
    """True when raw path bytes `name` fall under `exclude_rel`, `exclude_prefixes`, or `notes_entries`."""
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


def tree_fingerprint(top, base="HEAD", exclude_rel=None, error_type=TreeFingerprintError, timeout=None,
                     notes_entries=None, target=None, exclude_prefixes=()):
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
        return script_utils.run_or_raise(["git", *argv], error_type, cwd=top, check=True, stdin=stdin,
                                         timeout=timeout, as_bytes=True)

    def is_excluded(name):
        return _is_excluded_path(name, exclude_rel, exclude_prefixes, notes_entries)

    digest = hashlib.sha256()
    revisions = [base] if target is None else [base, target]
    pathspecs = _fingerprint_pathspecs(exclude_rel, exclude_prefixes, notes_entries)
    # Lowercase `a` leaves added files out of the diff: they are hashed below as whole files, so a staged new file
    # and an untracked one give the same value. --no-renames makes a staged move read as a delete plus an add.
    diff_flags = ["--binary", "--no-color", "--no-ext-diff", "--no-textconv", "--no-renames"]
    digest.update(git(["diff", *diff_flags, "--diff-filter=a", *revisions, *pathspecs]).stdout)

    raw = git(["diff", "--raw", "-z", "--no-abbrev", "--no-renames", "--diff-filter=A", *revisions,
               *pathspecs]).stdout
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
    return tree_fingerprint(top, base=base, exclude_rel=exclude_rel, timeout=GIT_TIMEOUT_SECONDS,
                            notes_entries=notes_entries)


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
    `fingerprint` (so record_reviewed returns False and is_reviewed is always False there)."""
    top = script_utils.repo_root(repo_dir, timeout=GIT_TIMEOUT_SECONDS)
    if top is None:
        return None

    entries = notes_paths.reported_notes_list(top, "reviewed-tree", timeout=GIT_TIMEOUT_SECONDS)
    try:
        tree_hash = tree_fingerprint(top, base=base, timeout=GIT_TIMEOUT_SECONDS, notes_entries=entries)
    except TreeFingerprintError:
        return None
    return str(top), tree_hash


def read_reviewed(session):
    return script_utils.read_json_object(reviewed_file(session))


def read_shared_reviewed():
    """Every session's reviewed trees: repo top level -> the latest SHARED_LIMIT fingerprints, oldest first."""
    return script_utils.read_json_object(shared_reviewed_file())


def record_base(session, top, tree_hash, stored_tree=False):
    """Store the HEAD at record time beside the tree fingerprint, so is_reviewed can fingerprint the same tree
    against that base after part of it is committed. Nothing is stored for a repo with no commit.
    `stored_tree` says the hash was fingerprinted earlier, against the HEAD of that moment: the base is then stored
    only when the hash still equals the fingerprint against the HEAD read now. Fail-closed: a HEAD that moved since
    (or a fingerprint that fails) stores nothing, so a later split commit gets no credit through the base."""
    head = script_utils.head_commit(top, timeout=GIT_TIMEOUT_SECONDS)
    if head is None:
        drop_base(session, top)
        return
    if stored_tree:
        against_head = reviewed_fingerprint(top, base=head)
        if against_head is None or against_head[1] != tree_hash:
            drop_base(session, top)
            return
    bases = script_utils.read_json_object(base_file(session))
    bases[top] = {"base": head, "tree": tree_hash}
    script_utils.write_text_atomically(base_file(session), json.dumps(bases) + "\n")
    record_shared_base(top, head, tree_hash)


def record_shared_base(top, head, tree_hash):
    """Add {"base": head, "tree": tree_hash} to the repo's latest SHARED_LIMIT pairs in the shared bases record."""
    entry = {"base": head, "tree": tree_hash}
    target = shared_bases_file()
    target.parent.mkdir(parents=True, exist_ok=True)
    with file_lock.hold_exclusive(target.with_suffix(".lock"), LOCK_TIMEOUT_SECONDS):
        shared = script_utils.read_json_object(target)
        stored = shared.get(top)
        entries = [value for value in stored if value != entry] if isinstance(stored, list) else []
        shared[top] = [*entries, entry][-SHARED_LIMIT:]
        script_utils.write_text_atomically(target, json.dumps(shared) + "\n")


def shared_base_entries(top):
    """The {"base", "tree"} dicts the shared bases record holds for the repo top level, oldest first."""
    stored = script_utils.read_json_object(shared_bases_file()).get(str(top))
    if not isinstance(stored, list):
        return []
    return [entry for entry in stored if isinstance(entry, dict)]


def upstream_merge_base(top):
    """The merge base of HEAD and the branch's upstream (`@{upstream}`), or None when the branch has none: the
    commits after it, and the uncommitted change, are what a push of the branch sends."""
    upstream = script_utils.git_output(top, "rev-parse", "--verify", "--quiet", "@{upstream}",
                                       timeout=GIT_TIMEOUT_SECONDS)
    if not upstream:
        return None
    base = script_utils.git_output(top, "merge-base", "HEAD", upstream.strip(), timeout=GIT_TIMEOUT_SECONDS)
    if not base:
        return None
    return base.strip()


def newest_reviewable_base(repo_dir):
    """The base a review of the unreviewed commits starts from, so a review from it covers the commits since: the
    newest `base` in the repo's shared bases record that is a strict ancestor of HEAD, or the merge base with the
    branch's upstream (HEAD itself when nothing is unpushed) when that is newer or no recorded base is one; None when
    repo_dir is in no work tree or neither exists."""
    found = reviewable_base(repo_dir)
    if found is None:
        return None
    return found[0]


def reviewable_base(repo_dir):
    """(base, recorded) as `newest_reviewable_base` picks the base; `recorded` is True when a review recorded the
    base and False when it is the merge base with the branch's upstream. None when there is no base."""
    top = script_utils.repo_root(repo_dir, timeout=GIT_TIMEOUT_SECONDS)
    if top is None:
        return None
    head = script_utils.git_output(top, "rev-parse", "HEAD", timeout=GIT_TIMEOUT_SECONDS)
    if head is None:
        return None
    upstream_base = upstream_merge_base(top)
    for entry in reversed(shared_base_entries(top)):
        base = entry.get("base")
        if not isinstance(base, str):
            continue
        if base == head.strip():
            continue
        if not script_utils.is_ancestor(top, base, "HEAD", timeout=GIT_TIMEOUT_SECONDS):
            continue
        if upstream_base and script_utils.is_ancestor(top, base, upstream_base, timeout=GIT_TIMEOUT_SECONDS):
            return upstream_base, False
        return base, True
    if upstream_base:
        return upstream_base, False
    return None


def _head_commit_in_shared_record(top, notes_entries):
    """Whether HEAD is a single-parent commit whose own diff against its parent is non-empty and in the shared
    reviewed record (e.g. a standalone review's fix commit)."""
    parents = script_utils.commit_parents(top, "HEAD", timeout=GIT_TIMEOUT_SECONDS)
    if parents is None or len(parents) != 1:
        return False
    try:
        commit_hash = tree_fingerprint(top, base=parents[0], timeout=GIT_TIMEOUT_SECONDS, notes_entries=notes_entries,
                                       target="HEAD")
    except TreeFingerprintError:
        return False
    return commit_hash != NO_CHANGE_FINGERPRINT and shared_record_holds(str(top), commit_hash)


def work_tree_reviewed(repo_dir):
    """Whether repo_dir's current working tree (notes paths left out) matches a recorded converged review: either in
    the shared reviewed record (non-empty) or matching a recorded base entry in shared_bases."""
    found = reviewed_fingerprint(repo_dir)
    if found is None:
        return False
    top, tree_hash = found
    if tree_hash != NO_CHANGE_FINGERPRINT and shared_record_holds(top, tree_hash):
        return True
    entries = shared_base_entries(top)
    if not entries:
        return False
    notes_entries = notes_paths.reported_notes_list(top, "reviewed-tree", timeout=GIT_TIMEOUT_SECONDS)
    for entry in reversed(entries):
        base = entry.get("base")
        if not isinstance(base, str):
            continue
        try:
            current_hash = tree_fingerprint(top, base=base, timeout=GIT_TIMEOUT_SECONDS, notes_entries=notes_entries)
        except TreeFingerprintError:
            continue
        if current_hash == entry.get("tree"):
            return True
    return False


def push_review_state(repo_dir):
    """Whether the HEAD commit of the repo that holds repo_dir is a tree a converged review covered, notes paths left
    out: PUSH_NO_RECORD when no review recorded a base for the repo (or repo_dir is in no work tree), PUSH_REVIEWED
    when HEAD's tree, fingerprinted against a recorded base, equals the tree recorded with it (or when HEAD is a
    non-merge commit whose own diff is in the shared reviewed record), else PUSH_CHANGED.
    Uncommitted files are not read: a push sends commits only."""
    top = script_utils.repo_root(repo_dir, timeout=GIT_TIMEOUT_SECONDS)
    if top is None:
        return PUSH_NO_RECORD
    entries = shared_base_entries(top)
    if not entries:
        return PUSH_NO_RECORD

    notes_entries = notes_paths.reported_notes_list(top, "reviewed-tree", timeout=GIT_TIMEOUT_SECONDS)
    # Fails closed: a base git no longer holds, or a fingerprint that fails, matches nothing.
    for entry in reversed(entries):
        base = entry.get("base")
        if not isinstance(base, str):
            continue
        try:
            head_hash = tree_fingerprint(top, base=base, timeout=GIT_TIMEOUT_SECONDS, notes_entries=notes_entries,
                                         target="HEAD")
        except TreeFingerprintError:
            continue
        if head_hash == entry.get("tree"):
            return PUSH_REVIEWED
    if _head_commit_in_shared_record(top, notes_entries):
        return PUSH_REVIEWED
    return PUSH_CHANGED


def push_credit_state(repo_dir, base_ref=None, timeout=GIT_TIMEOUT_SECONDS):
    """The push check's verdict for the HEAD of repo_dir's repo, PUSH_NO_RECORD, PUSH_REVIEWED or PUSH_CHANGED, from
    both records: PUSH_REVIEWED when `push_review_state` says so or a recorded branch credit still covers HEAD (a clean
    merge of the base, notes-only commits); PUSH_CHANGED when either record exists and neither covers HEAD;
    PUSH_NO_RECORD when neither exists."""
    import review_credit
    state = push_review_state(repo_dir)
    if state == PUSH_REVIEWED:
        return state
    credit = review_credit.check_credit(repo_dir, base_ref=base_ref, timeout=timeout)
    if credit.status == review_credit.CREDIT_MATCHED:
        return PUSH_REVIEWED
    if state == PUSH_CHANGED or credit.status == review_credit.CREDIT_CHANGED:
        return PUSH_CHANGED
    return state


def drop_base(session, top):
    """Remove the session's stored base for the repo: a record that stores no base must not leave the earlier tree's
    base to credit a split commit of the new one."""
    bases = script_utils.read_json_object(base_file(session))
    if bases.pop(top, None) is None:
        return
    script_utils.write_text_atomically(base_file(session), json.dumps(bases) + "\n")


def record_reviewed(session, repo_dir, tree=None, base_ref=None):
    """Store repo_dir's tree as reviewed for the session and in the shared record: `tree`, a stored
    (top, reviewed_fingerprint) pair, when given, else the tree as it stands. `base_ref` is the base the review
    measured from; a whole-branch base records against the repo's default base, a narrower one against itself, so a
    review of a narrow base never credits the commits before it (None: the default base). Returns False when the
    tree cannot be fingerprinted."""
    found = tree or reviewed_fingerprint(repo_dir)
    if found is None:
        return False
    top, tree_hash = found
    reviewed = read_reviewed(session)
    reviewed[top] = tree_hash
    reviewed_file(session).parent.mkdir(parents=True, exist_ok=True)
    script_utils.write_text_atomically(reviewed_file(session), json.dumps(reviewed) + "\n")
    record_base(session, top, tree_hash, stored_tree=tree is not None)

    shared_target = shared_reviewed_file()
    shared_target.parent.mkdir(parents=True, exist_ok=True)
    with file_lock.hold_exclusive(shared_target.with_suffix(".lock"), LOCK_TIMEOUT_SECONDS):
        shared = read_shared_reviewed()
        stored = shared.get(top)
        trees = [value for value in stored if value != tree_hash] if isinstance(stored, list) else []
        shared[top] = [*trees, tree_hash][-SHARED_LIMIT:]
        script_utils.write_text_atomically(shared_target, json.dumps(shared) + "\n")
    if repo_dir is not None:
        import review_credit
        review_credit.write_credit(repo_dir, base_ref=base_ref, by=session, timeout=GIT_TIMEOUT_SECONDS)
    return True


def is_reviewed(session, repo_dir, tree=None):
    """True when repo_dir's working tree, notes paths left out, is exactly a tree that a converged review covered:
    the one recorded for the session, one in the shared record that any session wrote (non-empty changes only; a clean
    tree matches only when this session recorded it at the current HEAD), or, after part of it was
    committed, the session's recorded tree taken against the HEAD stored at record time while that HEAD is an
    ancestor of the current one (session record only). `tree` is a (top, hash) pair that `reviewed_fingerprint`
    already returned, used in place of fingerprinting again."""
    found = tree or reviewed_fingerprint(repo_dir)
    if found is None:
        return False
    top, tree_hash = found
    if tree_hash != NO_CHANGE_FINGERPRINT:
        if read_reviewed(session).get(top) == tree_hash:
            return True
        if shared_record_holds(top, tree_hash):
            return True
    elif read_reviewed(session).get(top) == NO_CHANGE_FINGERPRINT:
        stored = script_utils.read_json_object(base_file(session)).get(top)
        if (isinstance(stored, dict) and stored.get("tree") == NO_CHANGE_FINGERPRINT
                and stored.get("base") == script_utils.head_commit(top, timeout=GIT_TIMEOUT_SECONDS)):
            return True
    return matches_recorded_base(session, repo_dir, top)


def shared_record_holds(top, tree_hash):
    """True when the shared record, which any session wrote, lists `tree_hash` for the repo top level `top`."""
    shared_trees = read_shared_reviewed().get(top)
    return isinstance(shared_trees, list) and tree_hash in shared_trees


def shared_record_covers(repo_dir):
    """True when repo_dir's uncommitted change against HEAD, notes paths left out, is in the shared reviewed record:
    the read `is_reviewed` does with no session. When the tree has no change against HEAD, the change the last commit
    made (the tree against HEAD~1) is read instead, so a credit survives committing the reviewed change (never when
    HEAD is a merge commit). False when the tree cannot be fingerprinted, and False for the empty-change value: it
    sits in the record of many repos, and covering it would credit every commit made since a review."""
    found = reviewed_fingerprint(repo_dir)
    if found is None:
        return False
    top, tree_hash = found
    if tree_hash != NO_CHANGE_FINGERPRINT:
        return shared_record_holds(top, tree_hash)

    committed_hash = last_commit_fingerprint(top)
    if committed_hash is None or committed_hash == NO_CHANGE_FINGERPRINT:
        return False
    return shared_record_holds(top, committed_hash)


def last_commit_fingerprint(top):
    """The fingerprint of the work tree at `top` against HEAD~1, notes paths left out as `reviewed_fingerprint` does;
    None when HEAD has no parent, is a merge (its change would be a whole merged-in branch), or the tree cannot be
    fingerprinted."""
    # Fails closed: a git failure or timeout, a root commit and a merge all give None, so none of them earns credit.
    parents = script_utils.commit_parents(top, "HEAD", timeout=GIT_TIMEOUT_SECONDS)
    if parents is None or len(parents) != 1:
        return None
    parent = parents[0]

    found = reviewed_fingerprint(top, base=parent)
    if found is None:
        return None
    return found[1]


def matches_recorded_base(session, repo_dir, top):
    """True when the tree, taken against the HEAD stored at record time, is the tree recorded then: a reviewed tree
    that was partly committed since. Needs that HEAD to still be an ancestor of the current HEAD; a missing record,
    an unborn repo or a rewound branch gives False."""
    stored = script_utils.read_json_object(base_file(session)).get(top)
    if not isinstance(stored, dict):
        return False
    base = stored.get("base")
    if not isinstance(base, str):
        return False

    # At the recorded HEAD the fingerprint against base is the one is_reviewed just compared, so it cannot match.
    head = script_utils.head_commit(top, timeout=GIT_TIMEOUT_SECONDS)
    if head is None or head == base:
        return False

    # Fail-closed: a non-ancestor, an unknown base commit or git failing counts as not reviewed.
    if not script_utils.is_ancestor(top, base, "HEAD", timeout=GIT_TIMEOUT_SECONDS):
        return False

    against_base = reviewed_fingerprint(repo_dir, base=base)
    return against_base is not None and against_base[1] == stored.get("tree")


def record_branch_review(repo_dir, base_ref):
    """Record a harness-agnostic branch review of `repo_dir` measured from `base_ref` via `review_credit`.
    Returns {"base": sha, "tree": fingerprint} on success, or None when the repo, base or tree cannot be read."""
    import review_credit
    recorded = review_credit.write_credit(repo_dir, base_ref=base_ref, open_asks=0, by="branch-review",
                                           timeout=GIT_TIMEOUT_SECONDS)
    if recorded is None:
        return None
    return {"base": recorded["merge_base"], "tree": recorded["fingerprint"]}


def branch_review_credit(repo_dir, target="HEAD", timeout=GIT_TIMEOUT_SECONDS):
    """BranchReviewCredit for `repo_dir` via `review_credit`. Clean base merges and non-code commits (notes paths and
    docs/changes/) after review preserve credit. Fails closed."""
    import review_credit
    checked = review_credit.check_credit(repo_dir, target=target, require_no_open_asks=True, timeout=timeout)
    if checked.status == review_credit.CREDIT_MATCHED and checked.record:
        return BranchReviewCredit(True, merge_base=checked.record.get("merge_base"))
    return BranchReviewCredit(False)


def main(argv):
    parser = argparse.ArgumentParser(prog="reviewed_tree.py")
    sub = parser.add_subparsers(dest="command", required=True)
    record_parser = sub.add_parser("record-branch", help="record a branch review measured from --base")
    record_parser.add_argument("repo", help="path inside the git work tree")
    record_parser.add_argument("--base", required=True, help="base ref or commit the review measured from")
    check_parser = sub.add_parser("check-branch", help="check whether a recorded branch review covers HEAD")
    check_parser.add_argument("repo", help="path inside the git work tree")
    args = parser.parse_args(argv)
    if args.command == "record-branch":
        recorded = record_branch_review(args.repo, args.base)
        if recorded is None:
            print(f"reviewed_tree: could not record branch review for {args.repo} from {args.base}", file=sys.stderr)
            return 1
        print(json.dumps(recorded))
        return 0
    credit = branch_review_credit(args.repo)
    print(json.dumps(credit._asdict()))
    return 0 if credit.covers else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
