"""bash_opened_paths.py: the files that the reader steps of a Bash command open (`cat`, `head`, `tail`, `sed`, `less`,
`bat`, `nl`). Reads no transcript. Needs `shell_command`, `shell_command_words`, `shell_expansion`,
`shell_statements` and `shell_steps`."""
import os

import shell_command
import shell_command_words
import shell_expansion
import shell_statements
import shell_steps

# The options of each reader that take the next word as their value.
VALUE_OPTIONS = {
    "cat": (), "head": ("-n", "-c", "--lines", "--bytes"), "tail": ("-n", "-c", "--lines", "--bytes"),
    "sed": ("-e", "-f", "--expression", "--file"), "less": ("-p", "-b", "-h", "-j", "-t", "-x", "-y", "-z"),
    "bat": ("-l", "--language", "-r", "--line-range", "--theme", "--style", "-H", "--highlight-line"),
    "nl": ("-b", "-d", "-f", "-h", "-i", "-l", "-n", "-s", "-v", "-w"),
}
BASH_READERS = tuple(VALUE_OPTIONS)


def bash_opened_paths(command, cwd, on_unread=None):
    """The files the `BASH_READERS` steps of a Bash command open. Every operand counts, with no look at the disk,
    except an option, an option value, a sed script, and a word the shell expands (a glob, `$VAR`, `$(...)`, a leading
    `~`), which names no file. A relative path joins the folder its step runs in; one whose folder is unknown is
    skipped. `on_unread` gets each step the shell reader could not read and each reader step whose raw words could
    not be read; with none given, such a step is reported on stderr. A step that is no reader is never reported by the
    raw reader."""
    code = shell_statements.shell_code(command)
    opened = []
    for placed in shell_steps.placed_commands(code, cwd, skip_unread=True, on_unread=on_unread):
        if not any(shell_command_words.command_word_index(placed.words, name) is not None for name in BASH_READERS):
            continue
        raw_words = shell_command_words.placed_raw_words(placed, on_unread)
        for name in BASH_READERS:
            index = shell_command_words.command_word_index(raw_words, name)
            if index is not None:
                opened.extend(_reader_operands(name, raw_words[index + 1:], placed.directory))
    return opened


def _reader_operands(name, raw_operands, directory):
    words = [shell_command_words.unquoted_word(raw) for raw in raw_operands]
    value_options = VALUE_OPTIONS[name]
    value_letters = shell_command.one_letter_options(value_options)
    skip_script = name == "sed" and not any(_gives_script(word, value_options) for word in _option_words(words))
    operands = []
    skip_next = False
    options_end = False
    for raw, word in zip(raw_operands, words, strict=True):
        if skip_next:
            skip_next = False
            continue
        if not options_end and word == "--":
            options_end = True
            continue
        if not options_end and word.startswith("-") and word != "-":
            if name == "sed" and _is_in_place(word, value_letters):
                return []
            skip_next = word in value_options or shell_command.value_letter_ends_cluster(word, value_letters)
            continue
        if skip_script:
            skip_script = False
            continue
        expands = (shell_expansion.unquoted_expanding_word(raw) or shell_expansion.has_substitution_or_tilde(raw))
        if word == "-" or expands:
            continue
        if not os.path.isabs(word):
            if directory is None:
                continue
            word = os.path.join(directory, word)
        operands.append(os.path.normpath(word))
    return operands


def _option_words(words):
    """The words before a `--` that start with `-`, a lone `-` left out."""
    before_separator = shell_command.options_before_separator(words)
    return [word for word in before_separator if word.startswith("-") and word != "-"]


def _is_in_place(word, value_letters):
    """True for a sed option that edits in place: `--in-place[=SUFFIX]`, or `i` in a short cluster before any letter
    that takes a value."""
    if word.startswith("--"):
        return word.partition("=")[0] == "--in-place"
    return "i" in shell_command.flags_before_value(word, value_letters)


def _gives_script(word, value_options):
    """True for a sed option that gives the script: `--expression` or `--file` (with or without `=`), or a short
    cluster that holds `e` or `f`."""
    if word.startswith("--"):
        return word.partition("=")[0] in value_options
    return shell_command.first_value_letter(word, value_options) is not None
