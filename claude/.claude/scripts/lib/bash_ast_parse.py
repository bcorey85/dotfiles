"""Load tree-sitter-bash (in-process wheel primary, CLI fallback) and turn its tree into `BashNode`s."""

import functools
import os
import subprocess
import tempfile
import typing
import xml.etree.ElementTree as ElementTree
from pathlib import Path

import tree_sitter_xml
from bash_ast_walk import has_error

BASH_GRAMMAR_NAMES = ("bash.so", "bash.dylib", "bash.dll")
SOURCES_CLOSE = "</sources>"
KEYWORD_ONLY_KINDS = ("declaration_command", "unset_command", "string")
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
        for i, c in enumerate(ts_node.children)
        if c.is_named
    )
    tokens = tuple((c.type, c.start_byte, c.end_byte) for c in ts_node.children if not c.is_named)
    text = source_bytes[ts_node.start_byte : ts_node.end_byte].decode("utf-8", errors="replace")
    return BashNode(
        _normalize_kind(ts_node.type),
        ts_node.start_byte,
        ts_node.end_byte,
        text,
        field,
        children,
        tokens,
    )


def _line_offsets(source_bytes):
    offsets, pos = [0], 0
    for line in source_bytes.splitlines(keepends=True):
        pos += len(line)
        offsets.append(pos)
    return offsets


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
