"""Shell option tables, interpreter classifiers, and piped-command reader for lib/shell_command.py."""

import re
import shlex

from code_text import SP
from command_words import FILE_DESCRIPTOR_TARGET, redirection_writes_file
from launched_command import (
    ARGUMENT_RUNNER_PROGRAMS,
    CODE_RUNNERS,
    COMPOSE_PROGRAMS,
    CONTAINER_PROGRAMS,
    DOCKER_VALUE_OPTIONS,
    GROUP_WORDS,
    INTERPRETER,
    INTERPRETER_FAMILIES,
    LAUNCHER_PROGRAMS,
    MANAGE_SCRIPT,
    RUNNER_WRAPPERS,
    SHELL_INTERPRETERS,
    SHELL_VALUE_OPTIONS,
    STDIN_CODE_REDIRECTIONS,
    STDIN_PROGRAM_FILES,
    WRAPPER_VALUE_OPTIONS,
    WRAPPERS_WITH_A_LEADING_VALUE,
    attached_inline_code,
    code_letter_position,
    interpreter_family,
    is_inline_code_option,
    runs_through_launcher,
)
from shell_quoting import unquoted_matches

# `>|` and `>&|` (clobber redirection) are not a pipe. `|&` (pipe both streams), `>&`, `&>` and `&&` are not a lone `&`;
# a lone `&` sends the step before it to the background. `<&` (duplicate an input descriptor) is no lone `&` either.
# The group does not capture, so a pattern built on this one keeps its own groups.
OPERATOR = re.compile(r"(?:\|\||&&|(?<!>)(?<!>&)\|(?!&)|(?<![<>&|])&(?![&>])|;|\n)")
# The operators after which a newline continues the list: the next line is the right side of the operator.
LINE_CONTINUING_OPERATORS = ("&&", "||", "|")
SEPARATOR_CHARS = set("();|&\n")
REDIRECT_CHARS = set("<>&")
# shlex drops the quotes and escapes, so a quoted or escaped operator character would read as a real operator.
HIDDEN_OPERATOR = re.compile(r"""\\[();|&<>\n]|(["'])\s*[();|&<>\n][\s();|&<>]*\1""")
# `5 >f` redirects stdout and leaves 5 as an argument, but dropping a redirect's file descriptor would take the 5.
SPACED_REDIRECT_NUMBER = re.compile(r"(?<!\S)\d+[ \t]+[<>]")
# A word that starts a redirect: `>f`, `<f`, `2>f`, `&>f`.
REDIRECT_WORD = re.compile(r"(?:\d+|&)?[<>]")
# Where a redirect target word ends, and the `>` operators that open one: the one copy of both.
WORD_END_CHARACTERS = SP + "|&;<>()"
_REDIRECT_BASE = r">>?&?"
REDIRECT_OPERATOR = _REDIRECT_BASE + "[|!]?"
ADJACENT_BANG_CLOBBER = re.compile(_REDIRECT_BASE + "!")
# The lexer reads `>|`, `>>|`, `&>|`, `>&|` and `>>&|` as one operator token.
CLOBBER_TOKEN = re.compile(r"(?:&?>>?|>>?&)\|")
# A bare redirect word (`>`, `2>`, `&>>`) takes the next word as its target; `2>&1` and `>out` carry theirs.
BARE_REDIRECT_WORD = re.compile(r"^(\d*(?:[<>]{1,2}|>>?[|!])&?|\d*>>?&[|!]|&>{1,2}[|!]?)$")
def is_redirect_word(word):
    """True when the word starts with a redirect operator; one that starts with a quote or backslash never does."""
    return bool(REDIRECT_WORD.match(word))


def redirect_takes_next_word(word):
    """True when the redirect word has no target of its own, so the next word is its target."""
    return bool(BARE_REDIRECT_WORD.match(word))


def kept_outside_redirections(word_shapes):
    """The words of (word, shape) pairs with each redirection dropped: a word whose shape is a redirect, and the next
    word when the redirect has no target of its own (`>` `main`). The shape is what the redirect is read from."""
    kept = []
    skip_target = False
    for word, shape in word_shapes:
        if skip_target:
            skip_target = False
            continue
        if is_redirect_word(shape):
            skip_target = redirect_takes_next_word(shape)
            continue
        kept.append(word)
    return kept


def without_redirection_words(words, blanked_words):
    """The words with each redirection dropped. `blanked_words` are the same words with each quoted string blanked; a
    redirect is read from them, so a quoted `'>'` stays a plain word."""
    return kept_outside_redirections(zip(words, blanked_words, strict=True))


def split_simple_commands(command):
    """The words of each simple command in a shell command, with the quotes and escapes resolved (see
    parse_simple_commands). A command that is only a redirection is left out."""
    return [words for words, _redirections in parse_simple_commands(command) if words]


def parse_simple_commands(command):
    """Split a shell command into its simple commands, each a pair (words, redirections). Words have the quotes and
    escapes resolved; a redirection is (operator, target), with a target of "" when none follows. Operators, `(`,
    `)` and an unquoted newline end a command (an empty one is left out); a redirection's file descriptor number is
    not a word; a comment is not a comment, its words stay. Raises ValueError for text this reading cannot trust: an
    unclosed quote, a quoted or escaped operator character, a number then a space then a redirection (`5 >f`), or a
    run of operator characters it cannot sort (`<|`). `>|` and the adjacent `>!` are output redirections."""
    return [(words, redirections) for words, redirections, _piped in parse_piped_commands(command)]


def parse_piped_commands(command):
    """Like parse_simple_commands, but each command is a triple (words, redirections, piped): piped is True when
    the command reads from a pipe, that is, a `|` or `|&` comes right before it. Raises ValueError as
    parse_simple_commands does."""
    return _read_commands(command, posix=True)


def parse_raw_simple_commands(command):
    """The raw words of each simple command in a shell command, split where parse_simple_commands splits, with the
    quotes still in place and each redirection left out. Raises ValueError as parse_simple_commands does. A word that
    glues a quoted part to more text (`a"b c"d`), or holds a backslash-escaped blank (`a\\ b`), is cut differently
    than parse_simple_commands cuts it, so a caller pairs a raw command with a parsed one by comparing their words,
    and has a fallback for no match."""
    return [words for words, _redirections, _piped in _read_commands(command, posix=False) if words]


def _read_commands(command, posix):
    if HIDDEN_OPERATOR.search(command):
        raise ValueError("operator character inside quotes or after a backslash")
    if SPACED_REDIRECT_NUMBER.search(command):
        raise ValueError("a number, a space and a redirection")

    lexer = shlex.shlex(with_bang_clobber_as_pipe(command), posix=posix, punctuation_chars="();<>|&\n")
    lexer.whitespace = " \t\r"
    lexer.whitespace_split = True
    lexer.commenters = ""
    reader = _PipedCommandReader()
    for token in lexer:
        reader.read(token)
    return reader.finish()


def with_bang_clobber_as_pipe(command):
    """The command with the `!` of each unquoted adjacent clobber operator (`>!`, `>>!`, `>&!`, `>>&!`) written as
    `|`, so the lexer reads one operator. `> !name` is a `>` and a file named `!name`, and is left as it is."""
    characters = list(command)
    for found in unquoted_matches(ADJACENT_BANG_CLOBBER, command):
        characters[found.end() - 1] = "|"
    return "".join(characters)


class _PipedCommandReader:
    """The commands read so far from the tokens of parse_piped_commands, and the command being read."""

    def __init__(self):
        self.commands = []
        self.piped = False
        self.next_piped = False
        self.words = []
        self.redirections = []
        self.pending_operator = None

    def read(self, token):
        characters = set(token)
        if token and characters <= SEPARATOR_CHARS:
            self._end_command(token)
        elif token and (characters <= REDIRECT_CHARS or CLOBBER_TOKEN.fullmatch(token)):
            self._start_redirection(token)
        elif token and characters <= SEPARATOR_CHARS | REDIRECT_CHARS:
            raise ValueError("unsorted operator characters: " + token)
        elif self.pending_operator is not None:
            self.redirections.append((self.pending_operator, token))
            self.pending_operator = None
        else:
            self.words.append(token)

    def finish(self):
        self._close_pending_operator()
        self._save_command()
        return self.commands

    def _close_pending_operator(self):
        if self.pending_operator is not None:
            self.redirections.append((self.pending_operator, ""))
        self.pending_operator = None

    def _save_command(self):
        if self.words or self.redirections:
            self.commands.append((self.words, self.redirections, self.piped))

    def _end_command(self, separator):
        self._close_pending_operator()
        if self.words or self.redirections:
            self._save_command()
            self.next_piped = False
        if separator.replace("\n", "").replace("(", "") in ("|", "|&"):
            self.next_piped = True
        self.piped = self.next_piped
        self.words = []
        self.redirections = []

    def _start_redirection(self, operator):
        self._close_pending_operator()
        if self.words and self.words[-1].isdigit():
            self.words.pop()
        self.pending_operator = operator


__all__ = [
    "ARGUMENT_RUNNER_PROGRAMS",
    "CODE_RUNNERS",
    "COMPOSE_PROGRAMS",
    "CONTAINER_PROGRAMS",
    "DOCKER_VALUE_OPTIONS",
    "FILE_DESCRIPTOR_TARGET",
    "GROUP_WORDS",
    "INTERPRETER",
    "INTERPRETER_FAMILIES",
    "LAUNCHER_PROGRAMS",
    "MANAGE_SCRIPT",
    "RUNNER_WRAPPERS",
    "SHELL_INTERPRETERS",
    "SHELL_VALUE_OPTIONS",
    "STDIN_CODE_REDIRECTIONS",
    "STDIN_PROGRAM_FILES",
    "WRAPPERS_WITH_A_LEADING_VALUE",
    "WRAPPER_VALUE_OPTIONS",
    "attached_inline_code",
    "code_letter_position",
    "interpreter_family",
    "is_inline_code_option",
    "redirection_writes_file",
    "runs_through_launcher",
]


