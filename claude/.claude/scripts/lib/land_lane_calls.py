"""Whether a Bash command runs tools/land_lane.py or tools/merge_gate.py, and whether it is the plain gate command.

land_lane.py and merge_gate.py push to master from inside Python, so no git gate sees the push. The one form a
non-coder may run either in is the plain `python3 <main checkout's script> <lane worktree>`, with only `cd <dir>`
steps before it (`gate_steps` reads it; `is_trusted_gate_path` says the script word is the main checkout's copy).
A step runs a script when its command, after wrappers (env, nice, timeout, systemd-run, ...), is the script itself or
a Python interpreter whose first non-option word is the script or `-m` and its module, or when a launcher (xargs,
parallel, watch, flock, find -exec), read past its own options by launched_command, a shell `-c` text, an ssh command
text or an eval runs such a command. Text that watch or parallel joins and hands to a shell is read as shell text. A
word that only mentions it (an echo or grep argument, a `cat` or `rg` of the file, a heredoc body, a test file named
after it) runs nothing.
"""

import os
import re
import typing

import bash_ast
import command_words
import launched_command
import memory_cap_scope

SCRIPT_NAME = "land_lane.py"
GATE_SCRIPT_NAME = "merge_gate.py"
MODULE_NAMES = {SCRIPT_NAME: "land_lane", GATE_SCRIPT_NAME: "merge_gate"}
LANDING_SCRIPT_NAMES = (SCRIPT_NAME, GATE_SCRIPT_NAME)
TOOLS_RELATIVE_DIR = os.path.join(".claude", "scripts", "tools")
# Every character of a plain gate command. With no quote, escape, expansion, redirection, pipe or group character,
# each word the parser reads is the word the shell uses, but for a leading `~` or zsh `=`.
PLAIN_CHARACTERS = re.compile(r"[\w./~=@%+,:&; \n-]+", re.ASCII)


def is_python_launcher(word):
    """True when the word is a toolkit launcher that runs `python3` on its arguments (hook-python)."""
    return os.path.basename(word) in launched_command.INTERPRETER_LAUNCHER_SCRIPTS


def shell_runs_launched_script(program, script_name):
    """True when the program is a shell given a launcher file (`sh .../hook-python .../land_lane.py`) and the
    launcher runs the script."""
    if os.path.basename(program[0]) not in launched_command.SHELL_INTERPRETERS:
        return False
    file_index = command_words.skip_options(program, 1, {"-o", "+o"})
    if file_index >= len(program):
        return False
    if not is_python_launcher(program[file_index]):
        return False
    return program_runs_script(program[file_index:], script_name)


def program_runs_script(program, script_name):
    """True when the program is the script, or a Python interpreter (or the launcher of one, also run through a
    shell) whose first non-option word is that script or is its module name after `-m`."""
    if command_words.word_names_command(program[0], script_name):
        return True
    if shell_runs_launched_script(program, script_name):
        return True
    family = launched_command.interpreter_family(program[0])
    if is_python_launcher(program[0]):
        family = "python"
    if family != "python":
        return False
    value_options = launched_command.INTERPRETER_FAMILIES[family]["value_options"]
    script_index = command_words.skip_options(program, 1, value_options)
    if script_index >= len(program):
        return False
    if command_words.word_names_command(program[script_index], script_name):
        return True
    return program[script_index - 1] == "-m" and program[script_index] == MODULE_NAMES[script_name]


def launched_command_starts(program):
    """The indexes in a launcher's words where the command it runs may start: each Python interpreter word, the first
    word that is no option, and the word after each `-exec` or `-execdir`. Empty when the program is no launcher.
    This scan reads the script only at these, so in `xargs rg land_lane.py` it sees an argument; launched_runs_script
    also judges the launcher reader's entries."""
    if not launched_command.runs_through_launcher(program):
        return []
    first_plain_index = command_words.skip_options(program, 1, set())
    starts = []
    for index in range(1, len(program)):
        word = program[index]
        follows_exec = program[index - 1] in launched_command.EXEC_WORDS
        first_plain = index == first_plain_index
        is_python = launched_command.interpreter_family(word) == "python"
        if follows_exec or first_plain or is_python:
            starts.append(index)
    return starts


def nested_code_runs_script(words, script_name):
    """True when the shell text nested in the words (a shell `-c`, an eval, an ssh command text) runs the script."""
    nested_code = launched_command.nested_code_text(words)
    return nested_code is not None and runs_script(nested_code, script_name) is True


def scanned_start_runs_script(program, script_name):
    """True when a command at one of launched_command_starts is the script, run directly, by a Python interpreter,
    or in its nested shell text."""
    for index in launched_command_starts(program):
        if program_runs_script(program[index:], script_name):
            return True
        if nested_code_runs_script(program[index:], script_name):
            return True
    return False


def launched_entry_runs_script(launched, script_name):
    """True when one command the launcher reader gives is the script. Words the launcher execs are a step of their
    own. Text a shell reads is read as shell text, then the shell text nested in its words."""
    if launched.text is None:
        return step_runs_script(launched.words, script_name)
    if runs_script(launched.text, script_name) is True:
        return True
    return nested_code_runs_script(launched.words, script_name)


def launched_runs_script(program, script_name):
    """True when a command a launcher runs is the script: found at a start the scan names, or in an entry the
    launcher reader gives, which reads past the launcher's options."""
    if scanned_start_runs_script(program, script_name):
        return True
    entries = launched_command.launched_commands(program)
    return any(launched_entry_runs_script(launched, script_name) for launched in entries)


def step_runs_script(words, script_name):
    """True when the step's program is the script, run directly, as the script of a Python interpreter, through a
    launcher, or in the command text of a shell `-c`, an eval or an ssh call."""
    program = memory_cap_scope.program_words(words)
    if not program:
        return False
    if program_runs_script(program, script_name):
        return True
    if launched_runs_script(program, script_name):
        return True
    return nested_code_runs_script(program, script_name)


def _command_step_words(command):
    parsed = bash_ast.read_command(command)
    if not parsed.readable:
        return []
    return [list(statement.all_words) for statement in parsed.statements]


def runs_script(command, script_name):
    """True when a step of the command runs the script. Unreadable text returns `bash_ast.UNREADABLE`."""
    parsed = bash_ast.read_command(command)
    if not parsed.readable:
        return bash_ast.UNREADABLE
    return any(step_runs_script(list(statement.all_words), script_name) for statement in parsed.statements)


class GateStep(typing.NamedTuple):
    words: list
    plain: bool


def gate_steps(command, script_name=GATE_SCRIPT_NAME):
    """The steps of the command that run the script, each with whether it is the command's plain step
    (plain_gate_words)."""
    plain_words = plain_gate_words(command, script_name)
    return [
        GateStep(words, words == plain_words)
        for words in _command_step_words(command)
        if step_runs_script(words, script_name)
    ]


def plain_gate_words(command, script_name=GATE_SCRIPT_NAME):
    """The words of a plain command: `python3 <script> ...` as the last step, with only `cd` to one literal word
    before it, and no character that quotes, expands a variable or a glob, redirects, pipes or groups. None for any
    other command."""
    if not PLAIN_CHARACTERS.fullmatch(command):
        return None
    parsed = bash_ast.read_command(command)
    if not parsed.readable or not parsed.statements:
        return None
    steps = [list(statement.words) for statement in parsed.statements]
    if any(len(words) != 2 or words[0] != "cd" for words in steps[:-1]):
        return None
    gate_words = steps[-1]
    if len(gate_words) < 2 or gate_words[0] != "python3":
        return None
    if not command_words.word_names_command(gate_words[1], script_name):
        return None
    return gate_words


def is_trusted_gate_path(word, home, script_name=GATE_SCRIPT_NAME):
    """True when the word is absolute or starts with a home-folder tilde, resolves to the script in the main
    checkout's toolkit folder under home, and that file exists."""
    if word.startswith("~/"):
        word = os.path.join(home, word[2:])
    if not os.path.isabs(word):
        return False
    trusted = os.path.realpath(os.path.join(home, TOOLS_RELATIVE_DIR, script_name))
    if not os.path.isfile(trusted):
        return False
    return os.path.realpath(word) == trusted
