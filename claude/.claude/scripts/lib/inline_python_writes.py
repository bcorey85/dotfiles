"""The paths an inline Python program (`python -c CODE`, or a heredoc into `python`/`python -`) opens for writing, read
from its syntax tree: `open(PATH, MODE)` with a writing mode, and `Path(PATH).write_text`, `.write_bytes` or
`.open(MODE)`. PATH is a string literal, a name every assignment of which is one, or a function parameter every call
of that function passes one for. Anything else names no path."""

import ast
import os

import launched_command
import python_calls

WRITING_MODE_LETTERS = "wax+"
PATH_WRITE_METHODS = ("write_text", "write_bytes")
PATH_CONSTRUCTORS = ("Path", "PurePath", "PosixPath")


def inline_code(operands, stdin_text):
    """The program text a `python` run with the words `operands` after its name executes inline: the `-c` code, or
    `stdin_text` when no script file or module is named. None when it runs a script file, a module or no code."""
    rules = launched_command.INTERPRETER_FAMILIES["python"]
    position = 0
    while position < len(operands):
        word = operands[position]
        if word in launched_command.STDIN_PROGRAM_FILES:
            return stdin_text
        if not word.startswith("-") or word in rules["no_stdin_code_flags"] or word.startswith("-m"):
            return None
        if launched_command.is_inline_code_option(word, rules):
            attached = launched_command.attached_inline_code(word, rules)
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
    for function in ast.walk(tree):
        if not isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        function_names = {**names, **_parameter_literals(tree, function, names)}
        for node in ast.walk(function):
            if isinstance(node, ast.Call):
                found.extend(_call_paths(node, function_names))
    return list(dict.fromkeys(found))


def _parameter_literals(tree, function, names):
    # {parameter: [the literal each call of `function` passes for it]}; a parameter some call passes anything else
    # for, or leaves out, is left out.
    parameters = [argument.arg for argument in function.args.args]
    calls = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == function.name
    ]
    literals = {}
    for position, parameter in enumerate(parameters):
        passed = []
        for call in calls:
            keyword_value = next((k.value for k in call.keywords if k.arg == parameter), None)
            value = call.args[position] if position < len(call.args) else keyword_value
            literal = None if value is None else _path_literal(value, names)
            if literal is None:
                break
            passed.extend([literal] if isinstance(literal, str) else literal)
        else:
            if passed:
                literals[parameter] = passed
    return literals


def _literal_names(tree):
    # {name: [the literal each assignment gives it]}; a name with any other binding is left out.
    literal_by_target = _literal_targets(tree)
    values = {}
    unknown = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.arg):
            unknown.add(node.arg)
            continue
        if not isinstance(node, ast.Name) or not isinstance(node.ctx, ast.Store):
            continue
        if node not in literal_by_target:
            unknown.add(node.id)
            continue
        values.setdefault(node.id, []).append(literal_by_target[node])
    return {name: literals for name, literals in values.items() if name not in unknown}


def _literal_targets(tree):
    # {target Name node: the literal it is assigned}, for each assignment of a literal straight to a name.
    found = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            targets = node.targets
        elif isinstance(node, ast.AnnAssign):
            targets = [node.target]
        else:
            continue
        literal = _path_literal(node.value, {})
        if literal is None:
            continue
        found.update({target: literal for target in targets if isinstance(target, ast.Name)})
    return found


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
