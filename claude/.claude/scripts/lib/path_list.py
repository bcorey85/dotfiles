"""path_list.py: the grammar of a repo's committed path list, one entry per line: a `/` ending is a folder prefix, else
an exact file; blank lines and `#` lines are skipped. An entry must be a normalized repo-root-relative literal.
Standard library only. Owner of the line-list grammar. Import it; never parse such a list another way."""

# Characters a shell or git would expand in a pathspec, and a newline.
EXPANDING_CHARS = set("*?[]{}$`~\\\n")
ENTRY_FORM = ("a normalized repo-root-relative literal: no leading `/` or `./`, no glob, no `..`; "
              "a folder ends in `/`")


def list_entries(text):
    """(line number, entry) of each entry of a path list: blank lines and `#` lines are skipped."""
    lines = [(number, line.strip()) for number, line in enumerate(text.splitlines(), 1)]
    return [(number, line) for number, line in lines if line and not line.startswith("#")]


def entry_error(entry):
    """Why a path-list entry is not a normalized repo-relative literal, or None when it is."""
    segments = entry.removesuffix("/").split("/")
    if EXPANDING_CHARS & set(entry) or any(segment in ("", ".", "..") for segment in segments):
        return f"entry {entry!r} is not {ENTRY_FORM}"
    return None


def list_errors(text, name):
    """One `name:line: message` per entry of the list text that is not a normalized repo-relative literal."""
    errors = []
    for number, entry in list_entries(text):
        error = entry_error(entry)
        if error:
            errors.append(f"{name}:{number}: {error}")
    return errors


def matches_entry(path, entry):
    """True when the path is under the folder the entry names (it ends in `/`) or is the file it names."""
    if entry.endswith("/"):
        return path.startswith(entry)
    return path == entry
