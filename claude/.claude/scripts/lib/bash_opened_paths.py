"""bash_opened_paths.py: the files that the reader steps of a Bash command open (`cat`, `head`, `tail`, `sed`, `less`,
`bat`, `nl`). Reads no transcript. Needs `shell_command`, `shell_command_words`, `shell_expansion`,
`shell_statements` and `shell_steps`."""
import os

import shell_command
import shell_command_words
import shell_expansion
import shell_statements
import shell_steps

IN_PLACE = "in place"
SCRIPT_INLINE = "script in the word"
SCRIPT_NEXT = "script in the next word"
# The options of each reader that take the next word as their value. `sed` options are read by `_sed_effect`.
VALUE_OPTIONS = {
    "cat": (), "head": ("-n", "-c", "--lines", "--bytes"), "tail": ("-n", "-c", "--lines", "--bytes"),
    "sed": (), "less": ("-p", "-b", "-h", "-j", "-t", "-x", "-y", "-z"),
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
    sed_effects = [_sed_effect(word) for word in _option_words(words)] if name == "sed" else []
    has_script_option = any(effect in (SCRIPT_INLINE, SCRIPT_NEXT) for effect in sed_effects)
    skip_script = name == "sed" and not has_script_option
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
            if name == "sed":
                effect = _sed_effect(word)
                if effect == IN_PLACE:
                    return []
                skip_next = effect == SCRIPT_NEXT
                continue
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
    options = []
    for word in words:
        if word == "--":
            break
        if word.startswith("-") and word != "-":
            options.append(word)
    return options


def _sed_effect(word):
    """What a sed option word does: IN_PLACE, a script given in the word or in the next word, or None."""
    if word.startswith("--"):
        if word == "--in-place" or word.startswith("--in-place="):
            return IN_PLACE
        if word.startswith(("--expression=", "--file=")):
            return SCRIPT_INLINE
        if word in ("--expression", "--file"):
            return SCRIPT_NEXT
        return None
    for position, letter in enumerate(word[1:], 1):
        if letter == "i":
            return IN_PLACE
        if letter in "ef":
            return SCRIPT_INLINE if position + 1 < len(word) else SCRIPT_NEXT
    return None
