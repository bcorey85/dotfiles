"""launched_command.py: the command a simple command finally runs. The command a launcher runs (xargs, watch, flock,
parallel, find -exec), read past the launcher's own options; the wrappers, interpreters and docker calls that stand
before it; the scripts that run as trusted data; and the folder each statement runs in (`placed_statements`).
Owner of the launcher option table and of every function that peels wrappers.

Known limits: an abbreviated long option (`--max-a 1`) reads as a flag, an option missing from a parallel table reads
as a flag, a parallel `--arg-sep` word does not end the command, `parallel ::: 'cmd'` names no command here, and
`find -ok` and `-okdir` are not read. A word reader that leaves every redirect in the words when the command
holds a number before a spaced redirect (`5 > f`) or a quoted operator character (`-d ';'`) hides a launched command
behind a redirect before it. A redirect before the launched command then hides it behind xargs, flock, or watch and
parallel told to exec, so land_lane_calls allows
`xargs -n 1 < list X`, `flock 9 < l X` and `xargs -d ';' < list X`; plain watch and parallel still find it in their
joined text. `timeout 5 < l X` is no launcher call, reaches no entry here and is allowed.
A process substitution that holds a blank (`xargs -a <(printf a) X`) splits into words, so its tail reads as the
launched command; `ssh host X` as separate words is not read. A reader that cuts an unquoted `$(...)` or `$((...))`
in an option value into steps of its own allows `xargs -P$(nproc) -n 1 X` and `flock -w $((1+1)) /tmp/l X`;
the quoted form is read.
A launcher nested in another launcher, or in text a launcher runs, is judged as the bare form is. So one whose
first non-option word is land_lane.py, such as an argument file or lock file (`flock /tmp/l xargs -a land_lane.py cat`),
is blocked.

Imports the standard library, bash_ast and command_words only; no `shell_*` module."""

import itertools
import os
import pathlib
import posixpath
import re
import sys
from typing import NamedTuple

import bash_ast
import command_words

EXEC_WORDS = ("-exec", "-execdir")
ARGUMENT_SOURCE_WORDS = (":::", ":::+", "::::", "::::+")
SHELL_TEXT_FLOCK_OPTIONS = ("-c", "--command")
# docker, podman and docker compose options that take the next word as their value.
# `--opt=value` is one word, read as a flag.
DOCKER_VALUE_OPTIONS = {
    "-e",
    "--env",
    "-w",
    "--workdir",
    "-u",
    "--user",
    "--entrypoint",
    "-v",
    "--volume",
    "--name",
    "-p",
    "--publish",
    "--network",
    "--env-file",
    "-f",
    "--file",
    "--project-name",
    "--project-directory",
    "--profile",
    "-l",
    "--label",
    "--mount",
    "--add-host",
    "--cap-add",
    "--cap-drop",
    "--hostname",
    "--platform",
    "--context",
    "--volumes-from",
    "-m",
    "--memory",
    "--cpus",
    "--gpus",
    "--shm-size",
    "--ulimit",
    "--tmpfs",
    "--device",
    "--restart",
    "--pull",
    "--security-opt",
    "--log-opt",
    "--index",
    "--ansi",
    "--progress",
    "--log-driver",
    "--cidfile",
    "--ipc",
    "--pid",
    "--cgroupns",
    "--systemd",
    "--stop-signal",
    "--detach-keys",
    "--net",
    "--pod",
    "--userns",
    "--uts",
    "--cgroup-parent",
    "--dns",
    "--dns-search",
    "--dns-option",
    "--group-add",
    "--health-cmd",
    "--health-interval",
    "--health-retries",
    "--health-timeout",
    "--stop-timeout",
    "--ip",
    "--ip6",
    "--mac-address",
    "--label-file",
    "--pids-limit",
    "--memory-swap",
    "--cpu-shares",
    "--cpuset-cpus",
    "--blkio-weight",
    "--runtime",
    "--sysctl",
    "--storage-opt",
    "--volume-driver",
    "--domainname",
    "--expose",
    "--link",
    "--network-alias",
    "--isolation",
    "--kernel-memory",
    "--oom-score-adj",
    "--attach",
    "-a",
    "-H",
    "--host",
    "-c",
    "--config",
    "--log-level",
    "--tlscacert",
    "--tlscert",
    "--tlskey",
    "--connection",
    "--url",
    "--identity",
    "--root",
    "--runroot",
    "--storage-driver",
    "-h",
    "--memory-reservation",
    "--cpu-period",
    "--cpu-quota",
    "--cpuset-mems",
    "--device-cgroup-rule",
    "--device-read-bps",
    "--device-write-bps",
    "--annotation",
    "--tz",
    "--secret",
}
GROUP_WORDS = {"{", "!", "if", "then", "elif", "else", "while", "until", "do"}
SHELL_INTERPRETERS = {"sh", "bash", "zsh", "dash", "ksh"}
# Programs that run the command named after their own words (`find -exec` is read apart: runs_through_launcher).
LAUNCHER_PROGRAMS = ("xargs", "parallel", "watch", "flock")
# Container programs: `exec` and `run` run the command named after them inside a container.
CONTAINER_PROGRAMS = ("docker", "podman")
# Programs whose `exec` and `run` take a service, container or image (`docker` itself, and the compose launcher).
COMPOSE_PROGRAMS = ("docker", "docker-compose")
# Other programs that run their arguments as commands, locally or on another host.
ARGUMENT_RUNNER_PROGRAMS = ("eval", "su", "script", "ssh")
# A command text that names one of these as a word may run code the parser does not read: a shell's `-c` text, an
# `eval` argument, a command run through another program or on another host. A quoted mention counts, except a
# shell name right after a `|` or a backslash: that is a regex alternative such as `(py|sh)`. A name that is part of
# a file name (`run.sh`, `~/.ssh/config`, `deploy-script.py`, `ssh-keygen`) is no runner: a `.` before it or a `.` or
# `-` after it joins it to a longer word.
CODE_RUNNERS = re.compile(
    r"(?<![|\\.])\b(" + "|".join(sorted(SHELL_INTERPRETERS)) + r")(?=\.exe\b|(?![\w.-]))"
    r"|(?<!\.)\b(" + "|".join(ARGUMENT_RUNNER_PROGRAMS + LAUNCHER_PROGRAMS) + r")(?=\.exe\b|(?![\w.-]))"
    r"|\bgit\b[^\n]*\brebase\b[^\n]*\s(--exec|-x)\b"
    r"|\bfind\b[^\n]*\s-exec(dir)?\b"
    r"|\b(" + "|".join(CONTAINER_PROGRAMS) + r")\b[^\n]*\b(exec|run)\b"
    r"|\bkubectl\b[^\n]*\bexec\b"
)
SHELL_VALUE_OPTIONS = {"--rcfile", "--init-file", "--init"}
# Words that run the command after them; each maps to the options that take the next word as their value.
WRAPPER_VALUE_OPTIONS = {
    "env": {"-u", "--unset", "-C", "--chdir", "-S", "--split-string"},
    "sudo": {
        "-u",
        "--user",
        "-g",
        "--group",
        "-h",
        "--host",
        "-p",
        "--prompt",
        "-C",
        "-r",
        "-t",
        "-U",
        "-D",
        "-R",
        "--chdir",
        "--chroot",
    },
    "doas": {"-u", "-C"},
    "timeout": {"-s", "--signal", "-k", "--kill-after"},
    "nice": {"-n", "--adjustment"},
    "nohup": set(),
    "time": {"-o", "--output", "-f", "--format"},
    "command": set(),
    "exec": {"-a"},
    "builtin": set(),
    "stdbuf": {"-i", "-o", "-e"},
    "setsid": set(),
    "detach": set(),
    "ionice": {"-c", "-n", "-p"},
    "unbuffer": set(),
    "taskset": set(),
    # zsh precommand modifiers: each runs the command after it (`-` is a login-shell marker, a lone word).
    "nocorrect": set(),
    "noglob": set(),
    "-": set(),
}
# The wrappers whose first word after their options is a value, not the command: timeout's duration, taskset's CPU
# mask or list.
WRAPPERS_WITH_A_LEADING_VALUE = {"timeout", "taskset"}
# `uv run`, `poetry run` and `pipenv run` run the command after their options.
RUNNER_WRAPPERS = {
    "uv": {
        "--with",
        "--with-requirements",
        "--python",
        "-p",
        "--directory",
        "--project",
        "--env-file",
        "--group",
        "--extra",
        "--package",
        "--index",
    },
    "poetry": {"-C", "--directory", "-P", "--project"},
    "pipenv": {"--python", "--pypi-mirror"},
}
# By interpreter family: the name pattern, the flags after which it runs no program from stdin or a script (a module,
# a version, help), the options that take the next word as their value, the letters that end a short-flag cluster
# whose next word is code (`-c`, `-Bc`, `-le`), the letters whose attached value ends the walk with no code
# (`-mcProfile`; the next word is not consumed), and the long flags that take the next word as code. nodejs is the
# node family.
INTERPRETER_FAMILIES = {
    "python": {
        "name": r"python[\d.]*",
        "no_stdin_code_flags": {"-m", "-V", "-VV", "--version", "-h", "--help"},
        "value_options": {"-W", "-X", "-Q"},
        "inline_code_letters": "c",
        "attached_value_letters": "m",
        "inline_code_flags": set(),
    },
    "perl": {
        "name": r"perl",
        "no_stdin_code_flags": {"-v", "-V", "--version", "-h", "--help"},
        "value_options": {"-I", "-M", "-C"},
        "inline_code_letters": "eE",
        "attached_value_letters": "xF",
        "inline_code_flags": set(),
    },
    "ruby": {
        "name": r"ruby",
        "no_stdin_code_flags": {"-v", "--version", "-h", "--help"},
        "value_options": {"-I", "-r", "-C", "-E"},
        "inline_code_letters": "e",
        "attached_value_letters": "xFK",
        "inline_code_flags": set(),
    },
    "node": {
        "name": r"node(?:js)?",
        "no_stdin_code_flags": {"-v", "--version", "-h", "--help"},
        "value_options": {"-r", "--require", "--import", "-C", "--conditions"},
        "inline_code_letters": "ep",
        "attached_value_letters": "",
        "inline_code_flags": {"--print", "--eval"},
    },
    "php": {
        "name": r"php",
        "no_stdin_code_flags": {"-v", "--version", "-h", "--help"},
        "value_options": {"-d", "-c", "-r"},
        "inline_code_letters": "r",
        "attached_value_letters": "f",
        "inline_code_flags": set(),
    },
}
INTERPRETER = re.compile("|".join(family["name"] for family in INTERPRETER_FAMILIES.values()), re.I)
MANAGE_SCRIPT = "manage.py"
# Words that name stdin as the program file of an interpreter, like `-`.
STDIN_PROGRAM_FILES = {"-", "/dev/stdin", "/dev/fd/0", "/proc/self/fd/0"}
# Redirections that carry code inside the command: a heredoc or a here-string. A file read with `<` is a script file,
# as in `python3 <file>`.
STDIN_CODE_REDIRECTIONS = {"<<", "<<<"}
# More programs that run their argument or stdin as code, or are git itself, so a path to one is no script run.
OTHER_CODE_RUNNING_PROGRAMS = (
    "git",
    "find",
    "fish",
    "busybox",
    "csh",
    "tcsh",
    "mksh",
    "nu",
    "pwsh",
    "awk",
    "gawk",
    "sed",
    "expect",
    "runuser",
    "sg",
    "tmux",
    "nix-shell",
)
# A path to one of these runs its argument or stdin as commands (or is git), so it is no script run.
NOT_SCRIPT_PROGRAMS = (
    SHELL_INTERPRETERS
    | set(LAUNCHER_PROGRAMS)
    | set(ARGUMENT_RUNNER_PROGRAMS)
    | set(CONTAINER_PROGRAMS)
    | set(OTHER_CODE_RUNNING_PROGRAMS)
)
# Scripts in the trusted toolkit folders that run `exec <interpreter> "$@"`: each is read as that interpreter.
INTERPRETER_LAUNCHER_SCRIPTS = {"hook-python": "python3"}
# A later word of these flags, alone or as `<flag>=<value>`, makes a run no script run: the value may run as a
# command, and a test runner runs files as code.
COMMAND_VALUE_FLAGS = ("--test",)


class LauncherOptions(NamedTuple):
    value_options: frozenset
    attached_value_letters: frozenset
    takes_leading_word: bool
    runs_joined_text: bool
    exec_options: frozenset
    ends_at_argument_source: bool


class LaunchedCommand(NamedTuple):
    """`words` are the launched words as typed. `text` is what a shell reads, or None when the launcher execs
    `words`."""

    words: list
    text: str | None


class LauncherRead(NamedTuple):
    """`start` is the index after the options; `flags` are the options read, each short-cluster flag on its own."""

    start: int
    flags: frozenset


def option_set(text):
    """The blank-separated options of the text, as a frozenset."""
    return frozenset(text.split())


LAUNCHER_OPTIONS = {
    "xargs": LauncherOptions(
        value_options=option_set(
            "-a -d -E -I -L -n -P -s -J -R -S --arg-file --delimiter --max-args --max-procs "
            "--max-chars --process-slot-var"
        ),
        attached_value_letters=frozenset("eil"),
        takes_leading_word=False,
        runs_joined_text=False,
        exec_options=frozenset(),
        ends_at_argument_source=False,
    ),
    "watch": LauncherOptions(
        value_options=option_set("-n -q -s --interval --equexit --shotsdir"),
        attached_value_letters=frozenset("d"),
        takes_leading_word=False,
        runs_joined_text=True,
        exec_options=frozenset(("-x", "--exec")),
        ends_at_argument_source=False,
    ),
    "flock": LauncherOptions(
        value_options=option_set("-w -E --timeout --wait --conflict-exit-code --start --length"),
        attached_value_letters=frozenset(),
        takes_leading_word=True,
        runs_joined_text=False,
        exec_options=frozenset(),
        ends_at_argument_source=False,
    ),
    "parallel": LauncherOptions(
        value_options=option_set(
            "-j -P -N -n -L -I -a -S -d -C -E -s -U --jobs --max-procs --max-replace-args --max-args --arg-file "
            "--sshlogin --sshloginfile --delimiter --colsep --max-chars --delay --timeout --joblog --results "
            "--workdir --wd --tmpdir --load --memfree --retries --halt --tagstring --block --nice --env --header "
            "--recstart --recend"
        ),
        attached_value_letters=frozenset("eil"),
        takes_leading_word=False,
        runs_joined_text=True,
        exec_options=frozenset(("-q", "--quote")),
        ends_at_argument_source=True,
    ),
}


def value_taking_letters(value_options, attached_value_letters):
    """The letters that take a value: the required ones and the attached-only ones."""
    return command_words.one_letter_options(value_options) | attached_value_letters


def option_takes_next_word(word, value_options, attached_value_letters):
    """True for an exact match in value_options. A short cluster takes the next word only when its first
    value-taking letter (required or attached-only) is its last letter and is a required one."""
    if word in value_options:
        return True
    required_letters = command_words.one_letter_options(value_options)
    value_letters = value_taking_letters(value_options, attached_value_letters)
    if not command_words.value_letter_ends_cluster(word, value_letters):
        return False
    return word[-1] in required_letters


def cluster_flags(word, value_letters):
    """The flags of a short cluster before its first value letter, each as `-x`."""
    letters = command_words.flags_before_value(word, value_letters)
    return {"-" + letter for letter in letters}


def read_launcher_options(words, options):
    """The options of a launcher call from index 1 to the first plain word or a bare `--`. A launcher with a leading
    word (flock) reads a bare `-` as that word."""
    value_letters = value_taking_letters(options.value_options, options.attached_value_letters)
    flags = set()
    index = 1
    while index < len(words) and words[index].startswith("-"):
        word = words[index]
        if word == "--":
            index += 1
            break
        if word == "-" and options.takes_leading_word:
            break
        if command_words.is_short_cluster(word):
            flags |= cluster_flags(word, value_letters)
        else:
            flags.add(word)
        takes_next = option_takes_next_word(word, options.value_options, options.attached_value_letters)
        index += 2 if takes_next else 1
    start = min(index, len(words))
    return LauncherRead(start=start, flags=frozenset(flags))


def find_commands(program):
    """One entry per `-exec` or `-execdir`: the words after it, no text."""
    commands = []
    for index, word in enumerate(program):
        if word in EXEC_WORDS:
            commands.append(LaunchedCommand(program[index + 1 :], None))
    return commands


def words_before_argument_source(words):
    for index, word in enumerate(words):
        if word in ARGUMENT_SOURCE_WORDS:
            return words[:index]
    return words


def flock_command(words, program=None):
    """flock's lock word is skipped; `-c` or `--command` (before or after the lock word) gives shell text."""
    if program:
        for idx, word in enumerate(program[1:], start=1):
            if word == "--":
                break
            if word in SHELL_TEXT_FLOCK_OPTIONS and idx + 1 < len(program):
                return LaunchedCommand([], program[idx + 1])
            if word.startswith("--command="):
                return LaunchedCommand([], word.split("=", 1)[1])
    rest = words[1:]
    if rest and rest[0] in SHELL_TEXT_FLOCK_OPTIONS:
        text = rest[1] if len(rest) > 1 else ""
        return LaunchedCommand([], text)
    return LaunchedCommand(rest, None)


def runs_through_launcher(words):
    """True when the command's words start with a LAUNCHER_PROGRAMS program or a `find` with `-exec`/`-execdir`."""
    if not words:
        return False
    program = posixpath.basename(words[0])
    if program in LAUNCHER_PROGRAMS:
        return True
    return program == "find" and any(word in ("-exec", "-execdir") for word in words)


def launched_commands(program):
    """The commands the launcher program runs; empty when the program is no launcher."""
    if not runs_through_launcher(program):
        return []
    name = posixpath.basename(program[0])
    if name == "find":
        return find_commands(program)
    options = LAUNCHER_OPTIONS[name]
    launcher_read = read_launcher_options(program, options)
    words = program[launcher_read.start :]
    if options.takes_leading_word:
        return [flock_command(words, program)]
    if options.ends_at_argument_source:
        words = words_before_argument_source(words)
    if options.runs_joined_text and not launcher_read.flags & options.exec_options:
        return [LaunchedCommand(words, " ".join(words))]
    return [LaunchedCommand(words, None)]


def launched_command(launcher_arguments, program_names):
    """(basename, the words after it) of the first word among a launcher's words whose basename is in
    `program_names`, or None. The launcher's own flags are not parsed, so `xargs grep tee f` reads as a `tee` of
    `f` too."""
    for position, word in enumerate(launcher_arguments):
        program = os.path.basename(word)
        if program in program_names:
            return program, launcher_arguments[position + 1 :]
    return None


def code_letter_position(word, family):
    # The index in word of the code letter of a short-flag cluster of the INTERPRETER_FAMILIES entry `family` (`-c`,
    # `-Bc`), or None. The cluster is read one letter at a time: a value option ends it, because the rest of the word
    # is its value (`-rdotenv/config`, `-Xtracemalloc`).
    if not re.match(r"-[a-zA-Z]", word):
        return None
    for position, letter in enumerate(word[1:], start=1):
        if letter in family["inline_code_letters"]:
            return position
        if letter in family["attached_value_letters"]:
            return None  # the rest of the word is this option's value, not a code letter (`-mcProfile`, `-fw.php`)
        if not letter.isalpha() or "-" + letter in family["value_options"]:
            return None
    return None


def is_inline_code_option(word, family):
    # True when word is an option of the INTERPRETER_FAMILIES entry `family` that carries code: a short-flag cluster
    # ending in a code letter, or a long code flag. Code attached to the cluster (`-cprint(1)`) counts.
    if word in family["inline_code_flags"]:
        return True
    return code_letter_position(word, family) is not None


def attached_inline_code(word, family):
    # The code attached to the code letter of an option for which is_inline_code_option is True (`-cprint(1)` gives
    # `print(1)`); "" when the code is the next word (`-c`, `-Bc`) or the option is a long flag.
    if word in family["inline_code_flags"]:
        return ""
    position = code_letter_position(word, family)
    if position is None:
        return ""
    return word[position + 1 :]


def interpreter_family(word):
    # The INTERPRETER_FAMILIES key whose name fully matches the basename of word (/usr/bin/python3.12, nodejs), or None.
    program = os.path.basename(word)
    for family, rules in INTERPRETER_FAMILIES.items():
        if re.fullmatch(rules["name"], program, re.I):
            return family
    return None


def unwrap_docker(words):
    """The command that a `docker compose exec|run`, `docker-compose exec|run`, `docker exec|run` or `docker
    container exec|run` call runs inside its container, as a list of words (empty when it names none). None when the
    words are not such a call. An option that takes a value is skipped with its value; any other option is a flag."""
    command_start = docker_command_start(words)
    if command_start is None:
        return None
    return words[command_start:]


def docker_command_start(words):
    # The index in words where the command run inside the container starts, or None when the words are not a docker
    # exec or run call.
    if not words:
        return None

    group_words = ("compose", "container") if words[0] == "docker" else ()
    found = container_subcommand(words, COMPOSE_PROGRAMS, group_words, ("exec", "run"))
    if found is None:
        return None
    # The word after the options is the service, container or image; the rest is the command.
    return min(found[1] + 1, len(words))


def container_subcommand(words, programs, group_words, verbs):
    """(verb_index, target_index) of a docker or podman call whose words start at the program: the index of the verb
    after the global options and an optional group word, and the index of the service, container or image after the
    verb's own options (len(words) when the call names none). None when the program is not in `programs` or the verb
    is not in `verbs`."""
    if not words or words[0] not in programs:
        return None
    index = command_words.skip_options(words, 1, DOCKER_VALUE_OPTIONS, clusters_take_values=True)
    if index < len(words) and words[index] in group_words:
        index = command_words.skip_options(words, index + 1, DOCKER_VALUE_OPTIONS, clusters_take_values=True)
    if index >= len(words) or words[index] not in verbs:
        return None
    target_index = command_words.skip_options(words, index + 1, DOCKER_VALUE_OPTIONS, clusters_take_values=True)
    return index, target_index


class ContainerRun(NamedTuple):
    """Where a container run call sits in its words: `run_index` is the index of the `run` word, `image_index` the
    index of the image word, len(words) when the call names none."""

    run_index: int
    image_index: int


def container_run(words):
    """Where the `run` word and the image sit in a docker or podman `run` or `container run` call whose words start
    at the program, as a ContainerRun; image_index is len(words) when the call names no image. None when the words
    are not such a call."""
    found = container_subcommand(words, CONTAINER_PROGRAMS, ("container",), ("run",))
    if found is None:
        return None
    return ContainerRun(*found)


def docker_forwarded_variables(words):
    """The names of the host variables that a docker exec or run call passes into the container with `-e NAME`,
    `--env NAME`, `--env=NAME` or `-eNAME` (an option that sets a value, `-e NAME=value`, forwards none). An empty
    set when the words are not such a call."""
    return {value for value in docker_environment_values(words) if "=" not in value}


def docker_set_variables(words):
    """The names of the variables that a docker exec or run call sets inside the container with `-e NAME=value`,
    `--env NAME=value`, `--env=NAME=value` or `-eNAME=value`. An empty set when the words are not such a call."""
    return {value.split("=", 1)[0] for value in docker_environment_values(words) if "=" in value}


def docker_environment_values(words):
    # The value of each -e or --env option of a docker exec or run call: `NAME` or `NAME=value`.
    command_start = docker_command_start(words)
    if command_start is None:
        return []

    values = []
    index = 1
    while index < command_start:
        word = words[index]
        index += 1
        value = None
        if word in ("-e", "--env"):
            value = words[index] if index < command_start else None
            index += 1
        else:
            value = _attached_environment_value(word)
        if value is None and word in DOCKER_VALUE_OPTIONS:
            index += 1
        if value:
            values.append(value)
    return values


def _attached_environment_value(word):
    # The value in `--env=NAME` or `-eNAME`, or None when the word is neither.
    if word.startswith("--env="):
        return word[len("--env=") :]
    if word.startswith("-e") and not word.startswith("--"):
        return word[2:]
    return None


def command_after_wrappers(words, peel_containers=True):
    """The words of the command that a simple command finally runs, with the wrapper words, their flags and their
    values dropped: each WRAPPER_VALUE_OPTIONS word (env, sudo, timeout, setsid, detach, ...) with its flags and
    values (but not `command -v`/`-V`, which is the command itself), NAME=value assignments, uv/poetry/pipenv run,
    a leading group word (GROUP_WORDS) and, unless peel_containers is False, a docker exec or run call. Words that
    name no wrapper come back as they are; an empty list when the wrappers name no command."""
    word_lists = list(_peeled_word_lists(words, peel_containers))
    return word_lists[-1]


def wrapper_chain(words):
    """The basename of each wrapper word that command_after_wrappers drops, in order, then the basename of the final
    command word. Empty only when the words are empty or only NAME=value assignments; words that are only wrappers
    give just the wrapper names."""
    return [os.path.basename(step[0]) for step in _peeled_word_lists(words) if step]


def _peeled_word_lists(words, peel_containers=True):
    # Each word list on the way through the wrappers, assignments dropped: first the whole command, then the words
    # after each peeled wrapper, last the command the wrappers run. Only the last one can be empty: the wrappers
    # named no command.
    while True:
        words = command_words.without_assignments(words)
        yield words
        if not words:
            return

        peeled = _peel_wrapper_once(words, peel_containers)
        if peeled is None:
            return
        words = peeled


def _peel_wrapper_once(words, peel_containers):
    # The words after the one wrapper that words starts with, or None when it starts with no wrapper to peel.
    name = os.path.basename(words[0])
    container_command = unwrap_docker(words) if peel_containers else None
    if container_command is not None:
        return container_command
    if words[0] in GROUP_WORDS:
        return words[1:]
    if name in RUNNER_WRAPPERS:
        return _peel_runner_wrapper(words, name)
    if name in WRAPPER_VALUE_OPTIONS:
        return _peel_option_wrapper(words, name)
    return None


def _peel_runner_wrapper(words, name):
    # The words after `uv run`, `poetry run` or `pipenv run` and its options, or None for any other subcommand.
    if len(words) < 2 or words[1] != "run":
        return None
    command_start = command_words.skip_options(words, 2, RUNNER_WRAPPERS[name])
    return words[command_start:]


def _peel_option_wrapper(words, name):
    # The words after a WRAPPER_VALUE_OPTIONS wrapper, its options and its leading value; None for `command -v`.
    if name == "command" and words[1:2] in (["-v"], ["-V"]):
        return None
    rest = words[command_words.skip_options(words, 1, WRAPPER_VALUE_OPTIONS[name], clusters_take_values=True) :]
    if name in WRAPPERS_WITH_A_LEADING_VALUE:
        return rest[1:]
    return rest


def peeled_commands(simple_commands):
    # The words of each simple command with its wrappers peeled; a command that is only wrappers is dropped.
    unwrapped = (command_after_wrappers(words) for words in simple_commands)
    return [words for words in unwrapped if words]


def resolved_command_words(command):
    """The words of each statement of `command`, quotes resolved and wrapper words dropped; empty when the text cannot
    be read."""
    parsed = bash_ast.read_command(command)
    if not parsed.readable:
        return []
    return peeled_commands([list(statement.all_words) for statement in parsed.statements])


def names_code_runner(command):
    """True when the command text names a code runner (CODE_RUNNERS) as a word."""
    return bool(CODE_RUNNERS.search(command))


def runs_shell(words):
    """True when the simple command, once its wrapper words are dropped, runs a shell interpreter."""
    words = command_after_wrappers(words)
    return bool(words) and os.path.basename(words[0]).lower() in SHELL_INTERPRETERS


def shell_code_argument(words):
    """The code text a shell interpreter runs from its `-c` option (`-c`, `-lc`, `-x -c`), once wrapper words are
    dropped; None when the words run no shell or give it no `-c` code."""
    words = command_after_wrappers(words)
    if not words or os.path.basename(words[0]).lower() not in SHELL_INTERPRETERS:
        return None

    index = 1
    while index < len(words) and words[index].startswith(("-", "+")):
        word = words[index]
        if word.startswith("-") and not word.startswith("--") and "c" in word[1:]:
            return _code_after_option(words, index)
        # An option takes the next word as its value: a long option named in SHELL_VALUE_OPTIONS, or a short-option
        # cluster ending in `o` or `O` (`-o`, `+o`, `-euo`).
        takes_value = word in SHELL_VALUE_OPTIONS or (not word.startswith("--") and word[-1] in "oO")
        index += 2 if takes_value else 1
    return None


def nested_code_text(words):
    """The command text a step hands to another command line: a shell's `-c` code (shell_code_argument), an `eval`
    step's joined arguments, or an `ssh` step's last word when it holds a blank. None when the step carries none."""
    shell_code = shell_code_argument(words)
    if shell_code is not None:
        return shell_code

    program_words = command_after_wrappers(words)
    if len(program_words) < 2:
        return None
    program = os.path.basename(program_words[0])
    if program == "eval":
        return " ".join(program_words[1:])
    if program == "ssh" and re.search(r"\s", program_words[-1]):
        return program_words[-1]
    return None


def _code_after_option(words, index):
    # The `-c` code text in the word after the option at index, or None when the option is last.
    if index + 1 >= len(words):
        return None
    # The shell removes a backslash before `$` or a backtick inside double quotes; shlex keeps it.
    return re.sub(r"\\([$`])", r"\1", words[index + 1])


def nested_pipefail_start(words, outer_state):
    """The pipefail state the text a step hands on starts with: a shell's `-c` code has that shell's own option, ssh
    text has a new remote shell with it off, and `eval` text keeps the outer state."""
    if shell_code_argument(words) is not None:
        return bool(command_words.pipefail_option(words))
    if os.path.basename(words[0]) == "ssh":
        return False
    return outer_state


def word_moves_directory(word, move_letter, wrapper):
    # True for `--chdir`, `-<move_letter>...`, or a short cluster whose first value letter is move_letter.
    if word.startswith("--chdir") or word.startswith("-" + move_letter):
        return True
    letter = command_words.first_value_letter(word, WRAPPER_VALUE_OPTIONS[wrapper])
    return letter == move_letter


def wrapper_moves_directory(words):
    """True when an `env` or `sudo` wrapper of the simple command `words` runs the command in another directory:
    `env -C <dir>`, `env -C<dir>`, `env --chdir`, `sudo -D <dir>`, `sudo -D<dir>`, `sudo --chdir`, and a short
    cluster whose first value letter is that letter (`env -vC <dir>`). (`sudo -C` is close-from, not a directory
    move.)"""
    word_lists = list(_peeled_word_lists(words))
    for before, after in itertools.pairwise(word_lists):
        wrapper = os.path.basename(before[0])
        if wrapper not in ("env", "sudo"):
            continue
        move_letter = "C" if wrapper == "env" else "D"
        wrapper_words = before[1 : len(before) - len(after)]
        if any(word_moves_directory(word, move_letter, wrapper) for word in wrapper_words):
            return True
    return False


def reads_code_from_stdin(words, redirections, piped):
    """True when the simple command runs a bare interpreter whose program text arrives on stdin: `python3 -`, a
    heredoc or here-string into it, or a pipe into it. An interpreter given a script file (also by `<`), `-m` or a
    version flag reads stdin as data, not as code. `manage.py shell` is a bare interpreter: it runs stdin as code."""
    words = command_after_wrappers(words)
    if not words:
        return False

    if os.path.basename(words[0]) == MANAGE_SCRIPT:
        words = ["python", *words]
    if not INTERPRETER.fullmatch(os.path.basename(words[0])):
        return False

    family = interpreter_family(words[0])
    value_options = INTERPRETER_FAMILIES[family]["value_options"]
    no_stdin_code_flags = INTERPRETER_FAMILIES[family]["no_stdin_code_flags"]
    index = 1
    while index < len(words):
        word = words[index]
        if word in STDIN_PROGRAM_FILES:
            return True
        if os.path.basename(word) == MANAGE_SCRIPT and words[index + 1 : index + 2] == ["shell"]:
            break
        if family == "python" and word.startswith("-m") and len(word) > 2:
            return False
        if word in no_stdin_code_flags or not word.startswith("-"):
            return False
        if word in value_options and words[index + 1 : index + 2] and words[index + 1] in STDIN_PROGRAM_FILES:
            return True
        index += 2 if word in value_options else 1

    has_stdin_code = any(operator in STDIN_CODE_REDIRECTIONS for operator, _target in redirections)
    return piped or has_stdin_code


def reads_heredoc_as_data(words, redirections):
    # cat or tee that writes a file, or a script run (`runs_script_file`): stdin is text it stores or reads.
    words = command_after_wrappers(words)
    if not words:
        return False

    words = launcher_as_interpreter(words)
    program = os.path.basename(words[0])
    if program in {"cat", "tee"}:
        writes_file = any(command_words.redirection_writes_file(operator, target) for operator, target in redirections)
        tee_file = program == "tee" and bool(command_words.tee_file_operands(words[1:]))
        return writes_file or tee_file
    is_interpreter = INTERPRETER.fullmatch(program)
    if is_interpreter and reads_code_from_stdin(words, redirections, False):
        return False
    return runs_script_file(words)


def names_command_value_flag(word):
    """True when the word is a flag of COMMAND_VALUE_FLAGS, alone or with its value attached by `=`."""
    flag = word.split("=", 1)[0]
    return flag in COMMAND_VALUE_FLAGS


def runs_script_file(words):
    """True when the simple command runs a script file, so its arguments and stdin are data for that script: an
    interpreter given a script file after value-taking options only, or a first word that is a path to a program in
    the installed toolkit's scripts folder, the toolkit this module is loaded from, or a skill's scripts folder (see
    trusted_script_path), when no later word names a program of NOT_SCRIPT_PROGRAMS or an interpreter (`mise exec --
    bash` runs that shell), and no later word is a flag of COMMAND_VALUE_FLAGS (names_command_value_flag: the value
    may run as a command). An interpreter
    that reads its code from stdin is no script run: reads_heredoc_as_data checks that before it calls this. A trusted
    program's argv and stdin are trusted as data, except a launcher of INTERPRETER_LAUNCHER_SCRIPTS, which is read as
    the interpreter it runs (see launcher_as_interpreter). Any other wrapper in those folders that runs its argument
    as code is not detected."""
    words = command_after_wrappers(words)
    if not words:
        return False

    words = launcher_as_interpreter(words)
    passes_command_value = any(names_command_value_flag(word) for word in words[1:])
    if passes_command_value:
        return False

    program = os.path.basename(words[0])
    names_a_code_runner = any(is_code_running_program(word) for word in words[1:])
    if INTERPRETER.fullmatch(program):
        return given_script_file_after_value_options(words) and not names_a_code_runner
    if "/" not in words[0]:
        return False
    return trusted_script_path(words[0]) and not names_a_code_runner


def is_code_running_program(word):
    """True when the word names a program of NOT_SCRIPT_PROGRAMS or an interpreter (INTERPRETER)."""
    program = os.path.basename(word)
    return program in NOT_SCRIPT_PROGRAMS or bool(INTERPRETER.fullmatch(program))


def launcher_as_interpreter(words):
    """The words with a trusted toolkit launcher of INTERPRETER_LAUNCHER_SCRIPTS replaced by the interpreter it runs,
    so the interpreter rules apply: a script file after options is a script run, inline code or stdin is not. Any
    other words are returned as they are."""
    if not words or os.path.basename(words[0]) not in INTERPRETER_LAUNCHER_SCRIPTS:
        return words
    if not trusted_script_path(words[0]):
        return words
    return [INTERPRETER_LAUNCHER_SCRIPTS[os.path.basename(words[0])], *words[1:]]


def trusted_script_path(word):
    """True when the real path of the absolute path-form word (the home mark expanded, links and `..` resolved) lies
    in the scripts folder of the installed toolkit or of the toolkit this module is loaded from, or in
    `skills/<skill>/scripts/` beside either, all read by real path. A
    word with `$` or a backtick, a relative word, and a path elsewhere (the work tree, a plugin, a downloaded tool, a
    bin folder) are not trusted: they may run their arguments as code."""
    if "$" in word or "`" in word:
        return False
    expanded = os.path.expanduser(word)
    if not os.path.isabs(expanded):
        return False

    resolved = os.path.realpath(expanded)
    for toolkit_dir in toolkit_dirs():
        scripts_dir = os.path.realpath(os.path.join(toolkit_dir, "scripts")) + os.sep
        if resolved.startswith(scripts_dir):
            return True
        skills_dir = os.path.realpath(os.path.join(toolkit_dir, "skills")) + os.sep
        if in_skill_scripts(resolved, skills_dir):
            return True
    return False


def toolkit_dirs():
    """The toolkit folders whose scripts are trusted: the installed one under the home folder and the one this module
    sits in. The second root keeps a script path trusted when stow links each skill on its own, so the real path of
    a skill script no longer lies under the real path of the installed skills folder."""
    toolkit_dir = os.path.join(os.path.expanduser("~"), ".claude")
    own_dir = str(pathlib.Path(__file__).resolve().parents[2])
    return [toolkit_dir, own_dir]


def in_skill_scripts(resolved, skills_dir):
    """True when the resolved path lies in `<skills_dir><skill>/scripts/` (skills_dir ends with a separator)."""
    if not resolved.startswith(skills_dir):
        return False

    below_skills = resolved[len(skills_dir) :].split(os.sep)
    return len(below_skills) > 2 and below_skills[1] == "scripts"


def given_script_file_after_value_options(words):
    # True when the interpreter's options are all value-taking ones and a script file follows them. Any other option
    # (-i, -d, -m, --interactive) may read stdin as code, so the body stays readable. An inline-code option takes
    # code as its value (`php -r 'system(...)' x`): the word after it is no script file, even when the family also
    # lists the option as value-taking.
    family = interpreter_family(words[0])
    rules = INTERPRETER_FAMILIES[family]
    value_options = rules["value_options"]
    index = 1
    while index < len(words):
        word = words[index]
        if not word.startswith("-"):
            return True
        if is_inline_code_option(word, rules):
            return False
        if word not in value_options:
            return False
        index += 2
    return False


def command_call_statements(parsed, name):
    """(statement, index) for each statement of the ParsedCommand whose command word, once its wrapper words are
    dropped, names `name` by its basename. `index` is where that word sits in `statement.words`."""
    for statement in parsed.statements:
        words = list(statement.words)
        called = command_after_wrappers(words)
        if not called or not command_words.word_names_command(called[0], name):
            continue
        yield statement, len(words) - len(called)


def command_call_arguments(command, name):
    """One list per simple command of `command` whose command word (wrappers peeled) is `name` by its basename: the
    words after it. `grep tee f` and `echo tee f` give nothing for `tee`. Text that cannot be read gives []."""
    parsed = bash_ast.read_command(command)
    return [list(statement.words[index + 1 :]) for statement, index in command_call_statements(parsed, name)]


def script_call_arguments(command, script_name):
    """One list per simple command of `command` that runs the script `script_name` (a word whose basename is it, in
    any position): the words after that word. An empty list when the script is called with no arguments. Text that
    cannot be read gives []."""
    parsed = bash_ast.read_command(command)
    calls = []
    for statement in parsed.statements:
        for index, word in enumerate(statement.words):
            if command_words.word_names_command(word, script_name):
                calls.append(list(statement.words[index + 1 :]))
                break
    return calls


def command_word_index(statement, name):
    """The index in `statement.words` of the command word, once the wrapper words are peeled, when it names `name` by
    its basename; None when the statement runs another command. A `name` among the arguments of another command
    (`grep tee *.py`) is no match."""
    words = list(statement.words)
    called = command_after_wrappers(words, peel_containers=False)
    if not called or not command_words.word_names_command(called[0], name):
        return None
    return len(words) - len(called)


class PlacedStatement(NamedTuple):
    """A statement that is no `cd`, `pushd` or `popd`, its words after the wrappers, and the folder the shell is in
    as it runs (None when unknown)."""

    statement: bash_ast.Statement
    words: list
    directory: str | None


def _warn_pattern(commands):
    # Regex matching any name in `commands` as a command word, allowing a path prefix such as `/bin/rm`.
    escaped = "|".join(re.escape(name) for name in commands)
    return re.compile(rf"(?<![^\s;&|(/])(?:{escaped})(?![^\s;&|)])")


def _report_unread(parsed, on_unread, warn_commands):
    if on_unread is not None:
        on_unread(parsed.unreadable_reason)
        return
    if warn_commands is not None:
        names_a_command = bool(warn_commands) and _warn_pattern(warn_commands).search(parsed.text)
        if not names_a_command:
            return
    sys.stderr.write(f"launched_command: command not read ({parsed.unreadable_reason}): {parsed.text!r}\n")


def placed_statements(parsed, start_dir, peel_containers=True, on_unread=None, warn_commands=None):
    """Each statement of the ParsedCommand that is not a `cd`, `pushd` or `popd`, as a PlacedStatement: its words
    after the wrappers and `directory`, where the shell stands when it runs (`start_dir` moved by the earlier moves;
    a move inside a subshell, command substitution or process substitution ends where that compound closes).
    Text that cannot be read yields nothing and calls `on_unread(reason)` once; without `on_unread`, one line goes
    to stderr, only when `warn_commands` is unset or the text names one of those commands."""
    if not parsed.readable:
        _report_unread(parsed, on_unread, warn_commands)
        return
    shell = command_words.ShellDirectory(start_dir)
    saved_by_compound = {}
    for scoped in command_words.statements_with_scopes(parsed):
        for number in scoped.entered:
            saved_by_compound[number] = shell.saved()
        words = command_after_wrappers(list(scoped.statement.all_words), peel_containers)
        if words and words[0] in command_words.DIRECTORY_MOVE_WORDS:
            shell.apply(words)
        elif words:
            yield PlacedStatement(scoped.statement, words, shell.current)
        for number in scoped.left:
            shell.restore(saved_by_compound.pop(number))
