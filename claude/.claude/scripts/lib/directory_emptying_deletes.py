"""Which directories the plain `rm` calls of one shell command would empty.

A gate blocks `rm -r <dir>`. Deleting the same directory's files one call at a time, or in one call that names every
file, gives the same result and passes that check. A hook keeps no state between calls, so this module reads the file
system: a directory is emptied when the targets of the command's plain `rm` calls cover every entry it holds now.
A recursive `rm` is left to the gate that blocks it. One exception is read from git: the sole entry of the
checked-out branch's own `docs/plans/<lane>/` folder, when the command names that untracked file, is lane plan
residue, not a disguised recursive delete.

Owner of which plain `rm` targets empty a directory: import it, never add a second copy.

Known limits, with no code for them: a brace target (`rm d2/{a,b}`) is skipped as an unread mark, so it never counts
toward emptying; a folder named as a target (`rm d/a d/sub d/b`) counts as an entry removed, though a plain `rm`
fails on a folder.
"""

import glob
import os
import pathlib
import re

import bash_ast
import command_words
import hook_input
import launched_command
import script_utils

RM_COMMAND = "rm"
# Build and cache folders: emptying one is routine cleanup, as the recursive-delete gate allows.
SAFE_FOLDER_NAMES = (
    "node_modules",
    "dist",
    ".cache",
    "coverage",
    ".next",
    ".nuxt",
    ".turbo",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".tox",
)
GLOB_CHARACTERS = re.compile(r"[*?\[]")
RECURSIVE_LETTERS = re.compile(r"[rR]")
PLAN_ROOT_PARTS = ("docs", "plans")


def is_recursive_option(word):
    """True for `--recursive` and a short-option cluster that holds `r` or `R`."""
    if word == "--recursive":
        return True
    if word.startswith("--"):
        return False
    return bool(RECURSIVE_LETTERS.search(word[1:]))


def rm_target_positions(words):
    """The positions in the words of one `rm` call (from the `rm` word on) of its targets: every word that is not an
    option, and every word after `--`. None for a recursive call."""
    positions = []
    options_ended = False
    for position, word in enumerate(words[1:], start=1):
        if options_ended:
            positions.append(position)
            continue
        if word == "--":
            options_ended = True
            continue
        if word.startswith("-") and len(word) > 1:
            if is_recursive_option(word):
                return None
            continue
        positions.append(position)
    return positions


def is_unread_target(target):
    """True for a target with a mark the gate does not read: `$`, a backtick, a brace or `~user`. Glob characters are
    read, so they are removed before the check."""
    return bool(command_words.UNREAD_FOLDER.search(GLOB_CHARACTERS.sub("", target)))


def expanded_target_paths(raw_target, target, word_node, directory):
    """The real paths a target names when `rm` runs in `directory`; an unquoted glob gives the entries it matches. A
    quoted glob character is a literal name."""
    # The shell expands `~` only when the raw word starts with an unquoted one; a quoted `~` is a literal name.
    if raw_target.startswith("~"):
        target = os.path.expanduser(target)
    if not command_words.unquoted_expanding_word(word_node):
        return [script_utils.resolved_parent_path(os.path.join(directory, target))]
    # The folder is no part of the pattern: its own `[`, `*` or `?` must stay literal.
    if os.path.isabs(target):
        matches = glob.glob(target)
    else:
        matches = [os.path.join(directory, match) for match in glob.glob(target, root_dir=directory)]
    return [script_utils.resolved_parent_path(match) for match in matches]


def step_target_paths(statement, index, directory):
    """The real paths the `rm` call of the statement, whose `rm` word is at `index` in `statement.words`, deletes,
    run in `directory`; none for a recursive call or a step run in a directory the gate does not know."""
    if directory is None:
        return []
    words = list(statement.words[index:])
    positions = rm_target_positions(words)
    if positions is None:
        return []
    raw_words = statement.raw_words[index:]
    word_nodes = statement.word_nodes[index:]
    paths = []
    for position in positions:
        target = words[position]
        # An empty target (`''`) names no file; joined to the folder it would name the folder itself.
        if not target or is_unread_target(target):
            continue
        paths.extend(expanded_target_paths(raw_words[position], target, word_nodes[position], directory))
    return paths


def rm_target_paths(command, directory):
    """The set of real paths that the plain `rm` steps of the command delete, following `cd` between the steps and
    ending a `cd` inside `( ... )`, `$( ... )` or backticks where it closes. A `docker exec` call runs in a container,
    so it is not read. This check fails open: text the shell reader cannot read gives no paths (reported on stderr
    when it names `rm`)."""
    parsed = bash_ast.read_command(command)
    paths = set()
    placed_calls = launched_command.placed_statements(
        parsed, os.path.abspath(directory), peel_containers=False, warn_commands=(RM_COMMAND,)
    )
    for placed in placed_calls:
        index = launched_command.command_word_index(placed.statement, RM_COMMAND)
        if index is None:
            continue
        paths.update(step_target_paths(placed.statement, index, placed.directory))
    return paths


def is_safe_to_empty(folder):
    """True for a folder under a temp root or inside a build or cache folder."""
    if hook_input.is_under_temp_dir(folder):
        return True
    return any(part in SAFE_FOLDER_NAMES for part in pathlib.Path(folder).parts)


def is_emptied_by(folder, paths):
    """True when the folder holds at least one entry and every entry is in `paths`. A folder the gate cannot list is
    not reported: this check fails open, as a delete in a folder that cannot be read is not what it is meant to stop."""
    try:
        entries = os.listdir(folder)
    except OSError:
        return False
    if not entries:
        return False
    return all(os.path.join(folder, entry) in paths for entry in entries)


def _plan_lane_segment(folder, directory):
    """(repo root, lane segment) when folder is <root>/docs/plans/<lane>/, else (None, None)."""
    root = script_utils.repo_root(directory)
    if root is None:
        return None, None
    relative = os.path.relpath(os.path.realpath(folder), os.path.realpath(root))
    parts = pathlib.Path(relative).parts
    if len(parts) != 3 or parts[:2] != PLAN_ROOT_PARTS:
        return None, None
    return root, parts[2]


def _is_own_untracked_plan_file(folder, paths, directory):
    """True when the command names the only entry of the checked-out branch's own plan folder and git does not track
    it: lane plan residue a plain `rm` of that one file removes, not a recursive delete split into files."""
    try:
        entries = os.listdir(folder)
    except OSError:
        return False
    if len(entries) != 1:
        return False
    entry_path = os.path.join(folder, entries[0])
    if entry_path not in paths or not os.path.isfile(entry_path):
        return False
    root, segment = _plan_lane_segment(folder, directory)
    if root is None:
        return False
    branch = script_utils.current_branch(root)
    if not branch or branch.rsplit("/", 1)[-1] != segment:
        return False
    relative_entry = os.path.relpath(os.path.realpath(entry_path), os.path.realpath(root)).replace(os.sep, "/")
    return script_utils.git_output(root, "ls-files", "--error-unmatch", "--", relative_entry) is None


def emptied_directories(command, directory):
    """The sorted folders that the command's plain `rm` calls would empty, `directory` being where it starts;
    `bash_ast.UNREADABLE` when the command cannot be read."""
    paths = rm_target_paths(command, directory)
    if not bash_ast.read_command(command).readable:
        return bash_ast.UNREADABLE
    parents = {os.path.dirname(path) for path in paths}
    return sorted(
        folder
        for folder in parents
        if not is_safe_to_empty(folder)
        and is_emptied_by(folder, paths)
        and not _is_own_untracked_plan_file(folder, paths, directory)
    )
