"""masked_commit_pipelines.py: whether a `git commit` runs only after the success of a pipeline into tail or head, with
pipefail off. Walks `lib/bash_ast.py` (tree-sitter-bash) AST nodes."""
import os
import re

import bash_ast
import shell_pipelines
from git_commit_calls import git_call_starts
from shell_command import command_after_wrappers, git_subcommand, nested_code_text
from shell_steps import runs_only_after_success, step_parts

OUTPUT_CUTTERS = frozenset({"tail", "head"})
NESTED_CODE_DEPTH = 3
UNCLOSED_GIT_COMMIT = re.compile(r"\bgit\b[^\n;&|]*\bcommit\b(?!-)")
LOOP_KINDS = frozenset({"for_statement", "c_style_for_statement", "while_statement", "until_statement"})
SHELL_NAMES = frozenset({"bash", "sh", "zsh", "dash", "ksh"})


def _unwrap_node(node):
    while node.kind in ("redirected_statement", "negated_command"):
        inner = [c for c in node.children if c.kind not in ("redirect", "heredoc")]
        if not inner:
            break
        node = inner[0]
    return node


def _peeled_command_words(node):
    extra = []
    if node.kind == "redirected_statement":
        for child in node.children:
            if child.kind == "redirect":
                dests = [c for c in child.children if c.field == "destination"]
                extra.extend(bash_ast.unquote_word(t) for t in dests[1:])
        node = _unwrap_node(node)
    if node.kind != "command":
        return []
    words, _raw = bash_ast._command_words(node)
    return command_after_wrappers([*words, *extra])


def _heredoc_body_text(node):
    if node.kind != "redirected_statement":
        return None
    for child in node.children:
        if child.kind == "heredoc":
            for sub in child.children:
                if sub.kind == "heredoc_body":
                    return sub.text
    return None


def _is_backgrounded(node, source_bytes, limit_end):
    tail = source_bytes[node.end:limit_end].decode("utf-8", errors="replace").lstrip()
    return tail.startswith("&") and not tail.startswith("&&")


def _wrap_trailing_redirects(node, right_items):
    extra = tuple(c for c in node.children if c.kind in ("redirect", "heredoc"))
    if node.kind != "redirected_statement" or not extra:
        return right_items
    op, last = right_items[-1]
    wrapped = bash_ast.BashNode("redirected_statement", last.start, node.end, last.text, "", (last, *extra))
    return [*right_items[:-1], (op, wrapped)]


def _flatten_list(node, source_bytes):
    core = _unwrap_node(node)
    if core.kind == "pipeline" and core.children and _unwrap_node(core.children[0]).kind == "list":
        head = _flatten_list(core.children[0], source_bytes)
        op, last = head[-1]
        rebuilt = bash_ast.BashNode("pipeline", last.start, core.end, core.text, "", (last, *core.children[1:]))
        return [*head[:-1], (op, rebuilt)]
    non_comments = [c for c in core.children if c.kind != "comment"]
    if core.kind == "list" and len(non_comments) == 2:
        left, right = non_comments
        raw_op = source_bytes[left.end:right.start].decode("utf-8", errors="replace").strip()
        op = raw_op.split()[0] if raw_op else ""
        left_items = _flatten_list(left, source_bytes)
        right_items = _wrap_trailing_redirects(node, _flatten_list(right, source_bytes))
        return [*left_items, (op or right_items[0][0], right_items[0][1]), *right_items[1:]]
    return [("", node)]


def _sequence_steps(container, source_bytes):
    if container.kind == "list":
        flat = _flatten_list(container, source_bytes)
        result = []
        for i, (op, item) in enumerate(flat):
            limit = flat[i + 1][1].start if i + 1 < len(flat) else container.end
            result.append((op if i > 0 else "", item, _is_backgrounded(item, source_bytes, limit)))
        return result
    steps = []
    children = [c for c in container.children if c.kind not in ("comment", "redirect", "heredoc")]
    for idx, child in enumerate(children):
        next_start = children[idx + 1].start if idx + 1 < len(children) else container.end
        if _unwrap_node(child).kind == "list":
            flat = _flatten_list(child, source_bytes)
            for i, (op, item) in enumerate(flat):
                limit = flat[i + 1][1].start if i + 1 < len(flat) else next_start
                step_op = op if i > 0 else (";" if idx > 0 else "")
                steps.append((step_op, item, _is_backgrounded(item, source_bytes, limit)))
        else:
            steps.append((";" if idx > 0 else "", child, _is_backgrounded(child, source_bytes, next_start)))
    return steps


def _pipeline_ends_in_cutter(node, source_bytes):
    core = _unwrap_node(node)
    if core.kind != "pipeline" or not core.children:
        return False
    last = _unwrap_node(core.children[-1])
    if last.kind == "command":
        words = _peeled_command_words(last)
        return bool(words and os.path.basename(words[0]) in OUTPUT_CUTTERS)
    if last.kind in ("compound_statement", "subshell"):
        inner = _sequence_steps(last, source_bytes)
        if not inner or inner[-1][2]:
            return False
        last_core = _unwrap_node(inner[-1][1])
        if last_core.kind == "command":
            words = _peeled_command_words(last_core)
            return bool(words and os.path.basename(words[0]) in OUTPUT_CUTTERS)
        return _pipeline_ends_in_cutter(inner[-1][1], source_bytes)
    return False


def _node_exits_with_cutter(node, source_bytes, pipefail):
    core = _unwrap_node(node)
    if core.kind == "pipeline":
        return not pipefail and _pipeline_ends_in_cutter(core, source_bytes)
    if core.kind in ("compound_statement", "subshell", "else_clause", "elif_clause"):
        return _sequence_exits_with_cutter(_sequence_steps(core, source_bytes), source_bytes, pipefail)
    if core.kind in LOOP_KINDS:
        return any(_sequence_exits_with_cutter(_sequence_steps(c, source_bytes), source_bytes, pipefail)
                   for c in core.children if c.kind == "do_group")
    if core.kind == "if_statement":
        return any(_node_exits_with_cutter(c, source_bytes, pipefail) for c in core.children[1:])
    return False


def _pipefail_states_for_steps(steps, start_pipefail):
    states, current = [], start_pipefail
    for _op, stmt, _bg in steps:
        states.append(current)
        core = _unwrap_node(stmt)
        targets = [core] if core.kind == "command" else (
            [_unwrap_node(s) for _, s, _ in _sequence_steps(core, b"")] if core.kind == "compound_statement" else []
        )
        for target in targets:
            if target.kind == "command":
                setting = shell_pipelines.pipefail_setting(_peeled_command_words(target))
                if setting is not None:
                    current = setting
    return states


def _sequence_exits_with_cutter(steps, source_bytes, start_pipefail):
    if not steps:
        return False
    states = _pipefail_states_for_steps(steps, start_pipefail)
    for idx in range(len(steps) - 1, -1, -1):
        op, stmt, bg = steps[idx]
        if bg:
            return False
        if _node_exits_with_cutter(stmt, source_bytes, states[idx]):
            return True
        if op != "&&":
            break
    return False


def _node_commits(node, depth):
    if node.kind in ("command_substitution", "process_substitution", "case_statement", "heredoc"):
        return False
    if node.kind == "ERROR":
        return UNCLOSED_GIT_COMMIT.search(node.text) is not None
    core = _unwrap_node(node)
    if core.kind == "command":
        words = _peeled_command_words(node)
        if any(git_subcommand(words[s:]) == "commit" for s in git_call_starts(words)):
            return True
        nested = nested_code_text(words) if depth > 0 else None
        if nested is not None:
            nested_root = bash_ast.parse_bash(nested)
            return nested_root is not None and _node_commits(nested_root, depth - 1)
        return False
    children = core.children[1:] if core.kind == "if_statement" else core.children
    return any(_node_commits(child, depth) for child in children)


def _check_nested_code(node, pipefail, depth):
    if depth <= 0 or node.kind in ("command_substitution", "process_substitution"):
        return False
    heredoc, core = _heredoc_body_text(node), _unwrap_node(node)
    if core.kind == "command":
        words = _peeled_command_words(node)
        nested = nested_code_text(words)
        if nested is not None:
            start = shell_pipelines.nested_pipefail_start(words, pipefail)
            if has_masked_commit(nested, start, depth - 1):
                return True
        return heredoc is not None and bool(words) and os.path.basename(words[0]) in SHELL_NAMES and has_masked_commit(
            heredoc, pipefail, depth - 1
        )
    return any(_check_nested_code(child, pipefail, depth) for child in core.children)


def _check_node_internal(node, source_bytes, pipefail, depth):
    if _check_nested_code(node, pipefail, depth):
        return True
    core = _unwrap_node(node)
    if core.kind in ("list", "compound_statement", "subshell", "do_group", "else_clause", "elif_clause"):
        return _check_sequence(_sequence_steps(core, source_bytes), source_bytes, pipefail, depth)
    if core.kind in LOOP_KINDS:
        return any(
            _check_node_internal(c, source_bytes, pipefail, depth)
            for c in core.children if c.kind == "do_group"
        )
    if core.kind == "if_statement":
        return any(_check_node_internal(c, source_bytes, pipefail, depth) for c in core.children[1:])
    if core.kind == "pipeline":
        return any(_check_node_internal(c, source_bytes, pipefail, depth) for c in core.children)
    return False


def _check_sequence(steps, source_bytes, start_pipefail, depth):
    states = _pipefail_states_for_steps(steps, start_pipefail)
    for idx, (_op, stmt, bg) in enumerate(steps):
        pf = states[idx]
        if _check_node_internal(stmt, source_bytes, pf, depth):
            return True
        if bg or not _node_exits_with_cutter(stmt, source_bytes, pf):
            continue
        for next_op, next_stmt, next_bg in steps[idx + 1:]:
            if next_op != "&&" or _unwrap_node(next_stmt).kind == "case_statement":
                break
            if _node_commits(next_stmt, depth):
                return True
            if next_bg:
                break
    return False


def _fallback_has_masked_commit(command, pipefail, depth):
    steps = shell_pipelines.command_steps(command)
    states = shell_pipelines.pipefail_states(steps, pipefail)
    commit_indexes = []
    for i, (_op, text) in enumerate(steps):
        words = shell_pipelines.command_words(step_parts(text)[0])
        if any(git_subcommand(words[s:]) == "commit" for s in git_call_starts(words)):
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
            if later and runs_only_after_success(steps[i:], 0, later[0] - i):
                return True
    return False


def has_masked_commit(command, pipefail=False, depth=NESTED_CODE_DEPTH):
    """True when a step whose pipeline ends in tail or head, with pipefail off, has a later `git commit` step that runs
    only after its success, in the command or in shell text it hands on (down to `depth` levels)."""
    source_bytes = (command if command.endswith("\n") else command + "\n").encode("utf-8", errors="replace")
    root = bash_ast.parse_bash(command)
    if root is None or bash_ast.has_error(root):
        return _fallback_has_masked_commit(command, pipefail, depth)
    return _check_sequence(_sequence_steps(root, source_bytes), source_bytes, pipefail, depth)
