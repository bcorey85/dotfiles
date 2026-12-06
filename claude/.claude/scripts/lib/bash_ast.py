"""Typed Bash AST parser backed by the tree-sitter CLI and bash.so grammar.

Standard library only (reuses `lib/tree_sitter_xml.py` for CLI and parser discovery).
Parses a shell command string into typed AST nodes (`command`, `pipeline`, `list`,
`subshell`, `command_substitution`, `heredoc`, `redirect`, ...) with exact byte spans,
and provides a scope-aware `placed_commands()` walker so `cd` inside `$(...)` or `(...)`
never leaks into outer commands and backslash/quoted arguments never erase later commands.
"""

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
COMMAND_WORD_KINDS = frozenset(
    {
        "word",
        "string",
        "raw_string",
        "ansi_c_string",
        "concatenation",
        "simple_expansion",
        "expansion",
        "command_substitution",
        "process_substitution",
        "number",
    }
)


class BashNode(typing.NamedTuple):
    kind: str
    start: int
    end: int
    text: str
    field: str
    children: tuple


class PlacedCommand(typing.NamedTuple):
    words: tuple
    raw_words: tuple
    directory: str
    in_subshell: bool
    start: int
    end: int


def bash_grammar_path():
    """Return Path to the compiled bash tree-sitter grammar, or None if missing."""
    dirs = [tree_sitter_xml.parser_dir()]
    try:
        import pwd

        real_home = Path(pwd.getpwuid(os.getuid()).pw_dir)
        dirs.append(real_home / ".local" / "share" / "nvim" / "site" / "parser")
    except (ImportError, KeyError):
        pass
    for base in dirs:
        for name in BASH_GRAMMAR_NAMES:
            candidate = base / name
            if candidate.is_file():
                return candidate
    return None


def _line_offsets(source_bytes):
    offsets = [0]
    pos = 0
    for line in source_bytes.splitlines(keepends=True):
        pos += len(line)
        offsets.append(pos)
    return offsets


def _byte_offset(offsets, row, col):
    if row < 0:
        return 0
    if row >= len(offsets):
        return offsets[-1]
    return offsets[row] + col


_PY_PARSER = None
_PY_PARSER_CHECKED = False


def _python_parser():
    """Return a cached in-process tree-sitter Parser for Bash, or None if the wheels are not installed."""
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
    if kind in ("file_redirect", "herestring_redirect"):
        return "redirect"
    return kind


def _ts_to_node(ts_node, source_bytes, field=""):
    children = []
    for index, child in enumerate(ts_node.children):
        if not child.is_named:
            continue
        child_field = ts_node.field_name_for_child(index) or ""
        children.append(_ts_to_node(child, source_bytes, child_field))
    text = source_bytes[ts_node.start_byte:ts_node.end_byte].decode("utf-8", errors="replace")
    return BashNode(
        kind=_normalize_kind(ts_node.type),
        start=ts_node.start_byte,
        end=ts_node.end_byte,
        text=text,
        field=field,
        children=tuple(children),
    )


def _xml_to_node(elem, source_bytes, offsets):
    srow, scol = int(elem.get("srow", 0)), int(elem.get("scol", 0))
    erow, ecol = int(elem.get("erow", 0)), int(elem.get("ecol", 0))
    start = _byte_offset(offsets, srow, scol)
    end = _byte_offset(offsets, erow, ecol)
    text = source_bytes[start:end].decode("utf-8", errors="replace")
    children = tuple(_xml_to_node(child, source_bytes, offsets) for child in elem)
    return BashNode(
        kind=_normalize_kind(elem.tag),
        start=start,
        end=end,
        text=text,
        field=elem.get("field") or "",
        children=children,
    )


def parse_bash(command):
    """Parse `command` into a root `BashNode` (`program`), or None if tree-sitter-bash is unavailable."""
    source_bytes = (command if command.endswith("\n") else command + "\n").encode("utf-8", errors="replace")
    py_parser = _python_parser()
    if py_parser is not None:
        tree = py_parser.parse(source_bytes)
        if tree is not None and tree.root_node is not None:
            return _ts_to_node(tree.root_node, source_bytes)
    cli = tree_sitter_xml.tree_sitter_command()
    grammar = bash_grammar_path()
    if not cli or not grammar:
        return None
    with tempfile.TemporaryDirectory() as work_dir:
        script_file = Path(work_dir) / "cmd.sh"
        script_file.write_bytes(source_bytes)
        try:
            proc = subprocess.run(
                [cli, "parse", "--lib-path", str(grammar), "--lang-name", "bash", "--xml", str(script_file)],
                capture_output=True,
                text=True,
                timeout=tree_sitter_xml.TREE_SITTER_TIMEOUT_SECONDS,
                stdin=subprocess.DEVNULL,
            )
        except (subprocess.TimeoutExpired, OSError):
            return None
    xml_start = proc.stdout.find("<?xml")
    if xml_start < 0:
        return None
    try:
        root = ElementTree.fromstring(proc.stdout[xml_start:])
    except ElementTree.ParseError:
        return None
    source_elem = root.find("source")
    if source_elem is None or len(source_elem) == 0:
        return None
    offsets = _line_offsets(source_bytes)
    return _xml_to_node(source_elem[0], source_bytes, offsets)


def unquote_word(node):
    """Decode one command-argument AST node into its unquoted string value."""
    if node.kind == "raw_string" and len(node.text) >= 2 and node.text[0] == "'" and node.text[-1] == "'":
        return node.text[1:-1]
    if node.kind == "string" and len(node.text) >= 2 and node.text[0] == '"' and node.text[-1] == '"':
        inner = node.text[1:-1]
        return inner.replace('\\"', '"').replace("\\\\", "\\")
    if node.kind == "ansi_c_string" and node.text.startswith("$'") and node.text.endswith("'"):
        return shell_statements.decode_ansi_c(node.text[2:-1])
    if node.kind == "concatenation" and node.children:
        return "".join(unquote_word(c) for c in node.children)
    if node.kind == "word":
        out = []
        i = 0
        txt = node.text
        while i < len(txt):
            if txt[i] == "\\" and i + 1 < len(txt):
                out.append(txt[i + 1])
                i += 2
            else:
                out.append(txt[i])
                i += 1
        return "".join(out)
    return node.text


def _command_words(cmd_node):
    raw_words = []
    words = []
    for child in cmd_node.children:
        if child.kind == "command_name":
            if child.children:
                raw_words.append(child.text)
                words.append("".join(unquote_word(c) for c in child.children))
            else:
                raw_words.append(child.text)
                words.append(child.text)
        elif child.field == "argument" or child.kind in COMMAND_WORD_KINDS:
            if child.kind in REDIRECT_KINDS or child.kind in ("redirect", "heredoc", "variable_assignment"):
                continue
            raw_words.append(child.text)
            words.append(unquote_word(child))
    return tuple(words), tuple(raw_words)


UNREAD_DIRECTORY = "<unread>"


def _cd_target(words, raw_words, current_dir):
    if not words or words[0] != "cd":
        return current_dir
    args = [
        (w, rw)
        for w, rw in zip(words[1:], raw_words[1:], strict=True)
        if w not in ("--", "-L", "-P", "-e", "-@")
    ]
    if not args:
        return os.path.expanduser("~")
    target, raw_target = args[0]
    if (
        target == "-"
        or target.startswith("-")
        or raw_target != target
        or any(ch in raw_target for ch in ("$", "`", "*", "?", "[", "{", '"', "'"))
        or (raw_target.startswith("~") and len(raw_target) > 1 and raw_target[1] != "/")
    ):
        return os.path.join(current_dir, UNREAD_DIRECTORY)
    expanded = os.path.expanduser(target)
    joined = os.path.join(current_dir, expanded) if not os.path.isabs(expanded) else expanded
    return os.path.normpath(joined)


def _walk_placed(node, state, in_subshell, out):
    if node.kind in SCOPE_ISOLATING_KINDS:
        child_state = [state[0]]
        for child in node.children:
            _walk_placed(child, child_state, True, out)
        return
    if node.kind == "command":
        # First walk nested substitutions inside arguments in an isolated scope.
        for child in node.children:
            _walk_nested_substitutions(child, state[0], out)
        words, raw_words = _command_words(node)
        if words:
            out.append(
                PlacedCommand(
                    words=words,
                    raw_words=raw_words,
                    directory=state[0],
                    in_subshell=in_subshell,
                    start=node.start,
                    end=node.end,
                )
            )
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
    if node.kind in ("command_substitution", "process_substitution"):
        return True
    return any(has_substitution(child) for child in node.children)


def has_error(node):
    """True when `node` or any descendant is a tree-sitter ERROR or MISSING node."""
    if node.kind == "ERROR":
        return True
    return any(has_error(child) for child in node.children)


def _command_words_with_assignments(cmd_node):
    """Extract command words including leading NAME=value variable_assignment tokens."""
    words = []
    for child in cmd_node.children:
        if child.kind == "variable_assignment":
            words.append(child.text)
        elif child.kind == "command_name":
            if child.children:
                words.append("".join(unquote_word(c) for c in child.children))
            else:
                words.append(child.text)
        elif child.field == "argument" or child.kind in COMMAND_WORD_KINDS:
            if child.kind in REDIRECT_KINDS or child.kind in ("redirect", "heredoc"):
                continue
            words.append(unquote_word(child))
    return words


def _walk_simple_commands(node, out, negated=False):
    if node.kind == "negated_command":
        for child in node.children:
            _walk_simple_commands(child, out, negated=True)
        return
    if node.kind == "command":
        words = _command_words_with_assignments(node)
        if words:
            out.append(["!", *words] if negated else words)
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
