"""A repo's notes paths: the Markdown files a commit ships without review, and that the tree a review credits leaves
out, so a plan ticked after the review keeps the review credit.

A notes path is a Markdown file under the repo's top-level docs/ folder, or a Markdown file at a path listed in the
repo's `.claude/notes-paths` (one entry per line: a `/` ending is a folder prefix, else an exact file; blank lines and
`#` lines are skipped). The list is read from a commit (HEAD, or for notes_only_push.py the commit the push updates), so
an edit that is only staged or in the working tree grants nothing. An entry must be a normalized repo-root-relative
literal.
"""
import sys

import path_list
import script_utils

DOCS_FOLDER = "docs/"
NOTES_SUFFIX = ".md"
NOTES_PATHS_FILE = ".claude/notes-paths"
# The list grammar is path_list's; these names are its aliases under the notes-list names.
EXPANDING_CHARS = path_list.EXPANDING_CHARS
NOTES_ENTRY_FORM = path_list.ENTRY_FORM
notes_entries = path_list.list_entries
notes_entry_error = path_list.entry_error
notes_list_errors = path_list.list_errors
matches_notes_entry = path_list.matches_entry


def read_notes_list(top, commit, timeout=None):
    """(entries, errors) of the list committed at `commit`, each error named by `<commit>:.claude/notes-paths`; None
    when `git show` fails. Any bad entry gives ([], errors)."""
    spec = f"{commit}:{NOTES_PATHS_FILE}"
    listed = script_utils.git_output(top, "show", spec, timeout=timeout)
    if listed is None:
        return None
    errors = notes_list_errors(listed, spec)
    if errors:
        return [], errors
    return [entry for _, entry in notes_entries(listed)], []


def committed_notes_list(top, timeout=None):
    """(entries, errors) of the repo's list as committed at HEAD. No list or a git failure gives ([], []). Any bad
    entry gives ([], errors), each named by `HEAD:.claude/notes-paths`: the caller decides how to report them."""
    read = read_notes_list(top, "HEAD", timeout)
    if read is None:
        return [], []
    return read


# The (repo, `[label] error` line) pairs already printed in this process, so a caller that reads one repo's list many
# times reports each error once.
_REPORTED_ERRORS = set()


def report_list_errors(top, label, errors):
    """Print each distinct error of a repo once per process on stderr as `[label] error`."""
    for error in errors:
        line = f"[{label}] {error}"
        if (str(top), line) in _REPORTED_ERRORS:
            continue
        _REPORTED_ERRORS.add((str(top), line))
        print(line, file=sys.stderr)


def reported_notes_list(top, label, timeout=None):
    """The entries of the committed list. A bad list prints each distinct error of a repo once per process on stderr
    as `[label] error` and gives no entries."""
    entries, errors = committed_notes_list(top, timeout=timeout)
    report_list_errors(top, label, errors)
    return entries


def target_notes_entries(top, label, commit, timeout=None):
    """The entries of the list committed at `commit`, with the list read once. None when git fails; no list file gives
    []. A bad list is reported on stderr and gives no entries."""
    listing = script_utils.git_output(top, "ls-tree", "--full-tree", "--name-only", commit, "--", NOTES_PATHS_FILE,
                                      timeout=timeout)
    if listing is None:
        return None
    if not listing:
        return []
    read = read_notes_list(top, commit, timeout)
    if read is None:
        return None
    entries, errors = read
    report_list_errors(top, label, errors)
    return entries


def is_notes_path(path, declared_paths):
    """True when the repo-root-relative path is Markdown under docs/ or at a path one of the entries names."""
    if not path.endswith(NOTES_SUFFIX):
        return False
    if path.startswith(DOCS_FOLDER):
        return True
    return any(matches_notes_entry(path, entry) for entry in declared_paths)


def exclude_pathspecs(declared_paths):
    """The git pathspecs that leave out of a repo-root `git diff` exactly the tracked paths is_notes_path counts."""
    specs = [f":(exclude,glob){DOCS_FOLDER}**/*{NOTES_SUFFIX}"]
    for entry in declared_paths:
        if entry.endswith("/"):
            specs.append(f":(exclude,glob){entry}**/*{NOTES_SUFFIX}")
        elif entry.endswith(NOTES_SUFFIX):
            specs.append(f":(exclude,literal){entry}")
    return specs
