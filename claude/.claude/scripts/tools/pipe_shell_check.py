"""Exit 1 when the shell command on stdin pipes into a shell interpreter. A `||` is no pipe unless an odd
run of backslashes escapes its first bar. Inside a quoted string of a command that names a code runner, every `||`
before a shell name counts as a pipe. A `|` inside closed quotes counts only when the text holds a shell or code-runner
word."""
import os
import re
import sys

sys.path[:0] = [os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "lib")]
import bash_ast
import launched_command

SHELL_NAME_AFTER_BAR = r"&?\s*((/usr(/local)?/s?bin/)|/s?bin/)?(ba|z|da|k)?sh(?![\w.-])"

# A `|` followed by a shell name is a pipe unless it is the second bar of `||`. In shell text an odd run of
# backslashes before a `|` escapes it, so a pipe follows; an even run is escaped backslashes, so the bars after it
# are a real `||`.
UNPARSED_PIPE_SHELL = re.compile(
    rf"(?:(?<!\|)|(?<!\\)(?:\\\\)*\\\|)\|{SHELL_NAME_AFTER_BAR}", re.IGNORECASE
)
# Fail closed: quoted code is read again by the code runner, and a backslash, an expansion, an ANSI-C escape or a
# nested shell can each turn the first bar of a quoted `||` into an escaped bar and the second into a pipe.
# A quoted `|| sh` therefore always counts as a pipe into a shell.
QUOTED_PIPE_SHELL = re.compile(rf"\|{SHELL_NAME_AFTER_BAR}", re.IGNORECASE)


def _in_spans(offset, spans):
    return any(span.start <= offset < span.end for span in spans)


def _without_comments_and_heredocs(parsed):
    """Replace comments and heredoc bodies with spaces of the same length so quoted_spans offsets stay aligned."""
    cuts = list(parsed.comments)
    for statement in parsed.statements:
        cuts.extend(heredoc.body_span for heredoc in statement.heredocs)
    if not cuts:
        return parsed.text
    pieces = []
    cursor = 0
    for cut in sorted(cuts):
        start = max(cursor, cut.start)
        end = max(start, cut.end)
        pieces.append(parsed.text[cursor:start])
        pieces.append(" " * (end - start))
        cursor = end
    pieces.append(parsed.text[cursor:])
    return "".join(pieces)


def text_pipes_into_shell(command, parsed):
    """Search the whole text of a command that names a code runner: a pipe into a shell anywhere, or any bars
    before a quoted shell name."""
    searchable = _without_comments_and_heredocs(parsed) if parsed.readable else command
    if UNPARSED_PIPE_SHELL.search(searchable):
        return True
    spans = bash_ast.quoted_spans(parsed)
    # A match counts when its shell name sits inside closed quotes.
    return any(_in_spans(match.end() - 1, spans) for match in QUOTED_PIPE_SHELL.finditer(searchable))


def pipes_into_shell(command):
    parsed = bash_ast.read_command(command)
    if not parsed.readable:
        if parsed.unreadable_reason == bash_ast.UNREADABLE_NO_PARSER:
            return bool(UNPARSED_PIPE_SHELL.search(command))
        if launched_command.names_code_runner(command):
            return text_pipes_into_shell(command, parsed)
        spans = bash_ast.quoted_spans(parsed)
        return any(not _in_spans(match.start(), spans) for match in UNPARSED_PIPE_SHELL.finditer(command))

    for statement in parsed.statements:
        words = list(statement.words)
        if bash_ast.is_piped(statement) and launched_command.runs_shell(words):
            return True
        code = launched_command.shell_code_argument(words)
        if code and pipes_into_shell(code):
            return True
    # A program that runs code may hold a pipe into a shell inside a quoted argument (`python3 -c "...| sh"`).
    return launched_command.names_code_runner(command) and text_pipes_into_shell(command, parsed)


def main():
    return 1 if pipes_into_shell(sys.stdin.read()) else 0


if __name__ == "__main__":
    sys.exit(main())
