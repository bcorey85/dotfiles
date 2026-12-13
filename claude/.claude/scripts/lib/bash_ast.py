"""Typed Bash AST parser backed by tree-sitter-bash (in-process wheel primary, CLI fallback)."""
import functools
import itertools
import os
import re
import subprocess
import tempfile
import types
import typing
import xml.etree.ElementTree as ElementTree
from pathlib import Path

import tree_sitter_xml
from bash_ast_steps import (  # noqa: F401  (re-exported: callers import the step relations from bash_ast)
    and_step_texts,
    is_piped,
    last_stage,
    list_operator,
    next_in_pipeline,
    outer_steps,
    pipeline_of,
    runs_only_after_success,
    step_may_be_skipped,
    step_runs_in_background,
    step_surely_ran,
)
from bash_ast_walk import PlacedCommand, has_error, has_substitution, walk_scoped, walk_simple_commands  # noqa: F401
from bash_ast_words import (  # noqa: F401  (decode_ansi_c is re-exported)
    COMMAND_WORD_KINDS,
    REDIRECT_KINDS,
    SUBSTITUTION_KINDS,
    decode_ansi_c,
    outer_substitutions,
    unquote_word,
)

BASH_GRAMMAR_NAMES = ("bash.so", "bash.dylib", "bash.dll")
STRING_KINDS = frozenset({"string", "raw_string", "ansi_c_string", "translated_string"})
SIMPLE_KINDS = {
    "command": "command", "declaration_command": "declaration", "test_command": "test",
    "variable_assignment": "assignment", "unset_command": "unset",
}
COMPOUND_KINDS = frozenset({
    "subshell", "compound_statement", "function_definition", "if_statement", "while_statement", "until_statement",
    "for_statement", "c_style_for_statement", "case_item",
}) | SUBSTITUTION_KINDS
CLAUSE_KINDS = frozenset({"do_group", "elif_clause", "else_clause"})
NON_STATEMENT_FIELDS = frozenset({"variable", "value", "name", "initializer", "update"})
SOURCES_CLOSE = "</sources>"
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
_PY_PARSER = None
_PY_PARSER_CHECKED = False


class BashNode(typing.NamedTuple):
    kind: str
    start: int
    end: int
    text: str
    field: str
    children: tuple
    tokens: tuple = ()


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


def _python_parser():
    global _PY_PARSER, _PY_PARSER_CHECKED
    if _PY_PARSER_CHECKED:
        return _PY_PARSER
    _PY_PARSER_CHECKED = True
    try:
        import tree_sitter
        import tree_sitter_bash
        _PY_PARSER = tree_sitter.Parser(tree_sitter.Language(tree_sitter_bash.language()))
    except (ImportError, OSError):
        _PY_PARSER = None
    return _PY_PARSER


def bash_grammar_path():
    """Return Path to the compiled bash tree-sitter grammar, or None if missing."""
    dirs = []
    override = os.environ.get(tree_sitter_xml.PARSER_DIR_ENV)
    if override:
        dirs.append(Path(override))
    try:
        import pwd
        dirs.append(Path(pwd.getpwuid(os.getuid()).pw_dir) / ".local" / "share" / "tree-sitter" / "lib")
    except (ImportError, KeyError):
        pass
    dirs.append(Path("/usr/lib/tree_sitter"))
    for base in dirs:
        for name in BASH_GRAMMAR_NAMES:
            candidate = base / name
            if candidate.is_file():
                return candidate
    return None


def _normalize_kind(kind):
    if kind == "heredoc_redirect":
        return "heredoc"
    return "redirect" if kind in ("file_redirect", "herestring_redirect") else kind


def _ts_to_node(ts_node, source_bytes, field=""):
    children = tuple(
        _ts_to_node(c, source_bytes, ts_node.field_name_for_child(i) or "")
        for i, c in enumerate(ts_node.children) if c.is_named
    )
    tokens = tuple((c.type, c.start_byte, c.end_byte) for c in ts_node.children if not c.is_named)
    text = source_bytes[ts_node.start_byte:ts_node.end_byte].decode("utf-8", errors="replace")
    return BashNode(
        _normalize_kind(ts_node.type), ts_node.start_byte, ts_node.end_byte, text, field, children, tokens,
    )


def _line_offsets(source_bytes):
    offsets, pos = [0], 0
    for line in source_bytes.splitlines(keepends=True):
        pos += len(line)
        offsets.append(pos)
    return offsets


KEYWORD_ONLY_KINDS = ("declaration_command", "unset_command", "string")


def _xml_tokens(elem, children, start, end, source_bytes):
    """The anonymous tokens of an element, found in order in the source gaps between its named children."""
    if not children:
        if _normalize_kind(elem.tag) not in KEYWORD_ONLY_KINDS:
            return ()
        segments = [(elem.text, start, end)]
    else:
        segments = [(elem.text, start, children[0].start)]
    for index, child_elem in enumerate(elem):
        window_end = children[index + 1].start if index + 1 < len(children) else end
        segments.append((child_elem.tail, children[index].end, window_end))
    tokens = []
    cursor = 0
    for text, low, high in segments:
        cursor = max(cursor, low)
        for word in (text or "").split():
            encoded = word.encode("utf-8")
            found = source_bytes.find(encoded, cursor, high)
            if found < 0:
                continue
            tokens.append((word, found, found + len(encoded)))
            cursor = found + len(encoded)
    return tuple(tokens)


def _xml_to_node(elem, source_bytes, offsets):
    srow, scol = int(elem.get("srow", 0)), int(elem.get("scol", 0))
    erow, ecol = int(elem.get("erow", 0)), int(elem.get("ecol", 0))
    start = offsets[srow] + scol if 0 <= srow < len(offsets) else (0 if srow < 0 else offsets[-1])
    end = offsets[erow] + ecol if 0 <= erow < len(offsets) else (0 if erow < 0 else offsets[-1])
    text = source_bytes[start:end].decode("utf-8", errors="replace")
    children = tuple(_xml_to_node(c, source_bytes, offsets) for c in elem)
    tokens = _xml_tokens(elem, children, start, end, source_bytes)
    return BashNode(_normalize_kind(elem.tag), start, end, text, elem.get("field") or "", children, tokens)


def _with_error_marker(root):
    if has_error(root):
        return root
    marker = BashNode("ERROR", root.end, root.end, "", "", ())
    return root._replace(children=(*root.children, marker))


def _parse_via_cli(source_bytes):
    cli, grammar = tree_sitter_xml.tree_sitter_command(), bash_grammar_path()
    if not cli or not grammar:
        return None
    with tempfile.TemporaryDirectory() as work_dir:
        script_file = Path(work_dir) / "cmd.sh"
        script_file.write_bytes(source_bytes)
        try:
            proc = subprocess.run(
                [cli, "parse", "--lib-path", str(grammar), "--lang-name", "bash", "--xml", str(script_file)],
                capture_output=True, text=True, timeout=tree_sitter_xml.TREE_SITTER_TIMEOUT_SECONDS,
                stdin=subprocess.DEVNULL,
            )
        except (subprocess.TimeoutExpired, OSError):
            return None
    xml_start = proc.stdout.find("<?xml")
    if xml_start < 0:
        return None
    xml_end = proc.stdout.find(SOURCES_CLOSE, xml_start)
    if xml_end < 0:
        return None
    xml_end += len(SOURCES_CLOSE)
    trailer = proc.stdout[xml_end:]
    try:
        source_elem = ElementTree.fromstring(proc.stdout[xml_start:xml_end]).find("source")
    except ElementTree.ParseError:
        return None
    if source_elem is None or len(source_elem) == 0:
        return None
    root = _xml_to_node(source_elem[0], source_bytes, _line_offsets(source_bytes))
    if "(ERROR" in trailer or "(MISSING" in trailer:
        return _with_error_marker(root)
    return root


def encode_source(command):
    """The bytes tree-sitter reads for `command`: UTF-8 with a final newline. Every BashNode offset indexes them."""
    return (command if command.endswith("\n") else command + "\n").encode("utf-8", errors="replace")


@functools.lru_cache(maxsize=256)
def parse_bash(command):
    """Parse `command` into a root `BashNode` (`program`), or None if tree-sitter-bash is unavailable."""
    source_bytes = encode_source(command)
    py_parser = _python_parser()
    if py_parser is not None:
        tree = py_parser.parse(source_bytes)
        if tree is not None and tree.root_node is not None:
            root = _ts_to_node(tree.root_node, source_bytes)
            return _with_error_marker(root) if tree.root_node.has_error else root
    return _parse_via_cli(source_bytes)


def ast_simple_commands(command):
    """Return simple-command word lists (with leading assignments) via tree-sitter-bash, or None on parse error."""
    root = parse_bash(command)
    if root is None or has_error(root):
        return None
    out = []
    walk_simple_commands(root, out)
    return out


def ast_placed_commands(command, start_dir="."):
    """Return list of `PlacedCommand` nodes across `command` with scoped `cd` tracking, or None if unavailable."""
    root = parse_bash(command)
    if root is None:
        return None
    out = []

    def collect(node, directory, in_subshell, words, raw_words):
        if words:
            out.append(PlacedCommand(words, raw_words, directory, in_subshell, node.start, node.end))

    walk_scoped(root, [start_dir], False, collect)
    return out


def unwrap_node(node):
    """The command a `redirected_statement` or `negated_command` wraps, through every wrapper."""
    while node.kind in ("redirected_statement", "negated_command"):
        inner = [c for c in node.children if c.kind not in ("redirect", "heredoc")]
        if not inner:
            break
        node = inner[0]
    return node


def _is_backgrounded(node, source_bytes, limit_end):
    tail = source_bytes[node.end:limit_end].decode("utf-8", errors="replace").lstrip()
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
        raw_op = source_bytes[left.end:right.start].decode("utf-8", errors="replace").strip()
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
        alone = " " * start + source[start:end + 1].decode("utf-8", errors="replace")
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


class _Reader:
    def __init__(self, text, root):
        self.root = root
        self.source = encode_source(text)
        self.char = _offset_converter(text)
        self.comments = [node for node in _walk(root) if node.kind == "comment"]
        self.statements = []
        self.compounds = []
        self.node_statements = {}
        self.failures = set()
        self.carry = None
        self.last_direct = -1

    def span_of(self, node):
        return Span(self.char(node.start), self.char(node.end))

    def run(self):
        for node in _walk(self.root):
            if node.kind == "redirect" and ZSH_REDIRECT.match(node.text):
                self.failures.add(UNREADABLE_ZSH)
        items = [(child, ()) for child in _content(self.root)]
        self.walk_sequence(items, self.root.end, "", False)

    def gap_text(self, low, high):
        if high <= low:
            return ""
        pieces = []
        cursor = low
        for comment in self.comments:
            if low <= comment.start and comment.end <= high:
                pieces.append(self.source[cursor:comment.start])
                cursor = comment.end
        pieces.append(self.source[cursor:high])
        return b"".join(pieces).decode("utf-8", errors="replace")

    def walk_sequence(self, items, limit, operator, background):
        for index, (node, compound) in enumerate(items):
            after = items[index + 1][0].start if index + 1 < len(items) else limit
            separator = self.gap_text(node.end, after)
            if ZSH_BACKGROUND.search(separator):
                self.failures.add(UNREADABLE_ZSH)
            listed = background or LONE_AMPERSAND.search(separator) is not None
            self.walk_item(node, _Place(operator, False, listed, compound))
            operator = _separator_operator(separator)

    def walk_item(self, node, place):
        for index, (operator, item, negated) in enumerate(self.flatten(node)):
            current = place if index == 0 else place._replace(operator=operator)
            self.walk_node(item, current._replace(negated=negated or place.negated))

    def flatten(self, node):
        if node.kind == "negated_command":
            inner = _content(node)
            if not inner:
                return [(None, node, False)]
            return [(operator, item, True) for operator, item, _negated in self.flatten(inner[0])]
        if node.kind == "list":
            return self.list_items(node)
        if node.kind == "pipeline":
            return self.pipeline_items(node)
        return [(None, node, False)]

    def list_items(self, node):
        kids = _content(node)
        if len(kids) != 2:
            return [(None, node, False)]
        left, right = kids
        operator = _list_operator_text(self.gap_text(left.end, right.start))
        items = self.flatten(left)
        tail = self.flatten(right)
        items.append((operator, tail[0][1], tail[0][2]))
        items.extend(tail[1:])
        return items

    def pipe_operator(self, low, high):
        return "|&" if "|&" in self.gap_text(low, high) else "|"

    def pipeline_items(self, node):
        kids = _content(node)
        items = []
        for index, kid in enumerate(kids):
            sub = self.flatten(kid)
            if index:
                sub[0] = (self.pipe_operator(kids[index - 1].end, kid.start), sub[0][1], sub[0][2])
            items.extend(sub)
        if kids and kids[0].kind == "negated_command":
            return [(operator, item, True) for operator, item, _negated in items]
        return items

    def walk_node(self, node, place):
        if node.kind == "redirected_statement":
            self.walk_redirected(node, place)
        elif node.kind in SIMPLE_KINDS:
            self.add_simple(node, place, [], node)
        elif node.kind == "case_statement":
            self.walk_case(node, place)
        elif node.kind in COMPOUND_KINDS:
            self.walk_compound(node, place)

    def walk_compound(self, node, place):
        self.walk_substitutions([c for c in node.children if c.field == "value"], place)
        number = len(self.compounds)
        parent = place.compound[-1][2] if place.compound else -1
        values = tuple(c.text for c in node.children if c.field == "value") if node.kind == "for_statement" else ()
        self.compounds.append([node.kind, self.span_of(node), values, -1, -1, parent])
        if self.carry is None:
            self.carry = place.operator
        items = [(child, (*place.compound, (node.kind, part, number))) for part, child in _statement_parts(node)]
        self.walk_sequence(items, node.end, "", place.background)
        self.carry = None

    def walk_case(self, node, place):
        self.walk_substitutions([c for c in node.children if c.field == "value"], place)
        for item in (child for child in node.children if child.kind == "case_item"):
            self.walk_compound(item, place)
            place = place._replace(operator=";")

    def walk_substitutions(self, nodes, place):
        for substitution in outer_substitutions(nodes):
            saved, self.carry = self.carry, ""
            inner = place._replace(operator="", negated=False, background=False)
            self.walk_compound(substitution, inner)
            self.carry = saved

    def walk_redirected(self, node, place):
        kids = _content(node)
        redirects = [c for c in kids if c.kind in ("redirect", "heredoc")]
        body = next((c for c in kids if c.field == "body"), None)
        gap_words = self.redirect_gap(node, body, redirects)
        if body is None or body.kind in SIMPLE_KINDS:
            self.add_simple(body, place, redirects, node, gap_words)
        else:
            self.walk_item(body, place)
            file_redirects = [r for r in redirects if r.kind == "redirect"]
            self.attach_redirect_words(file_redirects, body.kind == "list")
            self.walk_heredoc_bodies(redirects, place)
        for heredoc in (r for r in redirects if r.kind == "heredoc"):
            self.walk_followers(heredoc, place)

    def attach_redirect_words(self, redirects, binds_to_last):
        # A redirect over a whole list owns the words after its target; they are the last command's words.
        # In a list, the redirect itself binds to the last command only, as the shell reads it.
        scan = self.read_redirects(redirects)
        if self.last_direct < 0:
            return
        last = self.statements[self.last_direct]
        words = tuple(w.text for w in scan.words)
        raw_words = tuple(w.raw for w in scan.words)
        word_nodes = tuple(w.node for w in scan.words)
        last = last._replace(
            words=last.words + words, raw_words=last.raw_words + raw_words, word_nodes=last.word_nodes + word_nodes
        )
        if binds_to_last:
            end = max([last.span.end, *(r.span.end for r in scan.redirects)])
            last = last._replace(
                redirects=last.redirects + tuple(scan.redirects), span=Span(last.span.start, end)
            )
        self.statements[self.last_direct] = last

    def walk_heredoc_bodies(self, redirects, place):
        for heredoc in (r for r in redirects if r.kind == "heredoc"):
            substitutions = self.heredoc_substitutions(heredoc)
            self.walk_substitutions(substitutions, place)

    def heredoc_substitutions(self, heredoc):
        """The substitutions the shell runs in the body of an unquoted heredoc. The grammar gives no node for a
        backtick pair there, nor for some `$(...)` of a `<<-` body, so those are parsed from their text."""
        marker = next((c for c in heredoc.children if c.kind == "heredoc_start"), None)
        body = next((c for c in heredoc.children if c.kind == "heredoc_body"), None)
        if marker is None or body is None or DELIMITER_QUOTES.search(marker.text):
            return []
        parsed_by_grammar = {node.start: node for node in outer_substitutions(body.children)}
        found = []
        covered = body.start
        for opener in HEREDOC_OPENER.finditer(self.source, body.start, body.end):
            start = opener.start()
            if start < covered or opener.group().startswith(b"\\"):
                continue
            node = parsed_by_grammar.get(start) or _parse_substitution(self.source, start, body.end)
            if node is None:
                self.failures.add(UNREADABLE_SYNTAX)
                continue
            found.append(node)
            covered = node.end
        return found

    def redirect_gap(self, node, body, redirects):
        if body is None or not redirects:
            return []
        words = self.gap_words(body.end, redirects[0].start, node.tokens)
        for left, right in itertools.pairwise(redirects):
            if self.gap_words(left.end, right.start, node.tokens):
                self.failures.add(UNREADABLE_GAP)
        return words

    def walk_followers(self, heredoc, place):
        previous_end = heredoc.start
        for child in _content(heredoc):
            for operator, item, negated in self.follower_items(child, previous_end):
                self.walk_node(item, place._replace(operator=operator, negated=negated))
            previous_end = child.end

    def follower_items(self, child, previous_end):
        if child.field == "right":
            items = self.flatten(child)
            operator = _list_operator_text(self.gap_text(previous_end, child.start))
            return [(operator, items[0][1], items[0][2]), *items[1:]]
        if child.kind != "pipeline" or not _content(child):
            return []
        items = self.pipeline_items(child)
        first = self.pipe_operator(child.start, _content(child)[0].start)
        return [(first, items[0][1], items[0][2]), *items[1:]]

    def scan_gap(self, start, end):
        segment = self.source[start:end].decode("utf-8", errors="replace")
        segment = CONTINUATION.sub(lambda found: " " * len(found.group()), segment)
        words = []
        for found in re.finditer(r"\S+", segment):
            text = found.group()
            if UNREADABLE_GAP_TEXT.search(text):
                self.failures.add(UNREADABLE_GAP)
                continue
            low = start + len(segment[:found.start()].encode("utf-8"))
            high = low + len(text.encode("utf-8"))
            words.append(_Word(low, high, text, text, BashNode("word", low, high, text, "", ())))
        return words

    def gap_words(self, low, high, tokens):
        words = []
        for start, end in _uncovered(low, high, tokens):
            words.extend(self.scan_gap(start, end))
        return words

    def word(self, node):
        return _Word(node.start, node.end, node.text, unquote_word(node), node)

    def name_word(self, node):
        text = "".join(unquote_word(c) for c in node.children) if node.children else node.text
        word_node = node.children[0] if len(node.children) == 1 else node
        return _Word(node.start, node.end, node.text, text, word_node)

    def token_word(self, token):
        text, start, end = token
        return _Word(start, end, text, text, BashNode("word", start, end, text, "", ()))

    def assignment(self, node):
        name_node = next((c for c in node.children if c.field == "name"), None)
        value_node = next((c for c in node.children if c.field == "value"), None)
        value = unquote_word(value_node) if value_node is not None else ""
        return Assignment(name_node.text if name_node is not None else "", value, node.text, value_node)

    def command_parts(self, node):
        assignments, words = [], []
        for child in node.children:
            if child.kind == "variable_assignment":
                assignments.append((self.assignment(child), child))
            elif child.kind == "command_name":
                words.append(self.name_word(child))
            elif _is_argument(child):
                words.append(self.word(child))
        cursor = node.start
        for child in node.children:
            words.extend(self.gap_words(cursor, child.start, node.tokens))
            cursor = child.end
        words.extend(self.gap_words(cursor, node.end, node.tokens))
        words.sort(key=lambda word: word.start)
        return assignments, words

    def keyword_words(self, node):
        words = [self.token_word(node.tokens[0])] if node.tokens else []
        for child in node.children:
            if child.kind != "variable_assignment":
                words.append(self.word(child))
                continue
            prefix = child.text.split("=", 1)[0]
            words.append(_Word(child.start, child.end, child.text, f"{prefix}={self.assignment(child).value}", child))
        return words

    def test_words(self, node):
        found = {}
        self.collect_test_parts(node, found)
        return [found[start] for start in sorted(found)]

    def collect_test_parts(self, node, found):
        for token in node.tokens:
            found[token[1]] = self.token_word(token)
        for child in node.children:
            if child.kind in COMMAND_WORD_KINDS or child.kind == "test_operator":
                found[child.start] = self.word(child)
            else:
                self.collect_test_parts(child, found)

    def simple_parts(self, node):
        if node is None:
            return [], []
        if node.kind == "command":
            return self.command_parts(node)
        if node.kind == "variable_assignment":
            return [(self.assignment(node), node)], []
        if node.kind == "test_command":
            return [], self.test_words(node)
        return [], self.keyword_words(node)

    def read_redirects(self, nodes):
        scan = _RedirectScan()
        for node in nodes:
            if node.kind == "heredoc":
                self.read_heredoc(node, scan)
            else:
                self.read_file_redirect(node, scan)
        scan.redirects.sort(key=lambda redirect: redirect.span.start)
        return scan

    def read_file_redirect(self, node, scan):
        operator = _redirect_operator(node)
        descriptor = next((c.text for c in node.children if c.kind == "file_descriptor"), "")
        destinations = _destinations(node, operator)
        scan.words.extend(self.word(extra) for extra in destinations[1:])
        scan.targets.extend(destinations)
        if not destinations:
            scan.redirects.append(Redirect(operator, descriptor, "", "", self.span_of(node)))
            return
        target = destinations[0]
        span = Span(self.char(node.start), self.char(target.end))
        scan.redirects.append(Redirect(operator, descriptor, unquote_word(target), target.text, span))

    def read_heredoc(self, node, scan):
        marker = next((c for c in node.children if c.kind == "heredoc_start"), None)
        body = next((c for c in node.children if c.kind == "heredoc_body"), None)
        for child in node.children:
            if child.field == "argument":
                scan.words.append(self.word(child))
            elif child.kind == "redirect":
                self.read_file_redirect(child, scan)
        if marker is None:
            return
        operator = "<<-" if node.text.startswith("<<-") else "<<"
        delimiter = DELIMITER_QUOTES.sub("", marker.text)
        body_span = self.span_of(body) if body is not None else Span(self.char(node.end), self.char(node.end))
        quoted = DELIMITER_QUOTES.search(marker.text) is not None
        body_text = body.text if body is not None else ""
        scan.heredocs.append(Heredoc(delimiter, quoted, operator == "<<-", body_text, body_span, self.span_of(node)))
        redirect_span = Span(self.char(node.start), self.char(marker.end))
        scan.redirects.append(Redirect(operator, "", delimiter, marker.text, redirect_span))

    def statement_span(self, words, assignment_nodes, redirects, wrapper):
        starts = [self.char(word.start) for word in words] + [self.char(node.start) for node in assignment_nodes]
        ends = [self.char(word.end) for word in words] + [self.char(node.end) for node in assignment_nodes]
        ends.extend(redirect.span.end for redirect in redirects)
        if not starts:
            starts = [redirect.span.start for redirect in redirects]
        if not starts:
            return self.span_of(wrapper)
        return Span(min(starts), max(ends))

    def take_operator(self, place):
        operator = place.operator if self.carry is None else self.carry
        self.carry = None
        return operator

    def add_simple(self, node, place, redirect_nodes, wrapper, gap_words=()):
        assignments, words = self.simple_parts(node)
        scan = self.read_redirects([*_redirect_children(node), *redirect_nodes])
        words = words + sorted([*gap_words, *scan.words], key=lambda word: word.start)
        simple = _Simple(node, wrapper, assignments, words, scan)
        index = len(self.statements)
        self.statements.append(self.make_statement(index, place, simple))
        self.register(index, place, node, wrapper)
        self.walk_substitutions(_substitution_sources(simple), place)
        self.walk_heredoc_bodies([*_redirect_children(node), *redirect_nodes], place)
        self.last_direct = index

    def make_statement(self, index, place, simple):
        words, scan = simple.words, simple.scan
        assignment_nodes = [assignment_node for _assignment, assignment_node in simple.assignments]
        quoted = []
        for source in [*(word.node for word in words), *assignment_nodes]:
            _collect_quoted(source, quoted, False, self.char)
        kind = SIMPLE_KINDS[simple.node.kind] if simple.node is not None else "command"
        name_start = self.char(words[0].start) if words else -1
        return Statement(
            index, self.take_operator(place), place.background, place.negated, kind, place.compound,
            tuple(word.text for word in words), tuple(word.raw for word in words),
            tuple(word.node for word in words), tuple(assignment for assignment, _node in simple.assignments),
            name_start, tuple(scan.redirects), tuple(scan.heredocs), tuple(quoted),
            self.statement_span(words, assignment_nodes, scan.redirects, simple.wrapper),
        )

    def register(self, index, place, node, wrapper):
        self.node_statements[(wrapper.start, wrapper.end)] = index
        if node is not None:
            self.node_statements[(node.start, node.end)] = index
        for _kind, _part, number in place.compound:
            compound = self.compounds[number]
            if compound[3] < 0:
                compound[3] = index
            compound[4] = index


def _is_argument(child):
    if child.kind in REDIRECT_KINDS or child.kind in ("redirect", "heredoc", "variable_assignment"):
        return False
    return child.field == "argument" or child.kind in COMMAND_WORD_KINDS


def _first_failure(failures):
    for reason in (UNREADABLE_SYNTAX, UNREADABLE_ZSH, UNREADABLE_GAP):
        if reason in failures:
            return reason
    return ""


def _unreadable(text, reason, root, comments=()):
    return ParsedCommand(text, False, reason, (), (), comments, root, types.MappingProxyType({}))


@functools.lru_cache(maxsize=256)
def read_command(text):
    """Read `text` into a `ParsedCommand`: its statements with operators, words, redirects and character spans, or
    the reason it cannot be read (`unreadable_reason`)."""
    root = parse_bash(text)
    if root is None:
        return _unreadable(text, UNREADABLE_NO_PARSER, None)
    char = _offset_converter(text)
    comments = tuple(Span(char(n.start), char(n.end)) for n in _walk(root) if n.kind == "comment")
    if has_error(root):
        return _unreadable(text, UNREADABLE_SYNTAX, root, comments)
    reader = _Reader(text, root)
    reader.run()
    failure = _first_failure(reader.failures)
    if failure:
        return _unreadable(text, failure, root, comments)
    compounds = tuple(Compound(*entry) for entry in reader.compounds)
    return ParsedCommand(text, True, "", tuple(reader.statements), compounds, comments, root,
                         types.MappingProxyType(reader.node_statements))


def statement_at(parsed, node):
    """The statement a command node of `parsed.root` reads as, looked up by span through its wrappers."""
    while node is not None:
        index = parsed.node_statements.get((node.start, node.end))
        if index is not None:
            return parsed.statements[index]
        inner = unwrap_node(node)
        node = None if inner is node else inner
    return None


def quoted_spans(parsed):
    """The span of every string-kind node of the tree plus each backslash-escaped character outside them."""
    if parsed.root is None:
        return ()
    spans = []
    _collect_quoted(parsed.root, spans, True, _offset_converter(parsed.text))
    return tuple(sorted(spans))


def word_quoted_positions(node):
    """The offsets in `node.text` that lie in a quoted string or an escaped character."""
    node_bytes = node.text.encode("utf-8")

    def char_in_node(offset):
        return len(node_bytes[:offset - node.start].decode("utf-8", errors="replace"))

    spans = []
    _collect_quoted(node, spans, False, char_in_node)
    return frozenset(position for span in spans for position in range(span.start, span.end))


def heredoc_body_line_numbers(text):
    """The 1-based numbers of the lines of `text` that are a heredoc body or its terminator line, or None when there
    is no parser. A heredoc with no terminator line has none."""
    root = parse_bash(text)
    if root is None:
        return None
    source = encode_source(text)
    lines = set()
    for node in _walk(root):
        end = next((c for c in node.children if c.kind == "heredoc_end"), None)
        if node.kind != "heredoc" or end is None or end.end == end.start:
            continue
        last = source.count(b"\n", 0, end.start) + 1
        bodies = [source.count(b"\n", 0, c.start) + 1 for c in node.children if c.kind == "heredoc_body"]
        lines.update(range(min([*bodies, last]), last + 1))
    return lines
