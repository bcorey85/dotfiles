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


def walk_scoped(node, state, in_subshell, on_node):
    # Visit the nodes in source order. A subshell or substitution gets its own copy of the folder; a `cd` command moves
    # it for what follows. on_node(node, directory, in_subshell, words, raw_words) runs for each command (before its
    # `cd` moves the folder) and each redirect; a redirect has no words.
    if node.kind in SCOPE_ISOLATING_KINDS:
        child_state = [state[0]]
        for child in node.children:
            walk_scoped(child, child_state, True, on_node)
        return
    if node.kind == "redirected_statement":
        _walk_redirected(node, state, in_subshell, on_node)
        return
    for child in node.children:
        walk_scoped(child, state, in_subshell, on_node)
    if node.kind == "redirect":
        on_node(node, state[0], in_subshell, (), ())
        return
    if node.kind != "command":
        return
    words, raw_words = command_words(node)
    on_node(node, state[0], in_subshell, words, raw_words)
    if words and words[0] == "cd":
        state[0] = cd_target(words, raw_words, state[0])


def _walk_redirected(node, state, in_subshell, on_node):
    # Bash opens a redirect before its command runs, so a `cd` in that command does not move the redirect. The parser
    # hangs the redirect of `a && b > f` on the whole list, though it belongs to `b` alone.
    body = next((child for child in node.children if child.field == "body"), None)
    redirects = [child for child in node.children if child is not body]
    while body is not None and body.kind == "list":
        for child in body.children[:-1]:
            walk_scoped(child, state, in_subshell, on_node)
        body = body.children[-1]
    folder_before = state[0]
    if body is not None:
        walk_scoped(body, state, in_subshell, on_node)
    for redirect in redirects:
        if redirect.kind != "heredoc":
            walk_scoped(redirect, [folder_before], in_subshell, on_node)
            continue
        # A heredoc node also holds the commands that follow it on its first line.
        for child in redirect.children:
            child_state = [folder_before] if child.kind == "redirect" else state
            walk_scoped(child, child_state, in_subshell, on_node)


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
