"""The files a Bash command writes: output redirects, the files a known program writes by its words, and the paths
an inline Python program opens to write, each with the folder it runs in after scoped `cd` tracking."""

import re
import typing

import command_file_writes
import command_words
import inline_python_writes
import launched_command
from bash_ast import parse_bash, unquote_word, walk_scoped


class FileWrite(typing.NamedTuple):
    target: str
    raw_target: str
    directory: str
    source_name: str = ""


def _redirect_write(node, directory):
    destination = next((child for child in node.children if child.field == "destination"), None)
    if destination is None:
        return None
    prefix = node.text.encode("utf-8")[: destination.start - node.start].decode("utf-8", errors="replace")
    operator = prefix.strip().lstrip("0123456789")
    target = unquote_word(destination)
    if not command_words.redirection_writes_file(operator, target):
        return None
    return FileWrite(target, destination.text, directory)


def _command_writes(words, raw_words, directory, stdin_text):
    # The files one simple command writes by its own words, and the paths its inline Python program opens to write.
    peeled = launched_command.command_after_wrappers(list(words))
    if peeled and launched_command.interpreter_family(peeled[0]) == "python":
        code = inline_python_writes.inline_code(peeled[1:], stdin_text)
        return [FileWrite(path, path, directory) for path in inline_python_writes.written_paths(code or "")]
    launched = command_file_writes.launched_program(words)
    if launched is None:
        return []
    program, operands = launched
    raw_operands = raw_words[len(words) - len(operands) :]
    writes = []
    for operand in command_file_writes.operand_writes(program, operands):
        target, raw_target = operands[operand.position], raw_operands[operand.position]
        target, raw_target = target[operand.prefix_length :], raw_target[operand.prefix_length :]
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

    walk_scoped(root, [start_dir], False, collect)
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
    if len(raw_target) >= 2 and raw_target[0] == raw_target[-1] == "'":
        return write
    if len(raw_target) >= 2 and raw_target[0] == raw_target[-1] == '"':
        raw_target = raw_target[1:-1]
    names = [braced or bare for braced, bare in _VARIABLE_WORD.findall(raw_target)]
    if not names or any(values.get(name) is None for name in names):
        return write
    resolved = _VARIABLE_WORD.sub(lambda found: values[found.group(1) or found.group(2)], raw_target)
    if "$" in resolved or "`" in resolved:
        return write
    return write._replace(target=resolved, raw_target=resolved)
