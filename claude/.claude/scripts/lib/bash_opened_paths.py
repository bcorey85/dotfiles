"""bash_opened_paths.py: the files that the reader steps of a Bash command open (`cat`, `head`, `tail`, `sed`, `less`,
`bat`, `nl`). Reads no transcript. Needs `bash_ast`, `command_file_writes`, `command_words` and `launched_command`."""

import os

import bash_ast
import command_file_writes
import command_words
import launched_command

# The options of each reader that take the next word as their value.
VALUE_OPTIONS = {
    "cat": (),
    "head": ("-n", "-c", "--lines", "--bytes"),
    "tail": ("-n", "-c", "--lines", "--bytes"),
    "sed": command_file_writes.SED_VALUE_OPTIONS,
    "less": ("-p", "-b", "-h", "-j", "-t", "-x", "-y", "-z"),
    "bat": ("-l", "--language", "-r", "--line-range", "--theme", "--style", "-H", "--highlight-line"),
    "nl": ("-b", "-d", "-f", "-h", "-i", "-l", "-n", "-s", "-v", "-w"),
}
BASH_READERS = tuple(VALUE_OPTIONS)


def bash_opened_paths(command, cwd, on_unread=None):
    """The files the `BASH_READERS` steps of a Bash command open. Every operand counts, with no look at the disk,
    except an option, an option value, a sed script, and a word the shell expands (a glob, `$VAR`, `$(...)`, a leading
    `~`), which names no file. A relative path joins the folder its step runs in; one whose folder is unknown is
    skipped. Text that cannot be read opens nothing: `on_unread` gets the reason once; with none given, one line goes
    to stderr."""
    parsed = bash_ast.read_command(command)
    opened = []
    for placed in launched_command.placed_statements(parsed, cwd, on_unread=on_unread):
        for name in BASH_READERS:
            index = launched_command.command_word_index(placed.statement, name)
            if index is not None:
                opened.extend(_reader_operands(name, placed.statement, index + 1, placed.directory))
    return opened


def _reader_operands(name, statement, first, directory):
    words = list(statement.words[first:])
    nodes = statement.word_nodes[first:]
    value_options = VALUE_OPTIONS[name]
    value_letters = command_words.one_letter_options(value_options)
    option_words = command_words.option_words(words)
    if name == "sed" and any(command_file_writes.sed_is_in_place(word) for word in option_words):
        return []
    skip_script = name == "sed" and not any(command_file_writes.sed_gives_script(word) for word in option_words)

    def takes_next(word):
        return word in value_options or command_words.value_letter_ends_cluster(word, value_letters)

    positions = command_words.operand_positions(words, takes_next)
    if skip_script:
        positions = positions[1:]
    operands = []
    for position in positions:
        node, word = nodes[position], words[position]
        expands = command_words.unquoted_expanding_word(node) or command_words.has_substitution_or_tilde(node)
        if word == "-" or expands:
            continue
        if not os.path.isabs(word):
            if directory is None:
                continue
            word = os.path.join(directory, word)
        operands.append(os.path.normpath(word))
    return operands
