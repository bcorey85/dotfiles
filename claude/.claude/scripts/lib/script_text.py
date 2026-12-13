"""Markdown, JSON, text, environment-assignment, and numbered-list helpers for lib/script_core.py."""

import argparse
import difflib
import json
import os
import pathlib
import re
import select
import sys
import time

FENCE_OPEN = re.compile(r"^\s*(`{3,}|~{3,})")
MARKDOWN_HEADING = re.compile(r"^(#{1,6})\s+(.*)$")
INLINE_CODE_OR_COMMENT_OPEN = re.compile(r"`[^`]*`|<!--")
PATH_NAME_CHARS = r"\w@\-$+"
PATH_CHARS = rf"{PATH_NAME_CHARS}."
PATH_TEXT = rf"[{PATH_CHARS}/]+\.\w+"


def line_suffix(approx="", gap=""):
    """The regex of a `:12-20, 30` line part; `approx` and `gap` let each number take a `~` and the list take spaces."""
    return rf":{approx}\d+(?:[-,]{gap}{approx}\d+)*"


# A backtick may close between the path and the line (`path`:12).
PATH_LINE = re.compile(rf"`?({PATH_TEXT}`?{line_suffix()})`?")
# The code-reviewer's blocker tag, bold or plain; callers anchor it and pick the case rule.
BLOCKER_TAG_PATTERN = r"\*{0,2}\[blocker\]\*{0,2}"
FILE_NAME = re.compile(rf"^{PATH_TEXT}(?::\d|$)")
# A quoted span of a reviewer finding. It differs from `message_text.QUOTED_SPAN`: straight double quotes only,
# single quotes bounded by non-word characters (an apostrophe inside a word opens none), and a backtick span that
# may run over lines.
FINDING_QUOTED_SPAN = re.compile(r"\"[^\"\n]*\"|(?<!\w)'[^'\n]*'(?!\w)|`[^`]*`")
BACKTICKED = re.compile(r"`([^`]+)`")
# Subagent types: the agents that change code, and the agents that review it (code-reviewer, perf-reviewer-deep, ...).
CODERS = re.compile(r"^(backend-|frontend-)?coder(-deep)?$")
REVIEWERS = re.compile(r"^([a-z]+-)*reviewer(-deep)?$")
# A markdown file's opening `---` frontmatter block, and one `- name` line of a block list in it.
FRONTMATTER = re.compile(r"\A---\n(.*?)\n---[ \t]*(?:\n|\Z)", re.DOTALL)
FRONTMATTER_LIST_ITEM = re.compile(r"^\s+-\s+(.+?)\s*$")
SKILL_BASE_MARKER = "Base directory for this skill:"
# The line that starts the stamp the coder gate appends to a hand-back message. Everything after it is the gate's text.
HAND_BACK_GATE_MARKER = "\n\nHAND-BACK GATE:"
TIMEOUT_EXIT_CODE = 124
COMMAND_NOT_FOUND_EXIT_CODE = 127
REPO_NAME_SCRIPT = pathlib.Path(__file__).resolve().parent.parent / "tools" / "repo-name"
REPO_NAME_TIMEOUT_SECONDS = 10
CONVERSATION_RECORD_TYPES = ("user", "assistant")
TRANSCRIPT_UNREADABLE = "transcript unreadable"
ENV_NAME = r"[A-Za-z_][A-Za-z0-9_]*"
# A literal value is plain characters or a quoted string with no `$`, backtick, `;`, `&`, `|`, `<`, `>` (and no
# backslash in a double-quoted one): the shell would run or expand anything else, so it is not a setting that can be
# copied. A plain word has no `~` either: the shell expands it at the start of a value and after a `:`, which
# shlex.split does not.
ENV_VALUE = r""""[^"$`;&|<>\\]*"|'[^'$`;&|<>]*'|[^\s"'$`;&|<>()\\~]*"""
ENV_ASSIGNMENT = re.compile(rf"({ENV_NAME})=({ENV_VALUE})")
# The NAME= start of one shell word, after shlex.split.
ENV_ASSIGNMENT_NAME = re.compile(rf"{ENV_NAME}=")
# What must follow the assignments: a word that is not another assignment and does not start with a shell control
# operator, a comment, a grouping or a negation. Without it "A=1 && cargo test" would read "&&" as the command.
COMMAND_WORD_AHEAD = rf"(?!{ENV_NAME}=)(?![;&|<>()#{{}}!])(?=\S)"
# The NAME=value words a command line starts with, each followed by whitespace, which the shell passes to the command.
# A command word must follow them. Only literal values: this reading builds the settings that get copied.
ENV_ASSIGNMENTS = re.compile(rf"(?:{ENV_NAME}=(?:{ENV_VALUE})\s+)+{COMMAND_WORD_AHEAD}")
# The same words with any value, one that expands a variable or runs a command included (`PATH=/x:$PATH cargo test`):
# the shell passes those to the command as well, so a reading that only finds where the command starts accepts them.
ENV_PREFIX_VALUE = r"""(?:"[^"]*"|'[^']*'|\$\([^)]*\)|[^\s"'`;&|<>()])*"""
ENV_PREFIX = re.compile(rf"(?:{ENV_NAME}={ENV_PREFIX_VALUE}\s+)+{COMMAND_WORD_AHEAD}")


def environment_from_assignments(assignments):
    """{name: value} for NAME=value shell words such as `A=1` or `B="two words"`. Raises ValueError on a word that is
    not one."""
    import bash_ast

    environment = {}
    for assignment in assignments:
        parsed = bash_ast.read_command(assignment)
        one_assignment = _single_assignment(parsed)
        if one_assignment is None:
            raise ValueError(f"needs NAME=value, got {assignment!r}")

        environment[one_assignment.name] = one_assignment.value
    return environment


def _single_assignment(parsed):
    """The one Assignment a readable command holds as its only statement, or None when it is anything else or its name
    is no environment name."""
    if not parsed.readable or len(parsed.statements) != 1:
        return None
    statement = parsed.statements[0]
    if statement.kind != "assignment" or len(statement.assignments) != 1:
        return None
    assignment = statement.assignments[0]
    plain_start = assignment.name + "="
    if not ENV_ASSIGNMENT_NAME.fullmatch(plain_start) or not assignment.raw.startswith(plain_start):
        return None
    if assignment.value_node is not None and assignment.value_node.kind == "array":
        return None
    return assignment


def last_per_name(assignments):
    """The `NAME=value` words with one word per name: the last one given for a name wins."""
    chosen = {}
    for assignment in assignments:
        chosen[assignment.split("=", 1)[0]] = assignment
    return list(chosen.values())


def repo_name_from_url(url):
    """The last part of a git remote URL without `.git`: `git@host:org/app.git` and `https://host/org/app/` give app."""
    return re.split(r"[/:]", url.rstrip("/"))[-1].removesuffix(".git")


def fenced_line_indexes(lines):
    """Indexes of the lines inside a fenced code block, the fence lines themselves included. A fence is closed by
    the same character, at least as long as the opener. A fence that is never closed runs to the last line."""
    fenced = set()
    for block, _is_closed in _fenced_blocks(lines):
        fenced.update(block)
    return fenced


def closed_fence_indexes(lines):
    """Same as `fenced_line_indexes`, but a fence that is never closed is left out: only blocks with a closing fence
    count."""
    fenced = set()
    for block, is_closed in _fenced_blocks(lines):
        if is_closed:
            fenced.update(block)
    return fenced


def _fenced_blocks(lines):
    """Each fenced block as (its line indexes, whether a closing fence ended it), in order."""
    blocks = []
    block = []
    opener = None
    for index, line in enumerate(lines):
        is_opening = opener is None
        if is_opening:
            opener = _fence_opener(line)
        if opener is None:
            continue
        block.append(index)
        if not is_opening and _closes_fence(line, opener):
            blocks.append((block, True))
            block = []
            opener = None
    if block:
        blocks.append((block, False))
    return blocks


def _fence_opener(line):
    """The fence text that opens a fenced block on this line, or None."""
    match = FENCE_OPEN.match(line)
    if not match:
        return None
    return match.group(1)


def _closes_fence(line, opener):
    """Whether the line closes a fence opened with `opener`: the same character, at least as long."""
    stripped = line.strip()
    if not stripped:
        return False
    return stripped[0] == opener[0] and set(stripped) == {opener[0]} and len(stripped) >= len(opener)


JSON_TYPE_NAMES = (
    (str, "a string"),
    (bool, "a boolean"),
    (int, "a number"),
    (float, "a number"),
    (list, "a list"),
    (dict, "an object"),
    (type(None), "null"),
)


def json_type_name(value):
    """The name of a decoded JSON value's type, as a phrase for an error message."""
    return next(name for kind, name in JSON_TYPE_NAMES if isinstance(value, kind))


def canonical_json(value):
    """The JSON text of a value with sorted keys, no spaces and no ASCII escapes, so equal values give equal text."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def is_int(value):
    """Whether a decoded JSON value is an integer; a boolean is not."""
    return isinstance(value, int) and not isinstance(value, bool)


def positive_int(text):
    """An argparse type: the integer in text, which must be above zero."""
    try:
        number = int(text)
    except ValueError as error:
        raise argparse.ArgumentTypeError(f"{text!r} is not an integer") from error
    if number <= 0:
        raise argparse.ArgumentTypeError(f"{text!r} is not a positive integer")
    return number


def is_string_list(value):
    """Whether a decoded JSON value is a list whose every entry is a string."""
    return isinstance(value, list) and all(isinstance(entry, str) for entry in value)


def is_nonblank_string_list(value):
    """Whether a decoded JSON value is a list whose every entry is a string with text in it."""
    return is_string_list(value) and all(entry.strip() for entry in value)


def agent_evals_dir():
    """The agent-evals checkout: $AGENT_EVALS_DIR, or ~/agent-evals when that is unset or empty."""
    return pathlib.Path(os.environ.get("AGENT_EVALS_DIR") or "~/agent-evals").expanduser()


def help_requested(arguments):
    # A stored check command is one argument holding a whole shell command, so it never equals either flag.
    return any(argument in ("--help", "-h") for argument in arguments)


def json_string_list(text):
    """The list of strings that the JSON text holds, or None when the text is not JSON or not a list of strings."""
    try:
        loaded = json.loads(text)
    except ValueError:
        return None
    return loaded if is_string_list(loaded) else None


def unfenced_text(text):
    """The text without whitespace around it and without one wrapping code fence."""
    text = text.strip()
    opener = FENCE_OPEN.match(text)
    if not opener:
        return text
    fence = opener.group(1)
    fenced_lines = text.splitlines()[1:]
    closer = fenced_lines[-1].strip() if fenced_lines else ""
    if closer and set(closer) == {fence[0]} and len(closer) >= len(fence):
        fenced_lines = fenced_lines[:-1]
    return "\n".join(fenced_lines).strip()


def heading_section_indexes(lines, heading_text):
    """0-based indexes of the lines under every markdown heading whose text is exactly heading_text, the heading line
    itself left out. A section runs to the next heading of its own level or a higher one; a deeper heading stays inside
    it. A `#` line inside a fenced block is not a heading, and the fenced lines belong to the section that holds them.
    Returns [] when no heading matches."""
    fenced = fenced_line_indexes(lines)
    indexes = []
    open_level = None
    for index, line in enumerate(lines):
        heading = None if index in fenced else MARKDOWN_HEADING.match(line)
        if heading is None and open_level is not None:
            indexes.append(index)
            continue
        if heading is None:
            continue

        level = len(heading.group(1))
        if open_level is not None and level <= open_level:
            open_level = None
        if open_level is None and heading.group(2).strip() == heading_text:
            open_level = level
        elif open_level is not None:
            indexes.append(index)
    return indexes


def top_level_sections(lines):
    """0-based indexes of the lines that start a `## ` section, in order. A `## ` line inside a fenced code block is
    not a heading."""
    fenced = fenced_line_indexes(lines)
    return [index for index, line in enumerate(lines) if line.startswith("## ") and index not in fenced]


def text_similarity(first, second):
    """How alike two strings are, from 0 to 1. Long strings are compared in full, with no junk heuristic.

    For two token lists or other sequences, use `sequence_similarity` (bounded edit distance, n-gram overlap)."""
    return difflib.SequenceMatcher(None, first, second, autojunk=False).ratio()


STDIN_READY_TIMEOUT_SECONDS = 0.1


def piped_stdin_text():
    """The text on stdin; empty when stdin is a terminal, closed, or an open pipe/socket with no data ready."""
    stream = sys.stdin
    if stream is None or stream.isatty():
        return ""
    try:
        descriptor = stream.fileno()
    except (AttributeError, OSError, ValueError):
        return stream.read()
    try:
        ready, _, _ = select.select([descriptor], [], [], STDIN_READY_TIMEOUT_SECONDS)
    except (OSError, ValueError):
        return stream.read()
    if not ready:
        return ""
    return stream.read()


def split_new(entries, known):
    """(entries equal to no known entry and no earlier entry of `entries`, how many entries were left out)."""
    new_entries = []
    for entry in entries:
        if entry in known or entry in new_entries:
            continue
        new_entries.append(entry)
    return new_entries, len(entries) - len(new_entries)


def rounded_percent(part, total):
    """`part` as a whole percent of `total`, rounded half up; 0 when `total` is 0."""
    if total == 0:
        return 0
    return (100 * part + total // 2) // total


def or_list(words):
    """An English list of plain strings: "a", "a or b", "a, b or c". An empty list gives an empty string."""
    if len(words) < 2:
        return "".join(words)
    return ", ".join(words[:-1]) + f" or {words[-1]}"


class ItemNumberError(ValueError):
    """A 1-based item number that names no item."""

    def __init__(self, number, item_count):
        super().__init__(f"{number} names no item: there are {item_count}")
        self.number = number
        self.item_count = item_count


def numbered_items(numbers, items):
    """The items the 1-based `numbers` name, in the order of `numbers`. A number that names none raises
    ItemNumberError."""
    for number in numbers:
        if not 1 <= number <= len(items):
            raise ItemNumberError(number, len(items))
    return [items[number - 1] for number in numbers]


def drop_numbered(items, dropped_numbers, kept_numbers):
    """(`items` without the ones at the 1-based `dropped_numbers`, `kept_numbers` renumbered to follow the drop).
    A kept number that names a dropped item is removed from the result."""
    dropped = set(dropped_numbers)
    kept_items = [item for number, item in enumerate(items, 1) if number not in dropped]
    new_number = {}
    for number in range(1, len(items) + 1):
        if number not in dropped:
            new_number[number] = len(new_number) + 1
    return kept_items, [new_number[number] for number in kept_numbers if number in new_number]


def wait_for(check, timeout_seconds, interval_seconds):
    """Call check() until it returns a truthy value, then return that value. Check once, then every
    interval_seconds, for at most timeout_seconds. Return None when nothing was found in that time."""
    deadline = time.monotonic() + timeout_seconds
    while True:
        found = check()
        if found:
            return found
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return None
        time.sleep(min(interval_seconds, remaining))
