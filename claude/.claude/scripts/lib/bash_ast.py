"""Typed Bash AST parser backed by tree-sitter-bash (in-process wheel primary, CLI fallback)."""
import os
import subprocess
import tempfile
import typing
import xml.etree.ElementTree as ElementTree
from pathlib import Path

import shell_statements
import tree_sitter_xml

BASH_GRAMMAR_NAMES = ("bash.so", "bash.dylib", "bash.dll")
SCOPE_ISOLATING_KINDS = frozenset({"subshell", "command_substitution", "process_substitution"})
REDIRECT_KINDS = frozenset({"file_redirect", "heredoc_redirect", "herestring_redirect", "redirected_statement"})
COMMAND_WORD_KINDS = frozenset({
    "word", "string", "raw_string", "ansi_c_string", "concatenation",
    "simple_expansion", "expansion", "command_substitution", "process_substitution", "number",
})
UNREAD_DIRECTORY = "<unread>"
SOURCES_CLOSE = "</sources>"
UNREADABLE_NO_PARSER = "no-parser"
UNREADABLE_SYNTAX = "syntax-error"
UNREADABLE_ZSH = "zsh-syntax"
UNREADABLE_GAP = "unread-gap"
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


class PlacedCommand(typing.NamedTuple):
    words: tuple
    raw_words: tuple
    directory: str
    in_subshell: bool
    start: int
    end: int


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
    node_statements: dict


def read_command(text):
    """Read `text` into a `ParsedCommand`. Not implemented yet."""
    raise NotImplementedError("read_command is a contract stub")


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


def _normalize_kind(kind):
    if kind == "heredoc_redirect":
        return "heredoc"
    return "redirect" if kind in ("file_redirect", "herestring_redirect") else kind


def _ts_to_node(ts_node, source_bytes, field=""):
    children = tuple(
        _ts_to_node(c, source_bytes, ts_node.field_name_for_child(i) or "")
        for i, c in enumerate(ts_node.children) if c.is_named
    )
    text = source_bytes[ts_node.start_byte:ts_node.end_byte].decode("utf-8", errors="replace")
    return BashNode(_normalize_kind(ts_node.type), ts_node.start_byte, ts_node.end_byte, text, field, children)


def _line_offsets(source_bytes):
    offsets, pos = [0], 0
    for line in source_bytes.splitlines(keepends=True):
        pos += len(line)
        offsets.append(pos)
    return offsets


def _xml_to_node(elem, source_bytes, offsets):
    srow, scol = int(elem.get("srow", 0)), int(elem.get("scol", 0))
    erow, ecol = int(elem.get("erow", 0)), int(elem.get("ecol", 0))
    start = offsets[srow] + scol if 0 <= srow < len(offsets) else (0 if srow < 0 else offsets[-1])
    end = offsets[erow] + ecol if 0 <= erow < len(offsets) else (0 if erow < 0 else offsets[-1])
    text = source_bytes[start:end].decode("utf-8", errors="replace")
    children = tuple(_xml_to_node(c, source_bytes, offsets) for c in elem)
    return BashNode(_normalize_kind(elem.tag), start, end, text, elem.get("field") or "", children)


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
    trailer_has_error = "(ERROR" in trailer or "(MISSING" in trailer
    if trailer_has_error and not has_error(root):
        marker = BashNode("ERROR", root.end, root.end, "", "", ())
        root = root._replace(children=(*root.children, marker))
    return root


def parse_bash(command):
    """Parse `command` into a root `BashNode` (`program`), or None if tree-sitter-bash is unavailable."""
    source_bytes = (command if command.endswith("\n") else command + "\n").encode("utf-8", errors="replace")
    py_parser = _python_parser()
    if py_parser is not None:
        tree = py_parser.parse(source_bytes)
        if tree is not None and tree.root_node is not None:
            return _ts_to_node(tree.root_node, source_bytes)
    return _parse_via_cli(source_bytes)


def _unescape_bare_word(txt):
    out, i = [], 0
    while i < len(txt):
        if txt[i] == "\\" and i + 1 < len(txt):
            out.append(txt[i + 1])
            i += 2
        else:
            out.append(txt[i])
            i += 1
    return "".join(out)


def unquote_word(node):
    """Decode one command-argument AST node into its unquoted string value."""
    if node.kind == "raw_string" and len(node.text) >= 2 and node.text[0] == "'" and node.text[-1] == "'":
        return node.text[1:-1]
    if node.kind == "string" and len(node.text) >= 2 and node.text[0] == '"' and node.text[-1] == '"':
        return node.text[1:-1].replace('\\"', '"').replace("\\\\", "\\")
    if node.kind == "ansi_c_string" and node.text.startswith("$'") and node.text.endswith("'"):
        return shell_statements.decode_ansi_c(node.text[2:-1])
    if node.kind == "concatenation" and node.children:
        return "".join(unquote_word(c) for c in node.children)
    return _unescape_bare_word(node.text) if node.kind == "word" else node.text


def _command_words(cmd_node, include_assignments=False):
    raw_words, words = [], []
    for child in cmd_node.children:
        if include_assignments and child.kind == "variable_assignment":
            raw_words.append(child.text)
            words.append(child.text)
        elif child.kind == "command_name":
            raw_words.append(child.text)
            words.append("".join(unquote_word(c) for c in child.children) if child.children else child.text)
        elif (
            (child.field == "argument" or child.kind in COMMAND_WORD_KINDS)
            and child.kind not in REDIRECT_KINDS
            and child.kind not in ("redirect", "heredoc", "variable_assignment")
        ):
            raw_words.append(child.text)
            words.append(unquote_word(child))
    return tuple(words), tuple(raw_words)


def _cd_target(words, raw_words, current_dir):
    if not words or words[0] != "cd":
        return current_dir
    args = [(w, rw) for w, rw in zip(words[1:], raw_words[1:], strict=True) if w not in ("--", "-L", "-P", "-e", "-@")]
    if not args:
        return os.path.expanduser("~")
    target, raw_target = args[0]
    if (target == "-" or target.startswith("-") or raw_target != target
            or any(ch in raw_target for ch in ("$", "`", "*", "?", "[", "{", '"', "'"))
            or (raw_target.startswith("~") and len(raw_target) > 1 and raw_target[1] != "/")):
        return os.path.join(current_dir, UNREAD_DIRECTORY)
    expanded = os.path.expanduser(target)
    return os.path.normpath(os.path.join(current_dir, expanded) if not os.path.isabs(expanded) else expanded)


def _walk_placed(node, state, in_subshell, out):
    if node.kind in SCOPE_ISOLATING_KINDS:
        child_state = [state[0]]
        for child in node.children:
            _walk_placed(child, child_state, True, out)
        return
    if node.kind == "command":
        for child in node.children:
            _walk_nested_substitutions(child, state[0], out)
        words, raw_words = _command_words(node)
        if words:
            out.append(PlacedCommand(words, raw_words, state[0], in_subshell, node.start, node.end))
            if words[0] == "cd":
                state[0] = _cd_target(words, raw_words, state[0])
        return
    for child in node.children:
        _walk_placed(child, state, in_subshell, out)


def _walk_nested_substitutions(node, parent_dir, out):
    if node.kind in SCOPE_ISOLATING_KINDS:
        child_state = [parent_dir]
        for child in node.children:
            _walk_placed(child, child_state, True, out)
        return
    for child in node.children:
        _walk_nested_substitutions(child, parent_dir, out)


def has_substitution(node):
    """True when `node` or any descendant is a command_substitution or process_substitution."""
    return node.kind in ("command_substitution", "process_substitution") or any(
        has_substitution(c) for c in node.children
    )


def has_error(node):
    """True when `node` or any descendant is a tree-sitter ERROR node."""
    return node.kind == "ERROR" or any(has_error(c) for c in node.children)


def _walk_simple_commands(node, out, negated=False):
    if node.kind == "negated_command":
        for child in node.children:
            _walk_simple_commands(child, out, negated=True)
        return
    if node.kind == "command":
        words, _raw = _command_words(node, include_assignments=True)
        if words:
            out.append(["!", *words] if negated else list(words))
        return
    for child in node.children:
        _walk_simple_commands(child, out, negated=False)


def ast_simple_commands(command):
    """Return simple-command word lists (with leading assignments) via tree-sitter-bash, or None on parse error."""
    root = parse_bash(command)
    if root is None or has_error(root):
        return None
    out = []
    _walk_simple_commands(root, out)
    return out


def ast_placed_commands(command, start_dir="."):
    """Return list of `PlacedCommand` nodes across `command` with scoped `cd` tracking, or None if unavailable."""
    root = parse_bash(command)
    if root is None:
        return None
    out = []
    _walk_placed(root, [start_dir], False, out)
    return out
