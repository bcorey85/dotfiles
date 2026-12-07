"""Walks over a Bash AST root that list its simple commands: the words of each, and the folder each runs in with `cd`
tracked per scope."""
import os
import typing

from bash_ast_words import command_words

SCOPE_ISOLATING_KINDS = frozenset({"subshell", "command_substitution", "process_substitution"})
UNREAD_DIRECTORY = "<unread>"


class PlacedCommand(typing.NamedTuple):
    words: tuple
    raw_words: tuple
    directory: str
    in_subshell: bool
    start: int
    end: int


def cd_target(words, raw_words, current_dir):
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


def walk_placed(node, state, in_subshell, out):
    if node.kind in SCOPE_ISOLATING_KINDS:
        child_state = [state[0]]
        for child in node.children:
            walk_placed(child, child_state, True, out)
        return
    if node.kind == "command":
        for child in node.children:
            walk_nested_substitutions(child, state[0], out)
        words, raw_words = command_words(node)
        if words:
            out.append(PlacedCommand(words, raw_words, state[0], in_subshell, node.start, node.end))
            if words[0] == "cd":
                state[0] = cd_target(words, raw_words, state[0])
        return
    for child in node.children:
        walk_placed(child, state, in_subshell, out)


def walk_nested_substitutions(node, parent_dir, out):
    if node.kind in SCOPE_ISOLATING_KINDS:
        child_state = [parent_dir]
        for child in node.children:
            walk_placed(child, child_state, True, out)
        return
    for child in node.children:
        walk_nested_substitutions(child, parent_dir, out)


def has_substitution(node):
    """True when `node` or any descendant is a command_substitution or process_substitution."""
    return node.kind in ("command_substitution", "process_substitution") or any(
        has_substitution(c) for c in node.children
    )


def has_error(node):
    """True when `node` or any descendant is a tree-sitter ERROR node."""
    return node.kind == "ERROR" or any(has_error(c) for c in node.children)


def walk_simple_commands(node, out, negated=False):
    if node.kind == "negated_command":
        for child in node.children:
            walk_simple_commands(child, out, negated=True)
        return
    if node.kind == "command":
        words, _raw = command_words(node, include_assignments=True)
        if words:
            out.append(["!", *words] if negated else list(words))
        return
    for child in node.children:
        walk_simple_commands(child, out, negated=False)
