"""launched_command.py: the command a launcher runs (xargs, watch, flock, parallel, find -exec), read past the
launcher's own options. Owner of the launcher option table.

Known limits: an abbreviated long option (`--max-a 1`) reads as a flag, an option missing from a parallel table reads
as a flag, a parallel `--arg-sep` word does not end the command, `parallel ::: 'cmd'` names no command here, and
`find -ok` and `-okdir` are not read. shell_command.step_words leaves every redirect in the words when the command
holds a number before a spaced redirect (`5 > f`) or a quoted operator character (`-d ';'`). A redirect before the
launched command then hides it behind xargs, flock, or watch and parallel told to exec, so land_lane_calls allows
`xargs -n 1 < list X`, `flock 9 < l X` and `xargs -d ';' < list X`; plain watch and parallel still find it in their
joined text. `timeout 5 < l X` is no launcher call, reaches no entry here and is allowed.
A process substitution that holds a blank (`xargs -a <(printf a) X`) splits into words, so its tail reads as the
launched command; `ssh host X` as separate words is not read. step_words cuts an unquoted `$(...)` or `$((...))`
in an option value into steps of its own, so `xargs -P$(nproc) -n 1 X` and `flock -w $((1+1)) /tmp/l X` are allowed;
the quoted form is read.
A launcher nested in another launcher, or in text a launcher runs, is judged as the bare form is. So one whose
first non-option word is land_lane.py, such as an argument file or lock file (`flock /tmp/l xargs -a land_lane.py cat`),
is blocked."""
import posixpath
from typing import NamedTuple

import shell_command

EXEC_WORDS = ("-exec", "-execdir")
ARGUMENT_SOURCE_WORDS = (":::", ":::+", "::::", "::::+")
SHELL_TEXT_FLOCK_OPTIONS = ("-c", "--command")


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
        value_options=option_set("-a -d -E -I -L -n -P -s -J -R -S --arg-file --delimiter --max-args --max-procs "
                                 "--max-chars --process-slot-var"),
        attached_value_letters=frozenset("eil"),
        takes_leading_word=False, runs_joined_text=False, exec_options=frozenset(), ends_at_argument_source=False),
    "watch": LauncherOptions(
        value_options=option_set("-n -q -s --interval --equexit --shotsdir"),
        attached_value_letters=frozenset("d"),
        takes_leading_word=False, runs_joined_text=True, exec_options=frozenset(("-x", "--exec")),
        ends_at_argument_source=False),
    "flock": LauncherOptions(
        value_options=option_set("-w -E --timeout --wait --conflict-exit-code --start --length"),
        attached_value_letters=frozenset(),
        takes_leading_word=True, runs_joined_text=False, exec_options=frozenset(), ends_at_argument_source=False),
    "parallel": LauncherOptions(
        value_options=option_set(
            "-j -P -N -n -L -I -a -S -d -C -E -s -U --jobs --max-procs --max-replace-args --max-args --arg-file "
            "--sshlogin --sshloginfile --delimiter --colsep --max-chars --delay --timeout --joblog --results "
            "--workdir --wd --tmpdir --load --memfree --retries --halt --tagstring --block --nice --env --header "
            "--recstart --recend"),
        attached_value_letters=frozenset("eil"),
        takes_leading_word=False, runs_joined_text=True, exec_options=frozenset(("-q", "--quote")),
        ends_at_argument_source=True),
}


def value_taking_letters(value_options, attached_value_letters):
    """The letters that take a value: the required ones and the attached-only ones."""
    return shell_command.one_letter_options(value_options) | attached_value_letters


def option_takes_next_word(word, value_options, attached_value_letters):
    """True for an exact match in value_options. A short cluster takes the next word only when its first
    value-taking letter (required or attached-only) is its last letter and is a required one."""
    if word in value_options:
        return True
    required_letters = shell_command.one_letter_options(value_options)
    value_letters = value_taking_letters(value_options, attached_value_letters)
    if not shell_command.value_letter_ends_cluster(word, value_letters):
        return False
    return word[-1] in required_letters


def cluster_flags(word, value_letters):
    """The flags of a short cluster before its first value letter, each as `-x`."""
    letters = shell_command.flags_before_value(word, value_letters)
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
        if shell_command.is_short_cluster(word):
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
            commands.append(LaunchedCommand(program[index + 1:], None))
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


def launched_commands(program):
    """The commands the launcher program runs; empty when the program is no launcher."""
    if not shell_command.runs_through_launcher(program):
        return []
    name = posixpath.basename(program[0])
    if name == "find":
        return find_commands(program)
    options = LAUNCHER_OPTIONS[name]
    launcher_read = read_launcher_options(program, options)
    words = program[launcher_read.start:]
    if options.takes_leading_word:
        return [flock_command(words, program)]
    if options.ends_at_argument_source:
        words = words_before_argument_source(words)
    if options.runs_joined_text and not launcher_read.flags & options.exec_options:
        return [LaunchedCommand(words, " ".join(words))]
    return [LaunchedCommand(words, None)]
