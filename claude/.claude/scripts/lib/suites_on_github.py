"""suites_on_github.py: owns the user-level setting that moves the full suite to CI, and which commands
still run locally with it on (`may_run_locally`). The setting is a root-owned file; this module only reads it. Fails
closed: any doubt about the file reads as off, and a command that `may_run_locally` does not let through is left out."""

import os
import shlex
import stat
import sys
from typing import NamedTuple

import bash_ast
import check_scope
import command_words
import git_subcommand_options
import launched_command
import memory_cap_scope
import source_paths

# Any non-empty value forces the setting off before the file is read. No value turns it on.
SUITES_ON_GITHUB_OFF = "SUITES_ON_GITHUB_OFF"
ON_WORD = "on"
GROUP_OR_WORLD_WRITE = stat.S_IWGRP | stat.S_IWOTH
REMOTE_PREFIX = "origin/"
REFUSED_BRANCH_ENDINGS = ("/", ".")
LINT_PROGRAMS = (
    ["ruff", "check"],
    ["eslint"],
    ["mypy"],
    ["pyright"],
    ["tsc"],
    ["shellcheck"],
    ["cargo", "clippy"],
    ["go", "vet"],
)
TEST_RUNNERS = (
    ["pytest"],
    ["python", "-m", "pytest"],
    ["python", "-m", "unittest"],
    ["vitest", "run"],
    ["vitest"],
    ["jest"],
)
LAUNCHERS = (["npx"], ["pnpm", "exec"])
# Any other flag there can take the file as its value.
FLAGS_BEFORE_THE_FILE = ("-q", "-v", "-x")
# A flag that holds one of these runs the rest of the suite.
LEAVES_OUT_FLAG_PARTS = ("ignore", "exclude", "deselect")


COMMAND_SUBSTITUTION = "command_substitution"
PUSH_BRANCH_COMMAND = "python3 ~/.claude/scripts/tools/push_branch.py {quoted}"


class Source(NamedTuple):
    path: str
    uid: int
    top: str


class Setting(NamedTuple):
    on: bool
    never_exempt: tuple


# macOS links /etc to /private/etc, and the file refuses any symbolic link on its path.
SETTING_PATH = (
    "/private/etc/claude-toolkit/suites-on-github"
    if sys.platform == "darwin"
    else "/etc/claude-toolkit/suites-on-github"
)
DEFAULT_SOURCE = Source(SETTING_PATH, 0, "/")
OFF = Setting(False, ())


def refusal(source, why):
    """Name the refused file on stderr and answer off."""
    sys.stderr.write(f"[suites-on-github] {source.path} read as off: {why}\n")
    return OFF


def unsafe_reason(source):
    """Why the file or one of its parent folders up to the top cannot be trusted, '' when none, None when the file is
    absent."""
    path = os.path.abspath(source.path)
    top = os.path.abspath(source.top)
    if path != top and not path.startswith(top.rstrip(os.sep) + os.sep):
        return f"the top folder {top} does not hold it"
    current = path
    while True:
        try:
            info = os.lstat(current)
        except FileNotFoundError:
            return None if current == path else f"{current} is missing"
        except OSError as error:
            return f"{current} cannot be read ({error})"
        if stat.S_ISLNK(info.st_mode):
            return f"{current} is a symbolic link"
        if current == path and not stat.S_ISREG(info.st_mode):
            return f"{current} is not a regular file"
        if info.st_uid != source.uid:
            return f"{current} is not owned by uid {source.uid}"
        if info.st_mode & GROUP_OR_WORLD_WRITE:
            return f"{current} is writable by group or world"
        if current == top:
            break
        current = os.path.dirname(current)
    return ""


def is_branch_line(line):
    """True for one plain branch name that a checked-out branch can carry: no `refs/` or `origin/` prefix, and none
    that git refuses (`HEAD`, a trailing `/`, `.` or `.lock`, `//`, a component that starts with `.` or ends in
    `.lock`)."""
    if not git_subcommand_options.is_plain_name(line) or line.startswith(REMOTE_PREFIX):
        return False
    if line == "HEAD" or line.endswith(REFUSED_BRANCH_ENDINGS) or "//" in line:
        return False
    return not any(component.startswith(".") or component.endswith(".lock") for component in line.split("/"))


def parse_lines(source, text):
    """The Setting a file's text gives. OFF for any other shape, named on stderr unless the first line is `off`."""
    lines = text.split("\n")
    if lines[-1] == "":
        lines.pop()
    if lines[:1] == ["off"]:
        return OFF
    if lines[:1] != [ON_WORD]:
        return refusal(source, "line 1 must be exactly `on` (or `off`)")
    branches = lines[1:]
    for number, line in enumerate(branches, start=2):
        if not is_branch_line(line):
            return refusal(source, f"line {number} must be one plain branch name, without `refs/` or `origin/`")
    return Setting(True, tuple(line.lower() for line in branches))


def read_setting(source=DEFAULT_SOURCE):
    """The setting the file names. OFF when SUITES_ON_GITHUB_OFF is non-empty, the file is absent, is no plain file
    owned by the source's uid, or holds anything but `on` and branch names."""
    if os.environ.get(SUITES_ON_GITHUB_OFF):
        return OFF
    reason = unsafe_reason(source)
    if reason is None:
        return OFF
    if reason:
        return refusal(source, reason)
    try:
        with open(source.path, "rb") as setting_file:
            raw = setting_file.read()
        return parse_lines(source, raw.decode("utf-8"))
    except (OSError, UnicodeDecodeError) as error:
        return refusal(source, f"unreadable ({error})")


def words_after_start(words, starts):
    """The words after the first start that they begin with, bare or through a launcher of LAUNCHERS, else None."""
    program = next((words[len(launcher) :] for launcher in LAUNCHERS if words[: len(launcher)] == launcher), words)
    return next((program[len(start) :] for start in starts if program[: len(start)] == start), None)


def is_named_test_step(words, folder):
    """True for a test step that names a test file first, with no folder and no flag that leaves tests out.

    The file must be present, except for the repo runner, which takes names.
    """
    python = bool(words) and check_scope.PYTHON_PROGRAM.fullmatch(words[0])
    script_arguments = check_scope.runner_script_arguments(words)
    arguments = script_arguments
    if script_arguments is None:
        arguments = words_after_start(["python", *words[1:]] if python else words, TEST_RUNNERS)
    while arguments and arguments[0] in FLAGS_BEFORE_THE_FILE:
        arguments = arguments[1:]
    if not arguments or any(word.startswith("@") for word in arguments):
        return False
    flags = [word.lower() for word in arguments if word.startswith("-")]
    if any(part in flag for flag in flags for part in LEAVES_OUT_FLAG_PARTS):
        return False
    if script_arguments is not None:
        names = [word for word in arguments[1:] if not word.startswith("-")]
        return all(source_paths.is_runnable_test_file(word) for word in [arguments[0], *names])
    argument_paths = [os.path.join(folder, word) for word in arguments]
    if any(os.path.isdir(argument_path) for argument_path in argument_paths):
        return False
    test_file = arguments[0].split(check_scope.NODE_SEPARATOR, 1)[0]
    test_path = os.path.join(folder, test_file)
    present = os.path.isfile(test_path) and source_paths.is_runnable_test_file(test_file)
    return present and check_scope.direct_check_scope(words, folder) == "targeted"


def sets_environment(words):
    """True when a word is an assignment or names `env`. The value of `-p` (a cap of systemd-run) is neither."""
    return any(
        "env" in word or ("=" in word and not word.startswith("-") and before != "-p")
        for before, word in zip(["", *words], words, strict=False)
    )


def redirect_target_nodes(statement):
    """The word node of each redirect target of the statement, read from the target's own text."""
    nodes = []
    for redirect in statement.redirects:
        target_statements = bash_ast.read_command("echo " + redirect.raw_target).statements
        for target_statement in target_statements:
            nodes.extend(target_statement.word_nodes[1:])
    return nodes


def may_run_locally(command, cwd):
    """True when each step that `placed_statements` gives (no folder move, no assignment-only step) is a lint step
    or a named test step, and the shell expands nothing that hides a step. False for text that cannot be read."""
    parsed = bash_ast.read_command(command)
    if not parsed.readable:
        return False
    if any(compound.kind == COMMAND_SUBSTITUTION for compound in parsed.compounds):
        return False
    steps = list(launched_command.placed_statements(parsed, str(cwd)))
    for step in steps:
        simple_command = list(step.statement.all_words)
        words = memory_cap_scope.program_words(simple_command)
        if words_after_start(words, LINT_PROGRAMS) is not None:
            continue
        before_program = simple_command[: len(simple_command) - len(words)]
        if sets_environment(before_program) or step.directory is None:
            return False
        word_nodes = [*step.statement.word_nodes, *redirect_target_nodes(step.statement)]
        if any(command_words.has_substitution_or_tilde(node) for node in word_nodes):
            return False
        if any(command_words.unquoted_expanding_word(node) for node in word_nodes):
            return False
        if not is_named_test_step(words, step.directory):
            return False
    return bool(steps)


def skips_check(setting, in_ci, command, cwd, workflow_present):
    """True when the setting leaves the check out. A repo with no workflow to run its suite (`workflow_present` False)
    keeps its local check. A repo whose suite runs in CI (`in_ci`) keeps its local check when `may_run_locally` holds
    for it, and an empty check stays as it is."""
    if not setting.on or not workflow_present:
        return False
    if not in_ci:
        return True
    return bool(command) and not may_run_locally(command, cwd)


def push_branch_command(directory):
    """The command a lane branch pushes through with the setting on, for `directory`'s repo."""
    quoted = shlex.quote(os.path.abspath(directory))
    return PUSH_BRANCH_COMMAND.format(quoted=quoted)
