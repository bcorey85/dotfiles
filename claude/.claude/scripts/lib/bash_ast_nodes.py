"""Data types, constants, and AST-node helpers for lib/bash_ast.py."""

import re
import typing

from bash_ast_parse import BashNode, parse_bash
from bash_ast_walk import has_error
from bash_ast_words import SUBSTITUTION_KINDS, outer_substitutions

STRING_KINDS = frozenset({"string", "raw_string", "ansi_c_string", "translated_string"})
SIMPLE_KINDS = {
    "command": "command",
    "declaration_command": "declaration",
    "test_command": "test",
    "variable_assignment": "assignment",
    "unset_command": "unset",
}
COMPOUND_KINDS = (
    frozenset(
        {
            "subshell",
            "compound_statement",
            "function_definition",
            "if_statement",
            "while_statement",
            "until_statement",
            "for_statement",
            "c_style_for_statement",
            "case_item",
        }
    )
    | SUBSTITUTION_KINDS
)
CLAUSE_KINDS = frozenset({"do_group", "elif_clause", "else_clause"})
NON_STATEMENT_FIELDS = frozenset({"variable", "value", "name", "initializer", "update"})
UNREADABLE = "<unreadable>"
UNREADABLE_NO_PARSER = "no-parser"
UNREADABLE_SYNTAX = "syntax-error"
UNREADABLE_ZSH = "zsh-syntax"
UNREADABLE_GAP = "unread-gap"
LONE_AMPERSAND = re.compile(r"(?<![&|])&(?![&|!>])")
ZSH_BACKGROUND = re.compile(r"(?<!&)&[|!]")
ZSH_REDIRECT = re.compile(r"^(?:\d+|&)?(?:>>|>&|>)!")
UNREADABLE_GAP_TEXT = re.compile(r"""['"$`\\]""")
CONTINUATION = re.compile(r"\\\r?\n")
LIST_OPERATOR = re.compile(r"&&|\|\||;|&")
REDIRECT_OPERATOR = re.compile(r"^\d*(<<<|&>>|&>|>>|>&|>\||<&|<>|>|<)")
DELIMITER_QUOTES = re.compile(r"""['"\\]""")
ESCAPED_CHARACTER = re.compile(r"\\.", re.DOTALL)
HEREDOC_OPENER = re.compile(rb"\\.|`|\$\(", re.DOTALL)


class Span(typing.NamedTuple):
    start: int
    end: int


class Redirect(typing.NamedTuple):
    operator: str
    descriptor: str
    target: str
    raw_target: str
    span: Span


class Heredoc(typing.NamedTuple):
    delimiter: str
    quoted: bool
    strip_tabs: bool
    body: str
    body_span: Span
    span: Span


class Assignment(typing.NamedTuple):
    name: str
    value: str
    raw: str
    value_node: "BashNode | None"


class Statement(typing.NamedTuple):
    index: int
    operator: str
    background: bool
    negated: bool
    kind: str
    compound: tuple
    words: tuple
    raw_words: tuple
    word_nodes: tuple
    assignments: tuple
    name_start: int
    redirects: tuple
    heredocs: tuple
    quoted: tuple
    span: Span

    @property
    def all_words(self):
        """`NAME=value` (unquoted) per assignment, then the words."""
        assigned = tuple(f"{a.name}={a.value}" for a in self.assignments)
        return assigned + tuple(self.words)

    @property
    def redirect_pairs(self):
        """(operator, target) per redirect."""
        return tuple((r.operator, r.target) for r in self.redirects)


class Compound(typing.NamedTuple):
    kind: str
    span: Span
    values: tuple
    first: int
    last: int
    parent: int


class ParsedCommand(typing.NamedTuple):
    text: str
    readable: bool
    unreadable_reason: str
    statements: tuple
    compounds: tuple
    comments: tuple
    root: "BashNode | None"
    node_statements: typing.Mapping


def is_outer(statement):
    """True when `statement` is not inside a command_substitution or process_substitution."""
    return not any(kind in ("command_substitution", "process_substitution") for kind, _part, _idx in statement.compound)


def unwrap_node(node):
    """The command a `redirected_statement` or `negated_command` wraps, through every wrapper."""
    while node.kind in ("redirected_statement", "negated_command"):
        inner = [c for c in node.children if c.kind not in ("redirect", "heredoc")]
        if not inner:
            break
        node = inner[0]
    return node


def _is_backgrounded(node, source_bytes, limit_end):
    tail = source_bytes[node.end : limit_end].decode("utf-8", errors="replace").lstrip()
    return tail.startswith("&") and not tail.startswith("&&")


def _wrap_trailing_redirects(node, right_items):
    extra = tuple(c for c in node.children if c.kind in ("redirect", "heredoc"))
    if node.kind != "redirected_statement" or not extra:
        return right_items
    op, last = right_items[-1]
    wrapped = BashNode("redirected_statement", last.start, node.end, last.text, "", (last, *extra))
    return [*right_items[:-1], (op, wrapped)]


def flatten_list(node, source_bytes):
    """The `(operator, node)` items of a `list` node (and a pipeline that starts with one), in source order."""
    core = unwrap_node(node)
    if core.kind == "pipeline" and core.children and unwrap_node(core.children[0]).kind == "list":
        head = flatten_list(core.children[0], source_bytes)
        op, last = head[-1]
        rebuilt = BashNode("pipeline", last.start, core.end, core.text, "", (last, *core.children[1:]))
        return [*head[:-1], (op, rebuilt)]
    non_comments = [c for c in core.children if c.kind != "comment"]
    if core.kind == "list" and len(non_comments) == 2:
        left, right = non_comments
        raw_op = source_bytes[left.end : right.start].decode("utf-8", errors="replace").strip()
        op = raw_op.split()[0] if raw_op else ""
        left_items = flatten_list(left, source_bytes)
        right_items = _wrap_trailing_redirects(node, flatten_list(right, source_bytes))
        return [*left_items, (op or right_items[0][0], right_items[0][1]), *right_items[1:]]
    return [("", node)]


def sequence_steps(container, source_bytes):
    """The `(operator, node, backgrounded)` steps of a container node, with each list flattened."""
    if container.kind == "list":
        flat = flatten_list(container, source_bytes)
        result = []
        for i, (op, item) in enumerate(flat):
            limit = flat[i + 1][1].start if i + 1 < len(flat) else container.end
            result.append((op if i > 0 else "", item, _is_backgrounded(item, source_bytes, limit)))
        return result
    steps = []
    children = [c for c in container.children if c.kind not in ("comment", "redirect", "heredoc")]
    for idx, child in enumerate(children):
        next_start = children[idx + 1].start if idx + 1 < len(children) else container.end
        if unwrap_node(child).kind == "list":
            flat = flatten_list(child, source_bytes)
            for i, (op, item) in enumerate(flat):
                limit = flat[i + 1][1].start if i + 1 < len(flat) else next_start
                step_op = op if i > 0 else (";" if idx > 0 else "")
                steps.append((step_op, item, _is_backgrounded(item, source_bytes, limit)))
        else:
            steps.append((";" if idx > 0 else "", child, _is_backgrounded(child, source_bytes, next_start)))
    return steps


def _walk(node):
    yield node
    for child in node.children:
        yield from _walk(child)


def _content(node):
    return [child for child in node.children if child.kind != "comment"]


def _offset_converter(text):
    """A function from a byte offset in `encode_source(text)` to a character offset in `text`."""
    if text.isascii():
        return lambda offset: offset
    table = []
    for index, char in enumerate(text):
        table.extend([index] * len(char.encode("utf-8", errors="replace")))
    table.extend([len(text)] * 2)
    return table.__getitem__


def _uncovered(low, high, tokens):
    cursor = low
    for _text, start, end in sorted(tokens, key=lambda token: token[1]):
        if end <= low or start >= high:
            continue
        if start > cursor:
            yield cursor, start
        cursor = max(cursor, end)
    if cursor < high:
        yield cursor, high


def _list_operator_text(text):
    found = LIST_OPERATOR.search(text)
    return found.group() if found else ";"


def _separator_operator(separator):
    if LONE_AMPERSAND.search(separator):
        return "&"
    if ";" in separator:
        return ";"
    return "\n" if "\n" in separator else ";"


def _part_of(node, child):
    if node.kind == "if_statement":
        return "condition" if child.field == "condition" else "then"
    if node.kind in ("while_statement", "until_statement"):
        return "condition" if child.field == "condition" else "body"
    return "body" if node.kind in ("for_statement", "c_style_for_statement") else ""


def _clause_part(clause):
    return {"elif_clause": "elif", "else_clause": "else"}.get(clause.kind, "body")


def _statement_parts(node):
    """The `(part, child)` pairs of a compound node that hold statements, with its clauses opened up."""
    children = _content(node)
    if node.kind == "c_style_for_statement":
        children = [child for child in children if child.field == "body"]
    parts = []
    for child in children:
        if child.field in NON_STATEMENT_FIELDS:
            continue
        if child.kind in CLAUSE_KINDS:
            parts.extend((_clause_part(child), inner) for inner in _content(child))
        else:
            parts.append((_part_of(node, child), child))
    return parts


class _Place(typing.NamedTuple):
    operator: str
    negated: bool
    background: bool
    compound: tuple


class _Word(typing.NamedTuple):
    start: int
    end: int
    raw: str
    text: str
    node: BashNode


class _RedirectScan:
    def __init__(self):
        self.redirects = []
        self.heredocs = []
        self.words = []
        self.targets = []


class _Simple(typing.NamedTuple):
    node: "BashNode | None"
    wrapper: BashNode
    assignments: list
    words: list
    scan: _RedirectScan


def _redirect_children(node):
    if node is None or node.kind != "command":
        return []
    return [child for child in node.children if child.kind in ("redirect", "heredoc")]


def _redirect_operator(node):
    if node.tokens:
        return node.tokens[0][0]
    found = REDIRECT_OPERATOR.match(node.text)
    return found.group(1) if found else ""


def _destinations(node, operator):
    if operator == "<<<":
        return [child for child in node.children if child.kind != "file_descriptor"][:1]
    return [child for child in node.children if child.field == "destination"]


def _parse_substitution(source, start, limit):
    """The node of the substitution that opens at byte `start` and closes before `limit`, parsed alone, else None."""
    closer = b"`" if source.startswith(b"`", start) else b")"
    end = source.find(closer, start + 1, limit)
    while end >= 0:
        # One space per byte before it keeps every offset of the node equal to its offset in `source`.
        alone = " " * start + source[start : end + 1].decode("utf-8", errors="replace")
        root = parse_bash(alone)
        if root is not None and not has_error(root):
            node = next(outer_substitutions(root.children), None)
            if node is not None and (node.start, node.end) == (start, end + 1):
                return node
        end = source.find(closer, end + 1, limit)
    return None


def _substitution_sources(simple):
    if simple.node is not None and simple.node.kind == "test_command":
        return [simple.node]
    sources = [word.node for word in simple.words]
    sources.extend(assignment_node for _assignment, assignment_node in simple.assignments)
    return sources + simple.scan.targets


def _collect_quoted(node, out, into_substitutions, char):
    if node.kind in STRING_KINDS:
        out.append(Span(char(node.start), char(node.end)))
        return
    if node.kind in SUBSTITUTION_KINDS and not into_substitutions:
        return
    if node.kind == "word":
        base = char(node.start)
        out.extend(Span(base + found.start(), base + found.end()) for found in ESCAPED_CHARACTER.finditer(node.text))
    for child in node.children:
        _collect_quoted(child, out, into_substitutions, char)
