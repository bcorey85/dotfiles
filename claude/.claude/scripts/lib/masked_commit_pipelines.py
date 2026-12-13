"""masked_commit_pipelines.py: whether a `git commit` runs only after the success of a pipeline into tail or head, with
pipefail off. Walks `lib/bash_ast.py` (tree-sitter-bash) AST nodes and reads their words through `read_command`."""
import os
import re
import typing

import bash_ast
import shell_pipelines
from bash_ast_words import command_words
from git_commit_calls import git_call_starts
from shell_command import command_after_wrappers, git_subcommand, nested_code_text
from shell_steps import legacy_runs_only_after_success, step_parts

OUTPUT_CUTTERS = frozenset({"tail", "head"})
NESTED_CODE_DEPTH = 3
UNCLOSED_GIT_COMMIT = re.compile(r"\bgit\b[^\n;&|]*\bcommit\b(?!-)")
LOOP_KINDS = frozenset({"for_statement", "c_style_for_statement", "while_statement", "until_statement"})
SHELL_NAMES = frozenset({"bash", "sh", "zsh", "dash", "ksh"})


class _Reading(typing.NamedTuple):
    parsed: bash_ast.ParsedCommand
    source_bytes: bytes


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
    words, _raw = command_words(node)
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


def _node_exits_with_cutter(node, reading, pipefail):
    core = bash_ast.unwrap_node(node)
    if core.kind == "pipeline":
        return not pipefail and _pipeline_ends_in_cutter(core, reading)
    if core.kind in ("compound_statement", "subshell", "else_clause", "elif_clause"):
        return _sequence_exits_with_cutter(bash_ast.sequence_steps(core, reading.source_bytes), reading, pipefail)
    if core.kind in LOOP_KINDS:
        return any(_sequence_exits_with_cutter(bash_ast.sequence_steps(c, reading.source_bytes), reading, pipefail)
                   for c in core.children if c.kind == "do_group")
    if core.kind == "if_statement":
        return any(_node_exits_with_cutter(c, reading, pipefail) for c in core.children[1:])
    return False


def _pipefail_states_for_steps(steps, start_pipefail, reading):
    states, current = [], start_pipefail
    for _op, stmt, _bg in steps:
        states.append(current)
        core = bash_ast.unwrap_node(stmt)
        targets = [core] if core.kind == "command" else (
            [bash_ast.unwrap_node(s) for _, s, _ in bash_ast.sequence_steps(core, b"")]
            if core.kind == "compound_statement" else []
        )
        for target in targets:
            if target.kind == "command":
                setting = shell_pipelines.pipefail_setting(_peeled_command_words(reading, target))
                if setting is not None:
                    current = setting
    return states


def _sequence_exits_with_cutter(steps, reading, start_pipefail):
    if not steps:
        return False
    states = _pipefail_states_for_steps(steps, start_pipefail, reading)
    for idx in range(len(steps) - 1, -1, -1):
        op, stmt, bg = steps[idx]
        if bg:
            return False
        if _node_exits_with_cutter(stmt, reading, states[idx]):
            return True
        if op != "&&":
            break
    return False


def _nested_commits(nested, depth):
    parsed = bash_ast.read_command(nested)
    if parsed.root is None:
        return False
    reading = _Reading(parsed, bash_ast.encode_source(nested))
    return _node_commits(parsed.root, reading, depth - 1)


def _words_commit(words):
    return any(git_subcommand(words[s:]) == "commit" for s in git_call_starts(words))


def _node_commits(node, reading, depth):
    if node.kind in ("command_substitution", "process_substitution", "case_statement", "heredoc"):
        return False
    if node.kind == "ERROR":
        return UNCLOSED_GIT_COMMIT.search(node.text) is not None
    core = bash_ast.unwrap_node(node)
    if core.kind == "command":
        words = _peeled_command_words(reading, node)
        if _words_commit(words):
            return True
        nested = nested_code_text(words) if depth > 0 else None
        return nested is not None and _nested_commits(nested, depth)
    children = core.children[1:] if core.kind == "if_statement" else core.children
    return any(_node_commits(child, reading, depth) for child in children)


def _check_nested_code(node, reading, pipefail, depth):
    if depth <= 0 or node.kind in ("command_substitution", "process_substitution"):
        return False
    heredoc, core = _heredoc_body_text(node), bash_ast.unwrap_node(node)
    if core.kind == "command":
        words = _peeled_command_words(reading, node)
        nested = nested_code_text(words)
        if nested is not None:
            start = shell_pipelines.nested_pipefail_start(words, pipefail)
            if has_masked_commit(nested, start, depth - 1):
                return True
        return heredoc is not None and bool(words) and os.path.basename(words[0]) in SHELL_NAMES and has_masked_commit(
            heredoc, pipefail, depth - 1
        )
    return any(_check_nested_code(child, reading, pipefail, depth) for child in core.children)


def _check_node_internal(node, reading, pipefail, depth):
    if _check_nested_code(node, reading, pipefail, depth):
        return True
    core = bash_ast.unwrap_node(node)
    if core.kind in ("list", "compound_statement", "subshell", "do_group", "else_clause", "elif_clause"):
        return _check_sequence(bash_ast.sequence_steps(core, reading.source_bytes), reading, pipefail, depth)
    if core.kind in LOOP_KINDS:
        return any(
            _check_node_internal(c, reading, pipefail, depth)
            for c in core.children if c.kind == "do_group"
        )
    if core.kind == "if_statement":
        return any(_check_node_internal(c, reading, pipefail, depth) for c in core.children[1:])
    if core.kind == "pipeline":
        return any(_check_node_internal(c, reading, pipefail, depth) for c in core.children)
    return False


def _check_sequence(steps, reading, start_pipefail, depth):
    states = _pipefail_states_for_steps(steps, start_pipefail, reading)
    for idx, (_op, stmt, bg) in enumerate(steps):
        pf = states[idx]
        if _check_node_internal(stmt, reading, pf, depth):
            return True
        if bg or not _node_exits_with_cutter(stmt, reading, pf):
            continue
        for next_op, next_stmt, next_bg in steps[idx + 1:]:
            if next_op != "&&" or bash_ast.unwrap_node(next_stmt).kind == "case_statement":
                break
            if _node_commits(next_stmt, reading, depth):
                return True
            if next_bg:
                break
    return False


def _fallback_has_masked_commit(command, pipefail, depth):
    steps = shell_pipelines.command_steps(command)
    states = shell_pipelines.legacy_pipefail_states(steps, pipefail)
    commit_indexes = []
    for i, (_op, text) in enumerate(steps):
        words = shell_pipelines.command_words(step_parts(text)[0])
        if _words_commit(words):
            commit_indexes.append(i)
        elif (
            depth > 0
            and (nested := nested_code_text(words)) is not None
            and has_masked_commit(nested, shell_pipelines.nested_pipefail_start(words, states[i]), depth - 1)
        ):
            return True
    for i in range(len(steps)):
        last = shell_pipelines.last_stage_words(steps, i)
        if not states[i] and last and os.path.basename(last[0]) in OUTPUT_CUTTERS:
            later = [ci for ci in commit_indexes if ci > i]
            if later and legacy_runs_only_after_success(steps[i:], 0, later[0] - i):
                return True
    return False


def has_masked_commit(command, pipefail=False, depth=NESTED_CODE_DEPTH):
    """True when a step whose pipeline ends in tail or head, with pipefail off, has a later `git commit` step that runs
    only after its success, in the command or in shell text it hands on (down to `depth` levels)."""
    parsed = bash_ast.read_command(command)
    if not parsed.readable:
        return _fallback_has_masked_commit(command, pipefail, depth)
    reading = _Reading(parsed, bash_ast.encode_source(command))
    return _check_sequence(bash_ast.sequence_steps(parsed.root, reading.source_bytes), reading, pipefail, depth)
