"""A check made of several parts (a package part, a Python part), run as one shell command, and the reader of what that
command prints. The writer (`join_parts`) and the readers (`failed_part_names`, `part_results`) share the marker words
below, so the two cannot drift.

A joined command runs each part whatever an earlier part exited with. After each part it prints `PART <name> exit
<code>` on its own line, and when any part failed it ends with `FAILED PARTS: <names>` and exits with the last failed
part's code (a 127, tool not found, never replaces an earlier failure's code). The shell code uses only variables that
zsh also allows to be set (`status` is read-only there)."""
import collections
import os
import pathlib
import re

import bash_ast
import launched_command
import notes_paths
from command_words import path_word
from script_utils import COMMAND_NOT_FOUND_EXIT_CODE

FAILED_PARTS_MARKER = "FAILED PARTS:"
PART_LINE_WORD = "PART"
PART_NAME = re.compile(r"[A-Za-z0-9_-]+")
PART_LINE = re.compile(rf"^{PART_LINE_WORD} (?P<name>{PART_NAME.pattern}) exit (?P<code>\d+)$")
STEP_DIRECTORY_FLAGS = {
    "npm": ("--prefix",),
    "pnpm": ("-C", "--dir"),
    "yarn": ("--cwd",),
    "make": ("-C", "--directory"),
    "gmake": ("-C", "--directory"),
    "uv": ("--directory", "--project"),
    "poetry": ("-C", "--directory"),
}

# One part's name, its exit code and the output it printed before its PART line.
PartResult = collections.namedtuple("PartResult", "name code text")


def part_shell_lines(name, commands):
    """The shell lines that run one part and record its result. The part's command sits on its own lines, so a `#`
    comment in it ends at the line and never hides the closing brace."""
    if not PART_NAME.fullmatch(name):
        raise ValueError(f"check part name {name!r} must match {PART_NAME.pattern}")

    step_command = " && ".join(commands)
    record = (f'part_code=$?; printf "\\n{PART_LINE_WORD} {name} exit %s\\n" "$part_code"; '
              f'[ "$part_code" -eq 0 ] || {{ '
              f'[ "$part_code" -eq {COMMAND_NOT_FOUND_EXIT_CODE} ] && [ "$parts_exit" -ne 0 ] '
              f'|| parts_exit=$part_code; '
              f'failed_parts="$failed_parts {name}"; }}')
    return f"{{ {step_command}\n}}; {record}"


def join_parts(parts):
    """One shell command that runs each part (a CheckPart or a (name, commands) pair) whatever an earlier part exited
    with. The steps of a part join with &&. It prints each part's `PART <name> exit <code>` line, and when any part
    failed `FAILED PARTS: <names>`, and exits with the last failed part's exit code, except that a 127 never replaces
    an earlier failure's code. A single part is its plain `&&` command."""
    if len(parts) == 1:
        _, commands = parts[0]
        return " && ".join(commands)

    lines = ["parts_exit=0; failed_parts="]
    lines += [part_shell_lines(name, commands) for name, commands in parts]
    lines.append(f'[ -z "$failed_parts" ] || {{ echo "{FAILED_PARTS_MARKER}$failed_parts"; exit $parts_exit; }}')
    return "\n".join(lines)


def failed_part_names(log_lines):
    """The part names of the log's `FAILED PARTS: <names>` lines, in log order."""
    names = []
    for line in log_lines:
        if line.startswith(FAILED_PARTS_MARKER):
            names.extend(line[len(FAILED_PARTS_MARKER):].split())
    return names


def part_results(output):
    """The PartResult of each part the output's `PART <name> exit <code>` lines close, in output order. A part's text is
    what the output holds between the previous PART line and its own. Output of a command that is not a joined one
    gives []."""
    results = []
    section = []
    for line in output.splitlines():
        found = PART_LINE.match(line.rstrip())
        if not found:
            section.append(line)
            continue

        results.append(PartResult(found.group("name"), int(found.group("code")), "\n".join(section)))
        section = []
    return results


def step_directory_flag_folder(words):
    """The subfolder named by a runner's own directory flag (`npm --prefix dir`, `make -C dir`, `pnpm --dir dir`,
    `yarn --cwd dir`, `uv --directory dir`, `poetry -C dir`), or None."""
    program = os.path.basename(words[0]) if words else ""
    flags = STEP_DIRECTORY_FLAGS.get(program)
    if not flags:
        return None
    arguments = words[1:]
    for index, word in enumerate(arguments):
        if word == "--":
            break
        if word in flags and index + 1 < len(arguments):
            return path_word(arguments[index + 1])
        for flag in flags:
            if word.startswith(flag + "="):
                return path_word(word.split("=", 1)[1])
    return None


def command_part_folders(command, repo):
    """Sorted repo-relative subfolder names that every step of `command` stays inside, or None when any step runs at
    the repo root, outside the repo, in an unknown directory, or when the command cannot be parsed."""
    repo_path = pathlib.Path(repo).resolve()
    parsed = bash_ast.read_command(command)
    if not parsed.readable:
        return None
    placed = list(launched_command.placed_statements(parsed, str(repo_path)))
    if not placed:
        return None

    folders = set()
    for step in placed:
        if step.directory is None:
            return None
        step_dir = pathlib.Path(step.directory)
        flag_folder = step_directory_flag_folder(step.words)
        if flag_folder is not None:
            step_dir = step_dir / flag_folder
        resolved = step_dir.resolve()
        if resolved == repo_path:
            return None
        try:
            relative = resolved.relative_to(repo_path)
        except ValueError:
            return None
        folders.add(relative.as_posix())
    return tuple(sorted(folders))


def uncovered_diff_parts(command, repo, changed_paths):
    """(covered folders, untouched changed parts) when every step of `command` stays inside repo subfolder(s) and none
    of the non-notes `changed_paths` lie under any of them; None otherwise."""
    if not command or not changed_paths:
        return None
    declared_notes = notes_paths.reported_notes_list(repo, "full-check")
    code_paths = [path for path in changed_paths if not notes_paths.is_notes_path(path, declared_notes)]
    if not code_paths:
        return None
    covered = command_part_folders(command, repo)
    if not covered:
        return None
    for path in code_paths:
        if any(path == folder or path.startswith(folder + "/") for folder in covered):
            return None
    untouched = tuple(sorted({path.split("/", 1)[0] for path in code_paths}))
    return covered, untouched
