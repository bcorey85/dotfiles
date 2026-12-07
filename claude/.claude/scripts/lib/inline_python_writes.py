"""The paths an inline Python program (`python -c CODE`, or a heredoc into `python`/`python -`) opens for writing, read
from its syntax tree: `open(PATH, MODE)` with a writing mode, and `Path(PATH).write_text`, `.write_bytes` or
`.open(MODE)`. PATH is a string literal, or a name every assignment of which is one. Anything else names no path."""
import ast
import os

import python_calls
import shell_command

WRITING_MODE_LETTERS = "wax+"
PATH_WRITE_METHODS = ("write_text", "write_bytes")
PATH_CONSTRUCTORS = ("Path", "PurePath", "PosixPath")


def inline_code(operands, stdin_text):
    """The program text a `python` run with the words `operands` after its name executes inline: the `-c` code, or
    `stdin_text` when no script file or module is named. None when it runs a script file, a module or no code."""
    rules = shell_command.INTERPRETER_FAMILIES["python"]
    position = 0
    while position < len(operands):
        word = operands[position]
        if word in shell_command.STDIN_PROGRAM_FILES:
            return stdin_text
        if not word.startswith("-") or word in rules["no_stdin_code_flags"] or word.startswith("-m"):
            return None
        if shell_command.is_inline_code_option(word, rules):
            attached = shell_command.attached_inline_code(word, rules)
            if attached:
                return attached
            return operands[position + 1] if position + 1 < len(operands) else None
        position += 2 if word in rules["value_options"] else 1
    return stdin_text


def written_paths(code):
    """The literal paths `code` opens for writing, in source order; empty when the code does not parse."""
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError):
        return []
    names = _literal_names(tree)
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            found.extend(_call_paths(node, names))
    return list(dict.fromkeys(found))


def _literal_names(tree):
    # {name: [the literal each assignment gives it]}; a name with any other assignment maps to [].
    values = {}
    for node in ast.walk(tree):
        if not isinstance(node, ast.Assign):
            continue
        for target in node.targets:
            if not isinstance(target, ast.Name):
                continue
            literal = _path_literal(node.value, {})
            known = values.setdefault(target.id, [])
            if literal is None or known is None:
                values[target.id] = None
                continue
            known.append(literal)
    return {name: literals for name, literals in values.items() if literals}


def _path_literal(node, names):
    # The paths a string literal, a known name or `Path(literal)` names; None for anything else.
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.Name) and node.id in names:
        return names[node.id]
    if isinstance(node, ast.Call) and python_calls.called_name(node) in PATH_CONSTRUCTORS and len(node.args) == 1:
        return _path_literal(node.args[0], names)
    return None


def _call_paths(call, names):
    called = python_calls.called_name(call)
    if isinstance(call.func, ast.Name) and called == "open":
        return _opened_paths(call.args[:1], call.args[1:2], call.keywords, names)
    if not isinstance(call.func, ast.Attribute):
        return []
    owner = call.func.value
    if called in PATH_WRITE_METHODS:
        return _as_list(_path_literal(owner, names))
    if called == "open":
        return _opened_paths([owner], call.args[:1], call.keywords, names)
    return []


def _opened_paths(path_args, mode_args, keywords, names):
    if not path_args:
        return []
    mode_node = mode_args[0] if mode_args else next((k.value for k in keywords if k.arg == "mode"), None)
    if not isinstance(mode_node, ast.Constant) or not isinstance(mode_node.value, str):
        return []
    if not any(letter in mode_node.value for letter in WRITING_MODE_LETTERS):
        return []
    return _as_list(_path_literal(path_args[0], names))


def _as_list(paths):
    if paths is None:
        return []
    if isinstance(paths, str):
        return [paths]
    return [path for path in paths if os.path.basename(path)]
