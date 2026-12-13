"""command_words.py: what a command's words mean, with no parsing of command text: option shapes, cd targets and path
words, pipefail settings, `redirection_writes_file`, shell quoting for output, and what the shell expands in a word
node (`has_substitution_or_tilde`, `unquoted_expanding_word`, `expand_braces`). Owner of each: import it, never add a
second copy. Imports the standard library and bash_ast only."""

import itertools
import os
import re
import shlex
from typing import NamedTuple

import bash_ast

_QUOTE_CHARACTERS = re.compile(r"[\"'\\]")
_UNSAFE_IN_DOUBLE_QUOTES = re.compile(r"[\"$`\\!\n]")
# The target of `>&1`, `2>&1` or `>&-` copies or closes a file descriptor; any other `>&` target is a file.
FILE_DESCRIPTOR_TARGET = re.compile(r"\d+-?|-")
# The words that change the shell's working directory; every gate follows or flags the same set.
CD_WORD = "cd"
DIRECTORY_MOVE_WORDS = (CD_WORD, "pushd", "popd")
CD_OPTION = re.compile(r"-[LPe@]+|--")
# A folder word the shell expands or looks up: a parameter, a substitution, a glob or brace, or `~user`.
UNREAD_FOLDER = re.compile(r"[$`*?\[{]|^~[^/]")
# A directory-stack index (`pushd +1`, `cd -1`), not a folder name.
STACK_INDEX = re.compile(r"[+-]\d+")
# A flag word that ends in `o`: `-o`, `+o`, `-eo`, `-euo`. The next word names the option.
OPTION_FLAG = re.compile(r"[-+][A-Za-z]*o$")
PIPEFAIL_NAME = "pipefail"
SETTERS_BY_OPTION_WORDS = ("set", "emulate")
# The compounds whose end puts the shell's folder and options back as they were when it began.
SCOPED_COMPOUND_KINDS = frozenset({"subshell"}) | bash_ast.SUBSTITUTION_KINDS


def shell_word(text):
    """The text as one shell word a person can paste: in double quotes, or in shell quoting from `shlex.quote`
    when the text holds a character that double quotes would expand or end on."""
    text = str(text)
    if not _UNSAFE_IN_DOUBLE_QUOTES.search(text):
        return f'"{text}"'
    return shlex.quote(text)


def without_quote_characters(text):
    """The text with every quote and backslash dropped, as the shell drops them from `t""ee` or `git 'commit'` before
    the program runs."""
    return _QUOTE_CHARACTERS.sub("", text)


def word_set(text):
    """The whitespace-separated words in `text`, as a set."""
    return set(text.split())


def word_names_command(word, name):
    """Whether the word, quotes removed, is the command `name` by its basename (`tee`, `/usr/bin/tee`)."""
    return os.path.basename(word) == name


# A `$NAME` or `${NAME}` reference in a word.
VARIABLE_REFERENCE = re.compile(r"\$(?:\{(?P<braced>\w+)\}|(?P<bare>\w+))")


def expand_assigned(word, assigned):
    """The word with each `$NAME` or `${NAME}` that `assigned` holds replaced by its value, the values' own references
    expanded once; a reference `assigned` lacks stays as it is."""

    def value_of(reference, values):
        name = reference["braced"] or reference["bare"]
        return values.get(name, reference.group(0))

    expanded_values = {
        name: VARIABLE_REFERENCE.sub(lambda found: value_of(found, assigned), value) for name, value in assigned.items()
    }
    return VARIABLE_REFERENCE.sub(lambda found: value_of(found, expanded_values), word)


def variable_assignments(command):
    """{name: value} for each outer statement of `command` that is a bare `NAME=value` assignment, a later one
    replacing an earlier one. A `$(...)` or backtick span in a value reads as `x`. Text that cannot be read gives {}."""
    parsed = bash_ast.read_command(command)
    assigned = {}
    for statement in parsed.statements:
        if statement.kind != "assignment" or statement.compound:
            continue
        for assignment in statement.assignments:
            value = ""
            if assignment.value_node is not None:
                value = bash_ast.unquote_word(assignment.value_node, substitution_as="x")
            assigned[assignment.name] = value
    return assigned


def words_with_operators(text):
    """The words of each statement of `text`, `NAME=value` assignments first, the list or pipe operator that joins a
    statement to the one before it put in front of its words. None when the text cannot be read."""
    parsed = bash_ast.read_command(text)
    if not parsed.readable:
        return None
    words = []
    for statement in parsed.statements:
        if statement.operator and statement.operator != "\n":
            words.append(statement.operator)
        words.extend(statement.all_words)
    return words


def redirection_writes_file(operator, target):
    """True when a redirection can create or change a file: an output operator (`>`, `>>`, `&>`, `>&`, `<>`) whose
    target is not /dev/null and not a file-descriptor copy (`>&1`, `>&2`, `>&-`). An input redirection never does."""
    if ">" not in operator or target == "/dev/null":
        return False
    return not (operator.endswith("&") and FILE_DESCRIPTOR_TARGET.fullmatch(target))


def one_letter_options(value_options):
    # The letters of the one-letter options (`-C`) in value_options.
    return {option[1] for option in value_options if len(option) == 2 and option[0] == "-"}


def first_value_letter(word, value_options):
    # The first letter of a short cluster (`-vC`) that is a one-letter option of value_options; None for a word that
    # is no cluster or holds none.
    if not is_short_cluster(word):
        return None
    position = len(flags_before_value(word, one_letter_options(value_options)))
    if position == len(word) - 1:
        return None
    return word[1 + position]


def value_letter_ends_cluster(word, value_letters):
    # True when a short cluster's first value-taking letter is its last, so the value is the next word (`-iC /dir`).
    return is_short_cluster(word) and len(flags_before_value(word, value_letters)) == len(word) - 2


def skip_options(words, index, value_options, clusters_take_values=False):
    # The index of the first word from index on that is no option: an option that takes a value is skipped with it.
    # With clusters_take_values, a short cluster that ends in a value letter takes the next word too.
    while index < len(words) and words[index].startswith("-"):
        takes_next = words[index] in value_options
        if clusters_take_values and value_letter_ends_cluster(words[index], one_letter_options(value_options)):
            takes_next = True
        index += 2 if takes_next else 1
    return index


def option_values(options, name):
    """The value of each `name` option in a command_options pair list, in order, from `--name value` or
    `--name=value`. The pairs may come from any command's options, git's or another's."""
    for option, value in options:
        if option == name and value is not None:
            yield value
        elif option.startswith(name + "="):
            yield option.partition("=")[2]


def command_options(words, value_options):
    """The (option, value) pairs of a command's own options in its words after the command name, and the index of the
    first word after them; a flag's value is None. An option in `value_options` takes the next word as its value.
    A caller that must skip past short clusters such as `-iC dir`, and needs only the index after them,
    uses skip_options(..., clusters_take_values=True)."""
    options = []
    index = 1
    while index < len(words) and words[index].startswith("-"):
        option = words[index]
        takes_value = option in value_options and index + 1 < len(words)
        options.append((option, words[index + 1] if takes_value else None))
        index += 2 if takes_value else 1
    return options, index


def is_short_cluster(argument):
    """True for a bundle of short flags such as `-SW`; a bare `-` and a `--long` option are not."""
    return argument[:1] == "-" and argument[1:2] not in ("", "-")


def is_long_prefix(argument, option, shortest):
    """True when the argument is `option` or an abbreviation of it, at least as long as `shortest`, that git's option
    parser accepts."""
    return len(argument) >= len(shortest) and option.startswith(argument)


def flags_before_value(argument, value_letters):
    """The flag letters of a short cluster before the first letter that takes a value.

    `-sSTABLE` holds the value `STABLE` for `-s`, so its `S` is not the `-S` flag.
    """
    letters = argument[1:]
    for position, letter in enumerate(letters):
        if letter in value_letters:
            return letters[:position]
    return letters


def options_before_separator(arguments):
    """The arguments up to a bare `--`; what follows is a path, not an option."""
    if "--" in arguments:
        return arguments[: arguments.index("--")]
    return arguments


def option_words(arguments):
    """The option words among the arguments before a bare `--`."""
    return [word for word in options_before_separator(arguments) if word.startswith("-") and word != "-"]


def operand_positions(arguments, takes_next):
    """The positions of the arguments that are no option and no option's value. `takes_next(word)` says whether an
    option word takes the next one as its value; the first `--` ends the options."""
    positions = []
    skip_next = False
    options_done = False
    for position, word in enumerate(arguments):
        if skip_next:
            skip_next = False
            continue
        if not options_done and word == "--":
            options_done = True
            continue
        if not options_done and word.startswith("-") and word != "-":
            skip_next = takes_next(word)
            continue
        positions.append(position)
    return positions


def without_assignments(words):
    """The words with the leading NAME=value words dropped."""
    while words and "=" in words[0] and not words[0].startswith("-"):
        words = words[1:]
    return words


def without_flag_values(words, value_flags=(), takes_value=None):
    # The words with the value word after each of value_flags, or after each word takes_value accepts, dropped.
    # The flag itself stays.
    kept_words = []
    skip_value = False
    for word in words:
        if skip_value:
            skip_value = False
            continue
        skip_value = word in value_flags or (takes_value is not None and takes_value(word))
        kept_words.append(word)
    return kept_words


def contains_word_run(words, run):
    # True when the words hold the words of run next to each other, in order, anywhere in the list.
    return any(words[start : start + len(run)] == run for start in range(len(words) - len(run) + 1))


def tee_file_positions(operands):
    """The positions in the words after `tee` of the files it writes: the words that do not start with `-`, where
    the first `--` ends the options and is not a file."""
    positions = []
    options_done = False
    for position, word in enumerate(operands):
        if word == "--" and not options_done:
            options_done = True
        elif options_done or not word.startswith("-"):
            positions.append(position)
    return positions


def tee_file_operands(operands):
    """The words after `tee` that name the files it writes (see `tee_file_positions`)."""
    return [operands[position] for position in tee_file_positions(operands)]


def path_word(word):
    """The path a shell word names: a quote left at either end is dropped and a leading `~` or `~user` is replaced by
    that home directory. A `~user` that names no user stays as it is."""
    for quote in ('"', "'"):
        if word.endswith(quote):
            word = word[:-1]
        if word.startswith(quote):
            word = word[1:]
    return os.path.expanduser(word)


def path_word_is_absolute(raw):
    """True when the path a shell word names (see path_word) starts with `/`, outer blanks ignored."""
    return path_word(raw.strip(" \t\n\r\f\v")).startswith("/")


def cd_folder(words):
    """The folder a `cd` or `pushd` call names (`~` for a bare `cd`), or None for a `popd`, a bare `pushd`, `cd -`,
    zsh's two-word `cd old new`, a directory-stack index, or a folder the shell expands."""
    arguments = [word for word in words[1:] if not CD_OPTION.fullmatch(word)]
    if words[0] == "popd" or len(arguments) > 1:
        return None
    if not arguments:
        return "~" if words[0] == CD_WORD else None

    folder = arguments[0]
    if folder == "-" or STACK_INDEX.fullmatch(folder) or UNREAD_FOLDER.search(folder):
        return None
    return folder


class ShellDirectory:
    """The directory a shell is in as a command runs, moved by `cd`, `pushd`, `popd` and `cd -`. `current` is None
    once the shell is somewhere unknown: a target the shell expands, a `popd` or `cd -` with nothing to return to."""

    def __init__(self, current):
        self.current = current
        self.previous = None
        self.stack = []

    def saved(self):
        """The state a `( ... )` group restores when it closes."""
        return (self.current, self.previous, tuple(self.stack))

    def restore(self, saved):
        self.current, self.previous, stack = saved
        self.stack = list(stack)

    def move_to(self, new_directory):
        self.previous = self.current
        self.current = new_directory

    def apply(self, words):
        """Moves by the `cd`, `pushd` or `popd` call in `words`."""
        command = words[0]
        arguments = [word for word in words[1:] if not CD_OPTION.fullmatch(word)]
        if command == "popd":
            self.move_to(self.stack.pop() if self.stack else None)
            return
        if command == CD_WORD and arguments == ["-"]:
            self.current, self.previous = self.previous, self.current
            return
        folder = cd_folder(words)
        if command == "pushd":
            self.stack.append(self.current)
        if folder is None or self.current is None:
            self.move_to(None)
            return
        self.move_to(os.path.normpath(os.path.join(self.current, path_word(folder))))


def pipefail_value(word):
    """True for the option name `pipefail`, False for `nopipefail`, None for any other word. Names compare in lower
    case without `_`, so `PIPE_FAIL` and `NO_PIPE_FAIL` read as the same two names."""
    name = word.lower().replace("_", "")
    if name == PIPEFAIL_NAME:
        return True
    if name == "no" + PIPEFAIL_NAME:
        return False
    return None


def pipefail_option(words):
    """True, False or None from each `-o <name>` or `+o <name>` pair in the words (`-eo`, `-euo` too) that names
    pipefail: `-` gives the name's value, `+` the opposite. The last pair wins."""
    state = None
    for flag, name in itertools.pairwise(words):
        if not OPTION_FLAG.match(flag):
            continue
        value = pipefail_value(name)
        if value is None:
            continue
        state = value if flag[0] == "-" else not value
    return state


def last_pipefail_name(words):
    """The value of the last word that names pipefail, None when none does."""
    values = [pipefail_value(word) for word in words]
    named = [value for value in values if value is not None]
    if not named:
        return None
    return named[-1]


def shopt_setting(arguments):
    """The state `shopt` sets: only `-s` or `-u` together with `-o` count, over the letters of all its `-` words."""
    letters = "".join(word[1:] for word in arguments if word.startswith("-"))
    if "o" not in letters or not ("s" in letters or "u" in letters):
        return None
    value = last_pipefail_name([word for word in arguments if not word.startswith("-")])
    if value is None:
        return None
    if "s" in letters:
        return value
    return not value


def pipefail_setting(words):
    """The pipefail state a simple command sets (`set`, `emulate`, `setopt`, `unsetopt`, `shopt`), None when it sets
    none."""
    if not words:
        return None
    command = words[0]
    arguments = words[1:]
    if command in SETTERS_BY_OPTION_WORDS:
        return pipefail_option(arguments)
    if command == "setopt":
        return last_pipefail_name(arguments)
    if command == "unsetopt":
        value = last_pipefail_name(arguments)
        return None if value is None else not value
    if command == "shopt":
        return shopt_setting(arguments)
    return None


class ScopedStatement(NamedTuple):
    """A statement with the scoped compounds it opens (it is their first statement) and closes (it is their last,
    innermost first)."""

    statement: bash_ast.Statement
    entered: list
    left: list


def statements_with_scopes(parsed):
    """Each statement of the ParsedCommand as a ScopedStatement, for a reader that saves a state on entering a
    subshell, command substitution or process substitution and restores it after that compound's last statement."""
    for statement in parsed.statements:
        numbers = [number for kind, _part, number in statement.compound if kind in SCOPED_COMPOUND_KINDS]
        entered = [number for number in numbers if parsed.compounds[number].first == statement.index]
        left = [number for number in reversed(numbers) if parsed.compounds[number].last == statement.index]
        yield ScopedStatement(statement, entered, left)


def _in_pipeline(parsed, statement):
    if bash_ast.is_piped(statement):
        return True
    return bash_ast.next_in_pipeline(parsed, statement.index) is not None


def pipefail_states(parsed, start=False):
    """One bool per statement of the ParsedCommand: whether pipefail is on as that statement runs, from `start`. A
    statement in a pipeline sets nothing: bash runs it in a subshell, and zsh's last stage, which runs in the current
    shell, is not told apart. The state is saved on entering a subshell, command substitution or process
    substitution and restored after its last statement. Braces do not save."""
    states = []
    saved_by_compound = {}
    current = start
    for scoped in statements_with_scopes(parsed):
        statement = scoped.statement
        for number in scoped.entered:
            saved_by_compound[number] = current
        states.append(current)
        if not _in_pipeline(parsed, statement):
            setting = pipefail_setting(list(statement.words))
            if setting is not None:
                current = setting
        for number in scoped.left:
            current = saved_by_compound.pop(number)
    return states


# The word-node kinds the shell replaces by text that is not the word's own: a substitution, a `${...}` or `$name`
# expansion, an arithmetic expansion.
EXPANSION_KINDS = bash_ast.SUBSTITUTION_KINDS | {"expansion", "simple_expansion", "arithmetic_expansion"}
# A glob character the shell expands in a word. A brace list is read apart: only one with a comma or a sequence expands.
GLOB_CHARACTER = re.compile(r"[*?\[]")
EQUALS_EXPANSION = re.compile(r"=\w")
# Stands in a word's text for the characters of an expansion, so none of them is read as the word's own.
EXPANSION_FILLER = "\0"
BRACE_ALTERNATIVE_LIMIT = 64
# A zsh sequence list: `{1..3}`, `{-2..2..2}`, `{a..e}`.
BRACE_SEQUENCE = re.compile(r"^(-?\d+\.\.-?\d+|[A-Za-z]\.\.[A-Za-z])(\.\.-?\d+)?$")


class BraceListError(ValueError):
    """A brace list that expand_braces does not read: it has more than BRACE_ALTERNATIVE_LIMIT words, or it is a
    sequence list (`{1..3}`)."""


class _TooManyWordsError(BraceListError):
    """The words of a list passed BRACE_ALTERNATIVE_LIMIT; expand_braces words the message with the written word."""


def _expansion_nodes(node):
    """The outermost expansion nodes in the word node, the node itself included."""
    if node.kind in EXPANSION_KINDS:
        yield node
        return
    for child in node.children:
        yield from _expansion_nodes(child)


def _character_range(word_node, inner):
    """The character offsets in `word_node.text` that the node `inner` of the same word covers."""
    word_bytes = word_node.text.encode("utf-8")
    before = word_bytes[: inner.start - word_node.start].decode("utf-8", errors="replace")
    through = word_bytes[: inner.end - word_node.start].decode("utf-8", errors="replace")
    return range(len(before), len(through))


def _text_without_expansions(word_node):
    """(the word's text with each expansion's characters replaced by EXPANSION_FILLER, the offsets replaced)."""
    characters = list(word_node.text)
    replaced = set()
    for expansion in _expansion_nodes(word_node):
        for position in _character_range(word_node, expansion):
            characters[position] = EXPANSION_FILLER
            replaced.add(position)
    return "".join(characters), replaced


def has_substitution_or_tilde(word_node):
    """True when the word node holds a substitution or expansion (inside double quotes too), or starts with an unquoted
    `~`. A single-quoted or escaped `$` or backtick is none."""
    if next(_expansion_nodes(word_node), None) is not None:
        return True
    return word_node.text.startswith("~") and 0 not in bash_ast.word_quoted_positions(word_node)


def unquoted_expanding_word(word_node):
    """Whether the word node holds an unquoted glob character, leading `=command` or brace list with a comma or a
    sequence, which zsh expands (`{x}` and `a{}` are literal names). The inside of a substitution or `${...}` is not
    read: its characters are not the word's own."""
    quoted = bash_ast.word_quoted_positions(word_node)
    visible, replaced = _text_without_expansions(word_node)
    if any(match.start() not in quoted for match in GLOB_CHARACTER.finditer(visible)):
        return True
    if _expands_equals(visible, replaced - quoted):
        return True
    return _has_brace_list(visible, quoted)


def _expands_equals(visible, unquoted_expansions):
    # zsh EQUALS: an unquoted `=` opening the word, then a name, is that command's path (`=python3`). A word with an
    # unquoted expansion is left to the variable check.
    if not EQUALS_EXPANSION.match(visible):
        return False
    return not unquoted_expansions


def _has_brace_list(word, quoted):
    # Whether an unquoted `{` in the word opens a list that expand_braces reads or rejects: a comma list or a sequence.
    for _start, close, spans in _unquoted_brace_lists(word, quoted):
        if len(spans) >= 2 or _is_sequence(word, close, spans):
            return True
    return False


def _unquoted_brace_lists(word, quoted):
    # (index of the `{`, index of its closer, the (start, end) of each part) for each `{` outside quotes that does not
    # open a `${`.
    for start, character in enumerate(word):
        if character != "{" or start in quoted or word[start - 1 : start] == "$":
            continue
        close, spans = brace_list_spans(word, start, quoted)
        yield start, close, spans


def brace_list_spans(word, start, quoted):
    """(index of the `}` that closes the `{` at start, the (start, end) of each comma-separated part between them),
    skipping the positions in `quoted`. No closer gives one part, the whole word."""
    depth = 0
    part_start = start + 1
    spans = []
    for index in range(start, len(word)):
        if index in quoted:
            continue
        character = word[index]
        if character == "{":
            depth += 1
        elif character == "}":
            depth -= 1
        elif character == "," and depth == 1:
            spans.append((part_start, index))
            part_start = index + 1
        if depth == 0:
            spans.append((part_start, index))
            return index, spans
    return len(word), [(0, len(word))]


def _is_sequence(word, close, spans):
    # A one-part list with a closer that reads as a sequence (`{1..3}`).
    first_start, first_end = spans[0]
    return close < len(word) and bool(BRACE_SEQUENCE.match(word[first_start:first_end]))


def expand_braces(word, quoted_positions):
    """The words an unquoted comma list in the word expands to (`a{b,c}d` gives `abd` and `acd`), nested lists too; the
    word itself when it holds no list with a comma. `quoted_positions` are the offsets in `word` that lie in quotes or
    after a backslash (bash_ast.word_quoted_positions). Raises BraceListError for a list of more than
    BRACE_ALTERNATIVE_LIMIT words or for a sequence list, which it does not expand. The too-many message names the
    word as given, not a partly expanded one."""
    try:
        return _expand(word, quoted_positions)
    except _TooManyWordsError:
        raise BraceListError(f"{word} expands to more than {BRACE_ALTERNATIVE_LIMIT} words") from None


def _expand(word, quoted):
    for start, close, spans in _unquoted_brace_lists(word, quoted):
        if len(spans) < 2:
            _reject_sequence(word, start, close, spans)
            continue
        return _expand_alternatives(word, quoted, start, close, spans)
    return [word]


def _expand_alternatives(word, quoted, start, close, spans):
    expanded = []
    for low, high in spans:
        spliced = word[:start] + word[low:high] + word[close + 1 :]
        shifted = _positions_after_splice(quoted, (start, close), (low, high))
        expanded += _expand(spliced, shifted)
        if len(expanded) > BRACE_ALTERNATIVE_LIMIT:
            raise _TooManyWordsError
    return expanded


def _positions_after_splice(quoted, list_span, part_span):
    # The quoted offsets once the list at list_span (its `{` to its `}`) is replaced by the part at part_span.
    start, close = list_span
    low, high = part_span
    moved_back = (close + 1) - (start + (high - low))
    shifted = set()
    for position in quoted:
        if position < start:
            shifted.add(position)
        elif low <= position < high:
            shifted.add(position - (low - start))
        elif position > close:
            shifted.add(position - moved_back)
    return frozenset(shifted)


def _reject_sequence(word, start, close, spans):
    if _is_sequence(word, close, spans):
        raise BraceListError(f"{word[start : close + 1]} is a sequence list, which is not expanded")
