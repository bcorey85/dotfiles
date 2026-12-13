"""Typed Bash AST parser backed by tree-sitter-bash (in-process wheel primary, CLI fallback)."""
import os
import re
import subprocess
import tempfile
import typing
import xml.etree.ElementTree as ElementTree
from pathlib import Path

import command_file_writes
import inline_python_writes
import shell_command
import shell_options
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
_PY_PARSER = None
_PY_PARSER_CHECKED = False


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
        dirs.append(Path(pwd.getpwuid(os.getuid()).pw_dir) / ".local" / "share" / "nvim" / "site" / "parser")
    except (ImportError, KeyError):
        pass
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
        import tree_sitter  # type: ignore[import-not-found]
        import tree_sitter_bash  # type: ignore[import-not-found]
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
    xml_end = proc.stdout.find("</sources>", xml_start)
    xml = proc.stdout[xml_start : xml_end + len("</sources>")] if xml_end >= 0 else proc.stdout[xml_start:]
    try:
        source_elem = ElementTree.fromstring(xml).find("source")
    except ElementTree.ParseError:
        return None
    if source_elem is None or len(source_elem) == 0:
        return None
    return _xml_to_node(source_elem[0], source_bytes, _line_offsets(source_bytes))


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
    previous_end = None
    for child in cmd_node.children:
        if child.start == previous_end and child.field == "argument":
            # tree-sitter-bash splits `$S/run$n.db` after its second `$`; the halves touch, so they are one word.
            raw_words[-1] += child.text
            words[-1] += unquote_word(child)
            previous_end = child.end
            continue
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
        else:
            continue
        previous_end = child.end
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


def _walk_scoped(node, state, in_subshell, on_node):
    # Visit the nodes in source order. A subshell or substitution gets its own copy of the folder; a `cd` command moves
    # it for what follows. on_node(node, directory, in_subshell, words, raw_words) runs for each command (before its
    # `cd` moves the folder) and each redirect; a redirect has no words.
    if node.kind in SCOPE_ISOLATING_KINDS:
        child_state = [state[0]]
        for child in node.children:
            _walk_scoped(child, child_state, True, on_node)
        return
    if node.kind == "redirected_statement":
        _walk_redirected(node, state, in_subshell, on_node)
        return
    for child in node.children:
        _walk_scoped(child, state, in_subshell, on_node)
    if node.kind == "redirect":
        on_node(node, state[0], in_subshell, (), ())
        return
    if node.kind != "command":
        return
    words, raw_words = _command_words(node)
    on_node(node, state[0], in_subshell, words, raw_words)
    if words and words[0] == "cd":
        state[0] = _cd_target(words, raw_words, state[0])


def _walk_redirected(node, state, in_subshell, on_node):
    # Bash opens a redirect before its command runs, so a `cd` in that command does not move the redirect. The parser
    # hangs the redirect of `a && b > f` on the whole list, though it belongs to `b` alone.
    body = next((child for child in node.children if child.field == "body"), None)
    redirects = [child for child in node.children if child is not body]
    while body is not None and body.kind == "list":
        for child in body.children[:-1]:
            _walk_scoped(child, state, in_subshell, on_node)
        body = body.children[-1]
    folder_before = state[0]
    if body is not None:
        _walk_scoped(body, state, in_subshell, on_node)
    for redirect in redirects:
        if redirect.kind != "heredoc":
            _walk_scoped(redirect, [folder_before], in_subshell, on_node)
            continue
        # A heredoc node also holds the commands that follow it on its first line.
        for child in redirect.children:
            child_state = [folder_before] if child.kind == "redirect" else state
            _walk_scoped(child, child_state, in_subshell, on_node)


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


class FileWrite(typing.NamedTuple):
    target: str
    raw_target: str
    directory: str
    source_name: str = ""


def _redirect_write(node, directory):
    destination = next((child for child in node.children if child.field == "destination"), None)
    if destination is None:
        return None
    operator = node.text[:destination.start - node.start].strip().lstrip("0123456789")
    target = unquote_word(destination)
    if not shell_options.redirection_writes_file(operator, target):
        return None
    return FileWrite(target, destination.text, directory)


def _command_writes(words, raw_words, directory, stdin_text):
    # The files one simple command writes by its own words, and the paths its inline Python program opens to write.
    peeled = shell_command.command_after_wrappers(list(words))
    if peeled and shell_options.interpreter_family(peeled[0]) == "python":
        code = inline_python_writes.inline_code(peeled[1:], stdin_text)
        return [FileWrite(path, path, directory) for path in inline_python_writes.written_paths(code or "")]
    launched = command_file_writes.launched_program(words)
    if launched is None:
        return []
    program, operands = launched
    raw_operands = raw_words[len(words) - len(operands):]
    writes = []
    for operand in command_file_writes.operand_writes(program, operands):
        target, raw_target = operands[operand.position], raw_operands[operand.position]
        target, raw_target = target[operand.prefix_length:], raw_target[operand.prefix_length:]
        if operand.into_folder and not target.endswith("/"):
            target, raw_target = target + "/", raw_target + "/"
        writes.append(FileWrite(target, raw_target, directory, operand.source_name))
    return writes


def _heredoc_inputs(node, out):
    # {start offset of a command: the heredoc body it reads on stdin}, for each command a heredoc redirect feeds.
    for child in node.children:
        _heredoc_inputs(child, out)
    if node.kind != "redirected_statement":
        return
    body = next((child for child in node.children if child.field == "body"), None)
    while body is not None and body.kind == "list":
        body = body.children[-1]
    if body is None or body.kind != "command":
        return
    for redirect in node.children:
        heredoc_body = next((child for child in redirect.children if child.kind == "heredoc_body"), None)
        if redirect.kind == "heredoc" and heredoc_body is not None:
            out[body.start] = heredoc_body.text


def ast_file_writes(command, start_dir="."):
    """Return the `FileWrite` of each file `command` writes, with the folder it runs in after scoped `cd` tracking:
    each output redirect (`>`, `>>`, `&>`, a heredoc's `> file`), each file a `command_file_writes` program writes
    (`tee`, `sed -i`, `perl -i`, the destination of `cp`, `mv` and `install`) and each literal path an inline Python
    program opens for writing. None if the parser is unavailable."""
    root = parse_bash(command)
    if root is None:
        return None
    stdin_texts = {}
    _heredoc_inputs(root, stdin_texts)
    assignments = []
    _literal_assignments(root, None, assignments)
    out = []

    def collect(node, directory, _in_subshell, words, raw_words):
        if node.kind == "redirect":
            write = _redirect_write(node, directory)
            writes = [write] if write else []
        else:
            writes = _command_writes(words, raw_words, directory, stdin_texts.get(node.start))
        values = {name: value for start, name, value in assignments if start < node.start}
        out.extend(_with_variables_read(write, values) for write in writes)

    _walk_scoped(root, [start_dir], False, collect)
    return out


def _literal_assignments(node, parent_kind, out):
    # (start, name, value) of each `NAME=value` statement whose value is plain text, in source order. A `NAME=value`
    # prefix of a command sets no variable its words read, so it is left out; a value with an expansion is None.
    for child in node.children:
        _literal_assignments(child, node.kind, out)
    if node.kind == "for_statement":
        loop_name = next((child.text for child in node.children if child.field == "variable"), None)
        out.append((node.start, loop_name, None))
        return
    if node.kind != "variable_assignment" or parent_kind == "command":
        return
    name = next((child.text for child in node.children if child.field == "name"), None)
    value = next((child for child in node.children if child.field == "value"), None)
    literal = None
    if value is not None and value.kind in ("word", "raw_string", "string") and not value.children:
        literal = unquote_word(value)
    out.append((node.start, name, literal))


_VARIABLE_WORD = re.compile(r"\$(?:\{(\w+)\}|(\w+))")


def _with_variables_read(write, values):
    # The write with each `$NAME`/`${NAME}` of its target replaced by the plain text the command set NAME to; the
    # write as it is when any variable in the target has no such value.
    raw_target = write.raw_target
    if len(raw_target) >= 2 and raw_target[0] == raw_target[-1] == '"':
        raw_target = raw_target[1:-1]
    names = [braced or bare for braced, bare in _VARIABLE_WORD.findall(raw_target)]
    if not names or any(values.get(name) is None for name in names):
        return write
    resolved = _VARIABLE_WORD.sub(lambda found: values[found.group(1) or found.group(2)], raw_target)
    if "$" in resolved or "`" in resolved:
        return write
    return write._replace(target=resolved, raw_target=resolved)


def ast_placed_commands(command, start_dir="."):
    """Return list of `PlacedCommand` nodes across `command` with scoped `cd` tracking, or None if unavailable."""
    root = parse_bash(command)
    if root is None:
        return None
    out = []

    def collect(node, directory, in_subshell, words, raw_words):
        if words:
            out.append(PlacedCommand(words, raw_words, directory, in_subshell, node.start, node.end))

    _walk_scoped(root, [start_dir], False, collect)
    return out
