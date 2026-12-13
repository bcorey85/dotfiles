"""Read a shell command line as steps joined by operators, without running or fully parsing it."""

import re
import shlex

from command_words import (
    UNREAD_FOLDER,
    command_options,
    contains_word_run,
    first_value_letter,
    flags_before_value,
    is_long_prefix,
    is_short_cluster,
    one_letter_options,
    operand_positions,
    option_values,
    option_words,
    options_before_separator,
    path_word,
    path_word_is_absolute,
    skip_options,
    tee_file_operands,
    tee_file_positions,
    value_letter_ends_cluster,
    without_assignments,
    without_flag_values,
)
from git_subcommand_options import (
    DIRECTORY_FREE_CONFIG,
    GIT_EQUALS_OPTIONS,
    GIT_GLOBAL_FLAGS,
    GIT_VALUE_OPTIONS,
    git_c_directory,
    git_c_is_absolute,
    git_c_settings,
    git_options,
    git_subcommand,
    is_git_word,
    is_known_git_global_option,
)
from launched_command import (
    ContainerRun,
    command_after_wrappers,
    container_run,
    container_subcommand,
    docker_command_start,
    docker_environment_values,
    docker_forwarded_variables,
    docker_set_variables,
    launched_arguments,
    launched_command,
    names_code_runner,
    nested_code_text,
    peeled_commands,
    reads_code_from_stdin,
    runs_shell,
    shell_code_argument,
    unwrap_docker,
    word_moves_directory,
    wrapper_chain,
    wrapper_moves_directory,
)
from shell_options import (
    _REDIRECT_BASE,
    ADJACENT_BANG_CLOBBER,
    ARGUMENT_RUNNER_PROGRAMS,
    BARE_REDIRECT_WORD,
    CLOBBER_TOKEN,
    CODE_RUNNERS,
    COMPOSE_PROGRAMS,
    CONTAINER_PROGRAMS,
    DOCKER_VALUE_OPTIONS,
    FILE_DESCRIPTOR_TARGET,
    GROUP_WORDS,
    HIDDEN_OPERATOR,
    INTERPRETER,
    INTERPRETER_FAMILIES,
    LAUNCHER_PROGRAMS,
    LINE_CONTINUING_OPERATORS,
    MANAGE_SCRIPT,
    OPERATOR,
    REDIRECT_CHARS,
    REDIRECT_OPERATOR,
    REDIRECT_WORD,
    RUNNER_WRAPPERS,
    SEPARATOR_CHARS,
    SHELL_INTERPRETERS,
    SHELL_VALUE_OPTIONS,
    SPACED_REDIRECT_NUMBER,
    STDIN_CODE_REDIRECTIONS,
    STDIN_PROGRAM_FILES,
    WORD_END_CHARACTERS,
    WRAPPER_VALUE_OPTIONS,
    WRAPPERS_WITH_A_LEADING_VALUE,
    _PipedCommandReader,
    _read_commands,
    attached_inline_code,
    code_letter_position,
    interpreter_family,
    is_inline_code_option,
    is_redirect_word,
    kept_outside_redirections,
    parse_piped_commands,
    parse_raw_simple_commands,
    parse_simple_commands,
    redirect_takes_next_word,
    redirection_writes_file,
    runs_through_launcher,
    split_simple_commands,
    with_bang_clobber_as_pipe,
    without_redirection_words,
)
from shell_quoting import join_line_continuations, quoted_positions, strip_comments


def resolved_command_words(command):
    """The words of each simple command, quotes and escapes resolved and wrapper words (`builtin`, `command`, `{`)
    dropped; empty when shlex cannot read the command."""
    try:
        simple_commands = split_simple_commands(join_line_continuations(command))
    except ValueError:
        return []
    return peeled_commands(simple_commands)


def step_words(command):
    """The words of each step of the command with its wrappers peeled (env, nice, timeout, uv run, a docker exec).
    Text shlex cannot read is cut on its operators and split on whitespace, so a step is still read."""
    try:
        simple_commands = split_simple_commands(command)
    except ValueError:
        simple_commands = [segment_words(step) for _operator, step in split_command_steps(command)]
    return peeled_commands(simple_commands)


def all_step_words(command):
    """Like `step_words`, plus the steps inside every command substitution (`$(...)`, backticks, double-quoted
    included) and process substitution (`<(...)`, `>(...)`), recursively."""
    steps = list(step_words(command))
    nested = list(substitution_spans(command)) + [command[s:e] for s, e in process_substitution_bounds(command)]
    for span in nested:
        if span and span != command:
            steps.extend(all_step_words(span))
    return steps


def segment_words(segment):
    """The words of one command text, quotes removed: shlex.split reads back what shlex.join wrote, so quoted inline
    code stays one word. Text shlex cannot read (an unbalanced quote) is split on whitespace."""
    words = closed_segment_words(segment)
    if words is None:
        return words_by_blank(segment)
    return words


def words_by_blank(text):
    """The words of text split on blanks and newlines, quotes ignored."""
    return [word for word in re.split(r"[ \t\n]+", text) if word]


def closed_segment_words(segment):
    """The words of one command text with the quotes removed, or None when a quote never closes (the text is cut off,
    so no word after the quote can be told from the text inside it)."""
    try:
        return shlex.split(segment)
    except ValueError:
        return None


def words_without_redirections(text):
    """The words of one command text with the quotes removed and each redirection left out, the target of a bare `>`
    with it, or None when a quote never closes. A redirection is a blank-separated piece of the raw text that starts
    with its operator: a quoted or escaped look-alike (`'>&'`, `\\>`, `'2>'`) starts with a quote or a backslash, so it
    stays a word."""
    words = []
    for raw_word in raw_words_without_redirections(text):
        piece = closed_segment_words(raw_word)
        if piece is None:
            return None
        words += piece
    return words


def raw_words_without_redirections(text):
    """The blank-separated words of one command text with quotes kept and each redirection left out, the target of a
    bare `>` with it."""
    quoted = quoted_positions(text)
    raw_words = _raw_words(text, quoted)
    word_shapes = list(zip(raw_words, raw_words, strict=True))
    return kept_outside_redirections(word_shapes)


def _raw_words(text, quoted):
    # The pieces of the text between the blanks that sit outside quotes and are not escaped, quotes still in place.
    raw_words = []
    current = ""
    for index, character in enumerate(text):
        if character in " \t\r\n" and index not in quoted:
            if current:
                raw_words.append(current)
            current = ""
            continue
        current += character
    if current:
        raw_words.append(current)
    return raw_words


def continues_list(operator, code_text):
    """True when a newline after the step text (comments cut) goes on with the list: the step ends in `|&` (no
    operator here, so it ends its step's text), or it is blank after an operator that takes a right side."""
    if code_text.rstrip().endswith("|&"):
        return True
    return operator in LINE_CONTINUING_OPERATORS and not code_text.strip()


def split_command_steps(command):
    """Split a shell command on ||, &&, | ; newline and a lone & into (operator, step) pairs. The operator is the one
    that comes before the step; the first step has "". A newline counts as ";", except right after `&&`, `||` or `|`
    (only blanks or a comment between): there the next line continues the list, so the step goes on across it. A step
    that ends in `|&` also goes on across the newline. An operator inside single or double quotes, or after a
    backslash, stays in its step."""
    quoted = quoted_positions(command)
    steps = []
    operator = ""
    step_start = 0
    for match in OPERATOR.finditer(command):
        if match.start() in quoted:
            continue
        step_text = command[step_start:match.start()]
        if match.group() == "\n" and continues_list(operator, strip_comments(step_text)):
            continue
        steps.append((operator, step_text))
        operator = ";" if match.group() == "\n" else match.group()
        step_start = match.end()
    steps.append((operator, command[step_start:]))
    return steps


def paren_depth_change(step):
    """How many `( ... )` subshells the step text opens, minus how many it closes. A quoted parenthesis counts for
    nothing."""
    quoted = quoted_positions(step, unclosed_is_quoted=False)
    unquoted = [char for index, char in enumerate(step) if index not in quoted]
    return unquoted.count("(") - unquoted.count(")")


def and_steps(command):
    """The stripped steps of a command joined only by &&, or None when it joins its steps with any other operator at
    the top level. A parenthesised subshell is one step: an operator inside it (`(cd web && npm test)`, also a `;`,
    `|` or `||`) stays in that step."""
    steps = []
    depth = 0
    for operator, step in split_command_steps(command):
        if depth > 0:
            steps[-1] += operator + step
        elif operator in ("", "&&"):
            steps.append(step)
        else:
            return None
        depth = max(0, depth + paren_depth_change(step))
    return [step.strip() for step in steps]


def and_steps_or_whole(command):
    """The stripped && steps of a command, or the stripped command as the one step when it joins its steps with any
    other operator."""
    return and_steps(command) or [command.strip()]


def substitution_bounds(text):
    """(start, end) of the text inside each outermost `$(...)` and backtick pair in text that is not in single quotes,
    a comment or after a backslash; one inside double quotes counts. A span that never closes runs to the end of the
    text."""
    hidden = quoted_positions(text, unclosed_is_quoted=False)
    bounds = []
    index = 0
    while index < len(text):
        if index in hidden:
            index += 1
            continue

        if text.startswith("$(", index):
            close = matching_parenthesis(text, index + 1, hidden)
            end = len(text) if close is None else close
            bounds.append((index + 2, end))
            index = end
        elif text[index] == "`":
            end = _backtick_span_end(text, index)
            bounds.append((index + 1, end))
            index = end
        index += 1
    return bounds


def process_substitution_bounds(text):
    """(start, end) of the text inside each outermost `>(...)` and `<(...)` pair in text that is not quoted, in a
    comment or after a backslash. The shell runs that text as a command. A span that never closes runs to the end of
    the text."""
    hidden = quoted_positions(text, unclosed_is_quoted=False)
    bounds = []
    index = 0
    while index < len(text) - 1:
        opens_process = text[index] in "<>" and text[index + 1] == "("
        if index in hidden or not opens_process:
            index += 1
            continue

        close = matching_parenthesis(text, index + 1, hidden)
        end = len(text) if close is None else close
        bounds.append((index + 2, end))
        index = end + 1
    return bounds


def substitution_spans(text):
    """The text inside each outermost `$(...)` and backtick pair in text that is not in single quotes, a comment or
    after a backslash; one inside double quotes counts. A span that never closes runs to the end of the text."""
    return [text[start:end] for start, end in substitution_bounds(text)]


def with_spans_replaced(text, spans):
    """The text with each (start, end) span, in order and apart, replaced by one `x`."""
    pieces = []
    position = 0
    for start, end in spans:
        pieces.append(text[position:start])
        pieces.append("x")
        position = end
    pieces.append(text[position:])
    return "".join(pieces)


def without_substitution_bodies(text):
    """The text with the inside of each outermost substitution (see substitution_spans) replaced by one `x`, so no
    blank, glob character or quote of a body shows to a reader of the words around it."""
    return with_spans_replaced(text, substitution_bounds(text))


def without_substitutions(text):
    """The text with each outermost `$(...)` and backtick span, its opener and closer included, replaced by one `x`,
    so no `)` of a span ends a simple command that the span sits in (`F=$(git ...)/stop.md`)."""
    spans = []
    for start, end in substitution_bounds(text):
        opener_length = 2 if text[start - 1] == "(" else 1
        spans.append((start - opener_length, end + 1))
    return with_spans_replaced(text, spans)


def without_process_substitutions(text):
    """The text with each outermost `<(...)` and `>(...)` span (see process_substitution_bounds), its opener and
    closer included, replaced by one `x`, so no `|` or `;` of a span shows to a reader of the steps around it."""
    spans = [(start - 2, end + 1) for start, end in process_substitution_bounds(text)]
    return with_spans_replaced(text, spans)


PARENTHESIS_DEPTH_CHANGE = {"(": 1, ")": -1}


def matching_parenthesis(text, open_index, hidden):
    """The index of the `)` closing the `(` at open_index, skipping hidden positions; None when it never closes."""
    depth = 0
    for position in range(open_index, len(text)):
        if position in hidden:
            continue
        depth += PARENTHESIS_DEPTH_CHANGE.get(text[position], 0)
        if depth == 0:
            return position
    return None


def _backtick_span_end(text, start):
    # The index of the backtick that closes the one at start, or the end of the text when it never closes.
    end = text.find("`", start + 1)
    return len(text) if end == -1 else end


__all__ = [
    "ADJACENT_BANG_CLOBBER",
    "ARGUMENT_RUNNER_PROGRAMS",
    "BARE_REDIRECT_WORD",
    "CLOBBER_TOKEN",
    "CODE_RUNNERS",
    "COMPOSE_PROGRAMS",
    "CONTAINER_PROGRAMS",
    "DIRECTORY_FREE_CONFIG",
    "DOCKER_VALUE_OPTIONS",
    "FILE_DESCRIPTOR_TARGET",
    "GIT_EQUALS_OPTIONS",
    "GIT_GLOBAL_FLAGS",
    "GIT_VALUE_OPTIONS",
    "GROUP_WORDS",
    "HIDDEN_OPERATOR",
    "INTERPRETER",
    "INTERPRETER_FAMILIES",
    "LAUNCHER_PROGRAMS",
    "LINE_CONTINUING_OPERATORS",
    "MANAGE_SCRIPT",
    "OPERATOR",
    "REDIRECT_CHARS",
    "REDIRECT_OPERATOR",
    "REDIRECT_WORD",
    "RUNNER_WRAPPERS",
    "SEPARATOR_CHARS",
    "SHELL_INTERPRETERS",
    "SHELL_VALUE_OPTIONS",
    "SPACED_REDIRECT_NUMBER",
    "STDIN_CODE_REDIRECTIONS",
    "STDIN_PROGRAM_FILES",
    "UNREAD_FOLDER",
    "WORD_END_CHARACTERS",
    "WRAPPERS_WITH_A_LEADING_VALUE",
    "WRAPPER_VALUE_OPTIONS",
    "_REDIRECT_BASE",
    "ContainerRun",
    "_PipedCommandReader",
    "_read_commands",
    "attached_inline_code",
    "code_letter_position",
    "command_after_wrappers",
    "command_options",
    "container_run",
    "container_subcommand",
    "contains_word_run",
    "docker_command_start",
    "docker_environment_values",
    "docker_forwarded_variables",
    "docker_set_variables",
    "first_value_letter",
    "flags_before_value",
    "git_c_directory",
    "git_c_is_absolute",
    "git_c_settings",
    "git_options",
    "git_subcommand",
    "interpreter_family",
    "is_git_word",
    "is_inline_code_option",
    "is_known_git_global_option",
    "is_long_prefix",
    "is_redirect_word",
    "is_short_cluster",
    "kept_outside_redirections",
    "launched_arguments",
    "launched_command",
    "names_code_runner",
    "nested_code_text",
    "one_letter_options",
    "operand_positions",
    "option_values",
    "option_words",
    "options_before_separator",
    "parse_piped_commands",
    "parse_raw_simple_commands",
    "parse_simple_commands",
    "path_word",
    "path_word_is_absolute",
    "peeled_commands",
    "reads_code_from_stdin",
    "redirect_takes_next_word",
    "redirection_writes_file",
    "runs_shell",
    "runs_through_launcher",
    "shell_code_argument",
    "skip_options",
    "split_simple_commands",
    "tee_file_operands",
    "tee_file_positions",
    "unwrap_docker",
    "value_letter_ends_cluster",
    "with_bang_clobber_as_pipe",
    "without_assignments",
    "without_flag_values",
    "without_redirection_words",
    "word_moves_directory",
    "wrapper_chain",
    "wrapper_moves_directory",
]
