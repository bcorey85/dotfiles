"""masked_commit_pipelines.py: whether a `git commit` runs only after the success of a pipeline into tail or head, with
pipefail off. Walks `lib/bash_ast.py` (tree-sitter-bash) AST nodes and reads their words through `read_command`. Text
the reader cannot read is walked as far as its partial tree goes, with pipefail read as off, so a commit in it is still
refused."""
import os
import re
import typing

import bash_ast
import bash_ast_words
import command_words
from git_commit_calls import git_call_starts
from git_subcommand_options import git_subcommand
from launched_command import command_after_wrappers, nested_code_text, nested_pipefail_start

OUTPUT_CUTTERS = frozenset({"tail", "head"})
NESTED_CODE_DEPTH = 3
UNCLOSED_GIT_COMMIT = re.compile(r"\bgit\b[^\n;&|]*\bcommit\b(?!-)")
ERROR_PIPE_CUTTER = re.compile(r"\|&?\s*(?:tail|head)\b")
LOOP_KINDS = frozenset({"for_statement", "c_style_for_statement", "while_statement", "until_statement"})
SHELL_NAMES = frozenset({"bash", "sh", "zsh", "dash", "ksh"})


class _Reading(typing.NamedTuple):
    parsed: bash_ast.ParsedCommand
    source_bytes: bytes
    start_pipefail: bool
    states: list | None


def _unread_command_words(node):
    extra = []
    if node.kind == "redirected_statement":
        for child in node.children:
            if child.kind == "redirect":
                dests = [c for c in child.children if c.field == "destination"]
                extra.extend(bash_ast.unquote_word(t) for t in dests[1:])
        node = bash_ast.unwrap_node(node)
    if node.kind != "command":
        return []
    words, _raw = bash_ast_words.command_words(node)
    return command_after_wrappers([*words, *extra])


def _peeled_command_words(reading, node):
    if node.kind not in ("command", "redirected_statement"):
        return []
    if not reading.parsed.readable:
        return _unread_command_words(node)
    statement = bash_ast.statement_at(reading.parsed, node)
    if statement is None or statement.kind != "command":
        return []
    return command_after_wrappers(list(statement.words))


def _first_statement(reading, node):
    statement = bash_ast.statement_at(reading.parsed, node)
    if statement is not None:
        return statement
    for child in node.children:
        found = _first_statement(reading, child)
        if found is not None:
            return found
    return None


def _pipefail_at(reading, node):
    """Whether pipefail is on where the node starts. Text that cannot be read has no statements, so the state the
    reading started with stands for all of it."""
    if reading.states is None:
        return reading.start_pipefail
    statement = _first_statement(reading, node)
    if statement is None:
        return reading.start_pipefail
    return reading.states[statement.index]


def _heredoc_body_text(node):
    if node.kind != "redirected_statement":
        return None
    for child in node.children:
        if child.kind == "heredoc":
            for sub in child.children:
                if sub.kind == "heredoc_body":
                    return sub.text
    return None


def _pipeline_ends_in_cutter(node, reading):
    core = bash_ast.unwrap_node(node)
    if core.kind != "pipeline" or not core.children:
        return False
    last = bash_ast.unwrap_node(core.children[-1])
    if last.kind == "command":
        words = _peeled_command_words(reading, last)
        return bool(words and os.path.basename(words[0]) in OUTPUT_CUTTERS)
    if last.kind in ("compound_statement", "subshell"):
        inner = bash_ast.sequence_steps(last, reading.source_bytes)
        if not inner or inner[-1][2]:
            return False
        last_core = bash_ast.unwrap_node(inner[-1][1])
        if last_core.kind == "command":
            words = _peeled_command_words(reading, last_core)
            return bool(words and os.path.basename(words[0]) in OUTPUT_CUTTERS)
        return _pipeline_ends_in_cutter(inner[-1][1], reading)
    return False


def _node_exits_with_cutter(node, reading):
    core = bash_ast.unwrap_node(node)
    if core.kind == "ERROR":
        return not reading.start_pipefail and ERROR_PIPE_CUTTER.search(core.text) is not None
    if core.kind == "pipeline":
        return not _pipefail_at(reading, core) and _pipeline_ends_in_cutter(core, reading)
    if core.kind in ("compound_statement", "subshell", "else_clause", "elif_clause"):
        return _sequence_exits_with_cutter(bash_ast.sequence_steps(core, reading.source_bytes), reading)
    if core.kind in LOOP_KINDS:
        return any(_sequence_exits_with_cutter(bash_ast.sequence_steps(c, reading.source_bytes), reading)
                   for c in core.children if c.kind == "do_group")
    if core.kind == "if_statement":
        return any(_node_exits_with_cutter(c, reading) for c in core.children[1:])
    return False


def _sequence_exits_with_cutter(steps, reading):
    for op, stmt, bg in reversed(steps):
        if bg:
            return False
        if _node_exits_with_cutter(stmt, reading):
            return True
        if op != "&&":
            break
    return False


def _nested_commits(nested, depth):
    parsed = bash_ast.read_command(nested)
    if parsed.root is None:
        return False
    reading = _Reading(parsed, bash_ast.encode_source(nested), False, None)
    return _node_commits(parsed.root, reading, depth - 1)


def _words_commit(words):
    return any(git_subcommand(words[s:]) == "commit" for s in git_call_starts(words))


def _node_commits(node, reading, depth):
    if node.kind in ("command_substitution", "process_substitution", "case_statement", "heredoc"):
        return False
    if node.kind == "ERROR":
        return UNCLOSED_GIT_COMMIT.search(node.text) is not None
    if (not reading.parsed.readable and node.kind in ("subshell", "arithmetic_expansion")
            and UNCLOSED_GIT_COMMIT.search(node.text)):
        return True
    core = bash_ast.unwrap_node(node)
    if core.kind == "command":
        words = _peeled_command_words(reading, node)
        if _words_commit(words):
            return True
        nested = nested_code_text(words) if depth > 0 else None
        return nested is not None and _nested_commits(nested, depth)
    children = core.children[1:] if core.kind == "if_statement" else core.children
    return any(_node_commits(child, reading, depth) for child in children)


def _check_nested_code(node, reading, depth):
    if depth <= 0 or node.kind in ("command_substitution", "process_substitution"):
        return False
    heredoc, core = _heredoc_body_text(node), bash_ast.unwrap_node(node)
    if core.kind == "command":
        words = _peeled_command_words(reading, node)
        pipefail = _pipefail_at(reading, node)
        nested = nested_code_text(words)
        if nested is not None:
            start = nested_pipefail_start(words, pipefail)
            if has_masked_commit(nested, start, depth - 1):
                return True
        return heredoc is not None and bool(words) and os.path.basename(words[0]) in SHELL_NAMES and has_masked_commit(
            heredoc, pipefail, depth - 1
        )
    return any(_check_nested_code(child, reading, depth) for child in core.children)


def _check_node_internal(node, reading, depth):
    if _check_nested_code(node, reading, depth):
        return True
    core = bash_ast.unwrap_node(node)
    if core.kind in ("list", "compound_statement", "subshell", "do_group", "else_clause", "elif_clause"):
        steps = bash_ast.sequence_steps(core, reading.source_bytes)
        if len(steps) == 1 and bash_ast.unwrap_node(steps[0][1]) is core:
            return any(_check_node_internal(child, reading, depth) for child in core.children)
        return _check_sequence(steps, reading, depth)
    if core.kind in LOOP_KINDS:
        return any(_check_node_internal(c, reading, depth) for c in core.children if c.kind == "do_group")
    if core.kind == "if_statement":
        return any(_check_node_internal(c, reading, depth) for c in core.children[1:])
    if core.kind == "ERROR":
        return not reading.start_pipefail and ERROR_PIPE_CUTTER.search(core.text) is not None
    if core.kind == "pipeline":
        return any(_check_node_internal(c, reading, depth) for c in core.children)
    return False


def _broken_list_masks_later_commit(stmt, later_steps, reading, depth):
    if reading.parsed.readable or stmt.kind != "list" or not stmt.children:
        return False
    head_node = stmt.children[0]
    if not _node_exits_with_cutter(head_node, reading):
        return False
    has_and = b"&&" in reading.source_bytes[head_node.end:stmt.end]
    has_close = b")" in reading.source_bytes[stmt.end:]
    return has_and and has_close and any(_node_commits(s, reading, depth) for _, s, _ in later_steps)


def _following_steps_commit(stmt, later_steps, reading, depth):
    prev_end = stmt.end
    saw_error = False
    for next_op, next_stmt, next_bg in later_steps:
        if next_stmt.kind in ("ERROR", "variable_name", "word"):
            saw_error = True
        if next_op != "&&":
            between = reading.source_bytes[prev_end:next_stmt.start].rstrip()
            if not reading.parsed.readable and (between.endswith(b"&&") or saw_error):
                if _node_commits(next_stmt, reading, depth):
                    return True
                prev_end = next_stmt.end
                continue
            return False
        if bash_ast.unwrap_node(next_stmt).kind == "case_statement":
            return False
        if _node_commits(next_stmt, reading, depth):
            return True
        if next_bg:
            return False
        prev_end = next_stmt.end
    return False


def _check_sequence(steps, reading, depth):
    for idx, (_op, stmt, bg) in enumerate(steps):
        if _check_node_internal(stmt, reading, depth):
            return True
        if bg:
            continue
        if not _node_exits_with_cutter(stmt, reading):
            if _broken_list_masks_later_commit(stmt, steps[idx + 1:], reading, depth):
                return True
            continue
        if _following_steps_commit(stmt, steps[idx + 1:], reading, depth):
            return True
    return False


def has_masked_commit(command, pipefail=False, depth=NESTED_CODE_DEPTH):
    """True when a step whose pipeline ends in tail or head, with pipefail off, has a later `git commit` step that runs
    only after its success, in the command or in shell text it hands on (down to `depth` levels). Text that cannot be
    read is walked as far as its partial tree goes, with pipefail read as `pipefail` throughout; with no tree, the
    answer is False."""
    parsed = bash_ast.read_command(command)
    if parsed.root is None:
        return False
    states = None
    if parsed.readable:
        states = command_words.pipefail_states(parsed, pipefail)
    reading = _Reading(parsed, bash_ast.encode_source(command), pipefail, states)
    return _check_sequence(bash_ast.sequence_steps(parsed.root, reading.source_bytes), reading, depth)
