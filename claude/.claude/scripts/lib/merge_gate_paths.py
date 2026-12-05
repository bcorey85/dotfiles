"""merge_gate_paths.py: which diffs may land on master with no user step. Owner of the landable-path list
(`.claude/merge-gate-paths`, read from a committed revision) and of the files and names that always go to the user;
keeps a copy of the pre-commit rule-prose pattern.

Usage: merge_gate_paths.py check [<file>]
  Checks the list file (default `<repo top of cwd>/.claude/merge-gate-paths`). Exit 0 when every entry is good; exit 1
  with one `<file>:<line>: <message>` per bad entry, or a line naming a missing file; exit 2 on bad usage."""
import ast
import os
import pathlib
import re
import sys

import format_files
import owner_lines
import path_list
import script_utils

GATE_PATHS_FILE = ".claude/merge-gate-paths"
SCRIPTS_RELATIVE = "claude/.claude/scripts"
SCRIPTS_DIR = pathlib.Path(__file__).resolve().parents[1]
EXCLUDED_NAMES = frozenset({"settings.json", "settings.local.json", "orchestration.md"}
                           | format_files.PROMPT_MARKDOWN_NAMES)
IMPORT_WALK_ROOTS = (
    f"{SCRIPTS_RELATIVE}/tools/merge_gate.py",
    f"{SCRIPTS_RELATIVE}/tools/merge_gate_revert.py",
    f"{SCRIPTS_RELATIVE}/tools/land_lane.py",
    f"{SCRIPTS_RELATIVE}/lib/land_lane_calls.py",
)
STATIC_EXCLUDED_FILES = frozenset({
    "tests/run.sh",
    GATE_PATHS_FILE,
    f"{SCRIPTS_RELATIVE}/bash-safety-gate.sh",
    f"{SCRIPTS_RELATIVE}/write-edit-safety-gate.sh",
    f"{SCRIPTS_RELATIVE}/gates/git_discipline_gate.py",
    f"{SCRIPTS_RELATIVE}/tools/hook-python",
    f"{SCRIPTS_RELATIVE}/tools/rule-anchors.sh",
    f"{SCRIPTS_RELATIVE}/tools/repo-name",
})


def _script_module_map(scripts_dir):
    """Map bare Python module stems under `scripts_dir` to their repo-relative paths."""
    mapping = {}
    for file_path in sorted(scripts_dir.rglob("*.py")):
        relative = f"{SCRIPTS_RELATIVE}/{file_path.relative_to(scripts_dir).as_posix()}"
        mapping.setdefault(file_path.stem, []).append(relative)
    return mapping


def _imported_module_names(source_path):
    """Top-level module names imported by `source_path`."""
    tree = ast.parse(source_path.read_text(), filename=str(source_path))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module.split(".")[0])
    return names


def imported_script_files(roots, scripts_dir=SCRIPTS_DIR):
    """All repo-relative script files reachable from `roots` through local Python imports under `scripts_dir`."""
    prefix = f"{SCRIPTS_RELATIVE}/"
    module_map = _script_module_map(scripts_dir)
    visited = set()
    pending = list(roots)
    while pending:
        relative = pending.pop()
        if relative in visited:
            continue
        visited.add(relative)
        if not relative.startswith(prefix):
            continue
        source_path = scripts_dir / relative[len(prefix):]
        for module_name in _imported_module_names(source_path):
            for target in module_map.get(module_name, ()):
                if target not in visited:
                    pending.append(target)
    return frozenset(visited)


EXCLUDED_FILES = STATIC_EXCLUDED_FILES | imported_script_files(IMPORT_WALK_ROOTS)
RULE_PROSE_PATTERN = r"^claude/\.claude/(agents|skills|rules)/|^claude/\.claude/[^/]+\.md$"
REASON_FILE = "excluded file"
REASON_SCRIPTS_MD = "scripts CLAUDE.md edit beyond owner lines"
MODIFIED = "M"
USAGE_EXIT = 2


class MergeGatePathsError(Exception):
    """The committed list cannot be read or holds a bad entry; the message names `<revision>:<file>` and each line."""


def committed_gate_paths(repo, revision):
    """The entries of the list as committed at `revision`; a work-tree edit grants nothing."""
    name = f"{revision}:{GATE_PATHS_FILE}"
    text = script_utils.git_output(repo, "show", name)
    if text is None:
        raise MergeGatePathsError(
            f"{name}: cannot read the list of landable paths (absent at that revision, or git failed)")
    errors = path_list.list_errors(text, name)
    if errors:
        raise MergeGatePathsError("\n".join(errors))
    return [entry for _number, entry in path_list.list_entries(text)]


def outside_gate_paths(paths, entries):
    """The sorted paths that no entry matches."""
    return sorted(path for path in paths if not any(path_list.matches_entry(path, entry) for entry in entries))


def scripts_md_reason(entry, blob_text):
    """The reason a change of the scripts CLAUDE.md goes to the user, or None when it only adds or updates owner
    lines."""
    if entry.status == MODIFIED:
        before = blob_text(entry.old_sha)
        after = blob_text(entry.new_sha)
        if before is not None and after is not None and owner_lines.owner_lines_only(before, after):
            return None
    return REASON_SCRIPTS_MD


def path_reason(path):
    """The reason a path is excluded by file or by name, or None."""
    if path in EXCLUDED_FILES:
        return REASON_FILE
    name = pathlib.PurePosixPath(path).name
    if name in EXCLUDED_NAMES:
        return f"excluded name {name}"
    return None


def entry_exclusions(entry, blob_text):
    """(path, reason) for the first path of the raw entry that is excluded, as a list of at most one."""
    for path in entry.paths:
        is_scripts_md = path == owner_lines.SCRIPTS_CLAUDE_MD
        reason = scripts_md_reason(entry, blob_text) if is_scripts_md else path_reason(path)
        if reason is not None:
            return [(path, reason)]
    return []


def excluded_entries(raw_entries, blob_text):
    """The sorted (path, reason) of each raw diff entry whose old or new path is excluded. `blob_text(sha)` gives a
    blob's text, or None for the null sha."""
    found = set()
    for entry in raw_entries:
        found.update(entry_exclusions(entry, blob_text))
    return sorted(found)


def rule_prose_paths(paths):
    """The sorted paths that are rule or prompt prose."""
    return sorted(path for path in paths if re.search(RULE_PROSE_PATTERN, path))


def check_file(file_name):
    """(exit code, output lines) for the list file."""
    try:
        text = pathlib.Path(file_name).read_text()
    except OSError as error:
        return 1, [f"{file_name}: cannot read the list of landable paths: {error}"]
    errors = path_list.list_errors(text, file_name)
    return (1 if errors else 0), errors


def default_list_file():
    """The list file at the repo top of the cwd, or None outside a repo."""
    top = script_utils.repo_root(os.getcwd())
    if top is None:
        return None
    return str(top / GATE_PATHS_FILE)


def main(argv):
    if not argv or argv[0] != "check" or len(argv) > 2:
        print(__doc__, file=sys.stderr)
        return USAGE_EXIT
    file_name = argv[1] if len(argv) == 2 else default_list_file()
    if file_name is None:
        print("merge_gate_paths: not inside a git repository; name the file", file=sys.stderr)
        return USAGE_EXIT
    code, lines = check_file(file_name)
    for line in lines:
        print(line)
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
