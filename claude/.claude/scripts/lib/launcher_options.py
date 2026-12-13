"""Launcher option tables and command extraction (xargs, watch, flock, parallel, find) for launched_command.py."""

import os
import posixpath
from typing import NamedTuple

import command_words

EXEC_WORDS = ("-exec", "-execdir")
ARGUMENT_SOURCE_WORDS = (":::", ":::+", "::::", "::::+")
SHELL_TEXT_FLOCK_OPTIONS = ("-c", "--command")
# Programs that run the command named after their own words (`find -exec` is read apart: runs_through_launcher).
LAUNCHER_PROGRAMS = ("xargs", "parallel", "watch", "flock")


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
