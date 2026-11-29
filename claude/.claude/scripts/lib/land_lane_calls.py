"""Whether a Bash command runs tools/land_lane.py.

land_lane.py pushes to master from inside Python, so no git gate sees the push. Only the user runs it, as a `!` line;
a session's call that runs it is denied. A step runs it when its command, after wrappers (env, nice, timeout,
systemd-run, ...), is the script itself or a Python interpreter whose first non-option word is the script or
`-m land_lane`, or when a launcher (xargs, parallel, watch, flock, find -exec), read past its own options by
launched_command, a shell `-c` text, an ssh command text or an eval runs such a command. Text that watch or parallel
joins and hands to a shell is read as shell text. A word that only mentions it (an echo or grep argument, a `cat`
or `rg` of the file, a heredoc body, a test file named after it) runs nothing.
"""
import os

import launched_command
import memory_cap_scope
import shell_command
import shell_statements

SCRIPT_NAME = "land_lane.py"
MODULE_NAME = "land_lane"


def names_script(word):
    return os.path.basename(word) == SCRIPT_NAME


def is_python_launcher(word):
    """True when the word is a toolkit launcher that runs `python3` on its arguments (hook-python)."""
    return os.path.basename(word) in shell_statements.INTERPRETER_LAUNCHER_SCRIPTS


def shell_runs_launched_script(program):
    """True when the program is a shell given a launcher file (`sh .../hook-python .../land_lane.py`) and the
    launcher runs land_lane.py."""
    if os.path.basename(program[0]) not in shell_command.SHELL_INTERPRETERS:
        return False
    file_index = shell_command.skip_options(program, 1, set())
    if file_index >= len(program):
        return False
    if not is_python_launcher(program[file_index]):
        return False
    return program_runs_script(program[file_index:])


def program_runs_script(program):
    """True when the program is land_lane.py, or a Python interpreter (or the launcher of one, also run through a
    shell) whose first non-option word is that script or is the module name after `-m`."""
    if names_script(program[0]):
        return True
    if shell_runs_launched_script(program):
        return True
    family = shell_command.interpreter_family(program[0])
    if is_python_launcher(program[0]):
        family = "python"
    if family != "python":
        return False
    value_options = shell_command.INTERPRETER_FAMILIES[family]["value_options"]
    script_index = shell_command.skip_options(program, 1, value_options)
    if script_index >= len(program):
        return False
    if names_script(program[script_index]):
        return True
    return program[script_index - 1] == "-m" and program[script_index] == MODULE_NAME


def launched_command_starts(program):
    """The indexes in a launcher's words where the command it runs may start: each Python interpreter word, the first
    word that is no option, and the word after each `-exec` or `-execdir`. Empty when the program is no launcher.
    This scan reads the script only at these, so in `xargs rg land_lane.py` it sees an argument; launched_runs_land_lane
    also judges the launcher reader's entries."""
    if not shell_command.runs_through_launcher(program):
        return []
    first_plain_index = shell_command.skip_options(program, 1, set())
    starts = []
    for index in range(1, len(program)):
        word = program[index]
        follows_exec = program[index - 1] in launched_command.EXEC_WORDS
        first_plain = index == first_plain_index
        is_python = shell_command.interpreter_family(word) == "python"
        if follows_exec or first_plain or is_python:
            starts.append(index)
    return starts


def nested_code_runs_land_lane(words):
    """True when the shell text nested in the words (a shell `-c`, an eval, an ssh command text) runs land_lane.py."""
    nested_code = shell_command.nested_code_text(words)
    return nested_code is not None and runs_land_lane(nested_code)


def scanned_start_runs_land_lane(program):
    """True when a command at one of launched_command_starts is land_lane.py, run directly, by a Python interpreter,
    or in its nested shell text."""
    for index in launched_command_starts(program):
        if program_runs_script(program[index:]):
            return True
        if nested_code_runs_land_lane(program[index:]):
            return True
    return False


def launched_entry_runs_land_lane(launched):
    """True when one command the launcher reader gives is land_lane.py. Words the launcher execs are a step of their
    own. Text a shell reads is read as shell text, then the shell text nested in its words."""
    if launched.text is None:
        return step_runs_land_lane(launched.words)
    if runs_land_lane(launched.text):
        return True
    return nested_code_runs_land_lane(launched.words)


def launched_runs_land_lane(program):
    """True when a command a launcher runs is land_lane.py: found at a start the scan names, or in an entry the
    launcher reader gives, which reads past the launcher's options."""
    if scanned_start_runs_land_lane(program):
        return True
    entries = launched_command.launched_commands(program)
    return any(launched_entry_runs_land_lane(launched) for launched in entries)


def step_runs_land_lane(words):
    """True when the step's program is land_lane.py, run directly, as the script of a Python interpreter, through a
    launcher, or in the command text of a shell `-c`, an eval or an ssh call."""
    program = memory_cap_scope.program_words(words)
    if not program:
        return False
    if program_runs_script(program):
        return True
    if launched_runs_land_lane(program):
        return True
    return nested_code_runs_land_lane(program)


def runs_land_lane(command):
    """True when a step of the command runs land_lane.py. Text shlex cannot read is cut on its operators and split on
    blanks, so a step is still read."""
    code = shell_statements.shell_code(command)
    return any(step_runs_land_lane(words) for words in shell_command.step_words(code))
