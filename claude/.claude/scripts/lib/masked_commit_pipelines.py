"""masked_commit_pipelines.py: whether a `git commit` runs only after the success of a pipeline into tail or head, with
pipefail off. The pipeline takes tail's or head's exit code, so the commit runs even when the command before the pipe
failed.
Owner of that rule. Import it; never read it a second way.

Walks `lib/bash_ast.py` (tree-sitter-bash) AST nodes for pipelines, lists, subshells, brace groups, compound loops/ifs,
and nested shell invocations (`bash -c`, `eval`, `ssh`, shell heredocs)."""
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
COMPOUND_PASSTHROUGH_KINDS = frozenset({
    "for_statement",
    "c_style_for_statement",
    "while_statement",
    "until_statement",
    "if_statement",
    "compound_statement",
    "subshell",
})


def _unwrap_node(node):
    """Peel redirected_statement and negated_command wrappers down to the core command/group node."""
    while node.kind in ("redirected_statement", "negated_command"):
        inner = [c for c in node.children if c.kind not in ("redirect", "heredoc")]
        if not inner:
            break
        node = inner[0]
    return node


def _peeled_command_words(node):
    """Return unquoted words of a `command` node (including trailing redirect args), peeled of wrappers."""
    extra = []
    if node.kind == "redirected_statement":
        for child in node.children:
            if child.kind == "redirect":
                dests = [c for c in child.children if c.field == "destination"]
                for trailing in dests[1:]:
                    extra.append(bash_ast.unquote_word(trailing))
        node = _unwrap_node(node)
    if node.kind != "command":
        return []
    words, _raw = bash_ast._command_words(node)
    return command_after_wrappers([*words, *extra])


def _heredoc_body_text(node):
    """Return the body text of a heredoc child on a redirected_statement, or None."""
    if node.kind != "redirected_statement":
        return None
    for child in node.children:
        if child.kind == "heredoc":
            for sub in child.children:
                if sub.kind == "heredoc_body":
                    return sub.text
    return None


def _is_backgrounded(node, source_bytes, limit_end):
    """True when `node` is terminated by a single `&` (not `&&`) before `limit_end`."""
    tail = source_bytes[node.end:limit_end].decode("utf-8", errors="replace").lstrip()
    return tail.startswith("&") and not tail.startswith("&&")


def _flatten_list(node, source_bytes):
    """Flatten a `list` binary tree (unwrapping redirected_statement) into `[(operator, child_node), ...]`."""
    core = _unwrap_node(node)
    if core.kind == "pipeline" and core.children and _unwrap_node(core.children[0]).kind == "list":
        head_items = _flatten_list(core.children[0], source_bytes)
        last_op, last_node = head_items[-1]
        rebuilt = bash_ast.BashNode(
            kind="pipeline", start=last_node.start, end=core.end, text=core.text, field="",
            children=(last_node, *core.children[1:]),
        )
        return [*head_items[:-1], (last_op, rebuilt)]
    non_comments = [c for c in core.children if c.kind != "comment"]
    if core.kind == "list" and len(non_comments) == 2:
        left, right = non_comments
        raw_op = source_bytes[left.end:right.start].decode("utf-8", errors="replace").strip()
        op = raw_op.split()[0] if raw_op else ""
        left_items = _flatten_list(left, source_bytes)
        right_items = _flatten_list(right, source_bytes)
        first_op, first_node = right_items[0]
        # Attach trailing redirect arguments if `node` was a redirected_statement wrapping this list.
        if node.kind == "redirected_statement":
            right_last_op, right_last_node = right_items[-1]
            extra_redirects = tuple(c for c in node.children if c.kind in ("redirect", "heredoc"))
            if extra_redirects:
                wrapped = bash_ast.BashNode(
                    kind="redirected_statement",
                    start=right_last_node.start,
                    end=node.end,
                    text=right_last_node.text,
                    field="",
                    children=(right_last_node, *extra_redirects),
                )
                if len(right_items) == 1:
                    first_node = wrapped
                else:
                    right_items = [*right_items[:-1], (right_last_op, wrapped)]
        return [*left_items, (op or first_op, first_node), *right_items[1:]]
    return [("", node)]


def _sequence_steps(container, source_bytes):
    """Return `[(operator, node, backgrounded), ...]` for the statements inside a container node."""
    steps = []
    if container.kind == "list":
        flat = _flatten_list(container, source_bytes)
        for flat_idx, (op, item) in enumerate(flat):
            item_limit = flat[flat_idx + 1][1].start if flat_idx + 1 < len(flat) else container.end
            steps.append((op if flat_idx > 0 else "", item, _is_backgrounded(item, source_bytes, item_limit)))
        return steps
    children = [c for c in container.children if c.kind not in ("comment", "redirect", "heredoc")]
    for idx, child in enumerate(children):
        next_start = children[idx + 1].start if idx + 1 < len(children) else container.end
        core = _unwrap_node(child)
        if core.kind == "list":
            flat = _flatten_list(child, source_bytes)
            for flat_idx, (op, item) in enumerate(flat):
                item_limit = flat[flat_idx + 1][1].start if flat_idx + 1 < len(flat) else next_start
                steps.append((op if flat_idx > 0 else (";" if idx > 0 else ""), item,
                              _is_backgrounded(item, source_bytes, item_limit)))
        else:
            steps.append((";" if idx > 0 else "", child, _is_backgrounded(child, source_bytes, next_start)))
    return steps


def _pipeline_ends_in_cutter(node, source_bytes):
    """True when `node` is a pipeline whose final stage is tail or head."""
    core = _unwrap_node(node)
    if core.kind != "pipeline" or not core.children:
        return False
    last = _unwrap_node(core.children[-1])
    if last.kind == "command":
        words = _peeled_command_words(last)
        return bool(words and os.path.basename(words[0]) in OUTPUT_CUTTERS)
    if last.kind in ("compound_statement", "subshell"):
        inner_steps = _sequence_steps(last, source_bytes)
        if not inner_steps:
            return False
        _op, last_stmt, bg = inner_steps[-1]
        if bg:
            return False
        last_core = _unwrap_node(last_stmt)
        if last_core.kind == "command":
            words = _peeled_command_words(last_core)
            return bool(words and os.path.basename(words[0]) in OUTPUT_CUTTERS)
        return _pipeline_ends_in_cutter(last_stmt, source_bytes)
    return False


def _node_exits_with_cutter(node, source_bytes, pipefail):
    """True when `node`'s exit status can come from a tail/head pipeline with pipefail off."""
    core = _unwrap_node(node)
    if core.kind == "pipeline":
        return not pipefail and _pipeline_ends_in_cutter(core, source_bytes)
    if core.kind in ("compound_statement", "subshell"):
        return _sequence_exits_with_cutter(_sequence_steps(core, source_bytes), source_bytes, pipefail)
    if core.kind in ("for_statement", "c_style_for_statement", "while_statement", "until_statement"):
        for child in core.children:
            if child.kind == "do_group":
                return _sequence_exits_with_cutter(_sequence_steps(child, source_bytes), source_bytes, pipefail)
        return False
    if core.kind == "if_statement":
        body_children = [
            c for c in core.children
            if c.kind in ("else_clause", "elif_clause") or (c.field != "condition" and c.kind not in ("comment",))
        ]
        # The first non-comment child of if_statement is its condition; skip it.
        if len(core.children) >= 2:
            after_cond = core.children[1:]
            return any(_node_exits_with_cutter(c, source_bytes, pipefail) for c in after_cond)
        return any(_node_exits_with_cutter(c, source_bytes, pipefail) for c in body_children)
    if core.kind in ("else_clause", "elif_clause"):
        return _sequence_exits_with_cutter(_sequence_steps(core, source_bytes), source_bytes, pipefail)
    return False


def _sequence_exits_with_cutter(steps, source_bytes, start_pipefail):
    """True when the final &&-chain of `steps` contains a tail/head pipeline with pipefail off."""
    if not steps:
        return False
    # Track pipefail across steps to know state at each step.
    states = _pipefail_states_for_steps(steps, start_pipefail)
    # Walk backwards from the last step while chained by `&&` (and not backgrounded).
    idx = len(steps) - 1
    while idx >= 0:
        op, stmt, bg = steps[idx]
        if bg:
            return False
        if _node_exits_with_cutter(stmt, source_bytes, states[idx]):
            return True
        if op != "&&":
            break
        idx -= 1
    return False


def _pipefail_states_for_steps(steps, start_pipefail):
    """Compute pipefail bool before each step in `steps`."""
    states = []
    current = start_pipefail
    for _op, stmt, _bg in steps:
        states.append(current)
        core = _unwrap_node(stmt)
        if core.kind == "command":
            setting = shell_pipelines.pipefail_setting(_peeled_command_words(core))
            if setting is not None:
                current = setting
        elif core.kind == "compound_statement":
            # Braces do not save/restore pipefail; propagate changes.
            inner = _sequence_steps(core, b"")
            for _iop, istmt, _ibg in inner:
                icore = _unwrap_node(istmt)
                if icore.kind == "command":
                    setting = shell_pipelines.pipefail_setting(_peeled_command_words(icore))
                    if setting is not None:
                        current = setting
    return states


def _node_commits(node, depth):
    """True when `node` runs `git commit`, or hands on shell text (`depth - 1` more levels) that does."""
    if node.kind in ("command_substitution", "process_substitution", "case_statement", "heredoc"):
        return False
    if node.kind == "ERROR":
        return UNCLOSED_GIT_COMMIT.search(node.text) is not None
    core = _unwrap_node(node)
    if core.kind == "command":
        words = _peeled_command_words(node)
        for start in git_call_starts(words):
            if git_subcommand(words[start:]) == "commit":
                return True
        if depth > 0:
            nested = nested_code_text(words)
            if nested is not None:
                nested_root = bash_ast.parse_bash(nested)
                if nested_root is not None and _node_commits(nested_root, depth - 1):
                    return True
        return False
    if core.kind == "if_statement" and len(core.children) >= 2:
        return any(_node_commits(child, depth) for child in core.children[1:])
    return any(_node_commits(child, depth) for child in core.children)


def _check_nested_code(node, pipefail, depth):
    """True when a command inside `node` hands shell text (`-c`, `eval`, `ssh`, shell heredoc) with a masked commit."""
    if depth <= 0 or node.kind in ("command_substitution", "process_substitution"):
        return False
    heredoc = _heredoc_body_text(node)
    core = _unwrap_node(node)
    if core.kind == "command":
        words = _peeled_command_words(node)
        nested = nested_code_text(words)
        if nested is not None:
            start = shell_pipelines.nested_pipefail_start(words, pipefail)
            if has_masked_commit(nested, start, depth - 1):
                return True
        return (
            heredoc is not None
            and bool(words)
            and os.path.basename(words[0]) in ("bash", "sh", "zsh", "dash", "ksh")
            and has_masked_commit(heredoc, pipefail, depth - 1)
        )
    return any(_check_nested_code(child, pipefail, depth) for child in core.children)


def _check_sequence(steps, source_bytes, start_pipefail, depth):
    """True when any step in `steps` masks a later commit, or any nested body/code does."""
    states = _pipefail_states_for_steps(steps, start_pipefail)
    for idx, (_op, stmt, bg) in enumerate(steps):
        pf = states[idx]
        if _check_node_internal(stmt, source_bytes, pf, depth):
            return True
        if bg or not _node_exits_with_cutter(stmt, source_bytes, pf):
            continue
        # Scan forward through strictly `&&`-chained steps (excluding case_statement breaks).
        j = idx + 1
        while j < len(steps):
            next_op, next_stmt, next_bg = steps[j]
            if next_op != "&&":
                break
            next_core = _unwrap_node(next_stmt)
            if next_core.kind == "case_statement":
                break
            if _node_commits(next_stmt, depth):
                return True
            if next_bg:
                break
            j += 1
    return False


def _check_node_internal(node, source_bytes, pipefail, depth):
    """Recurse into compound bodies, subshells, and nested shell invocations."""
    if _check_nested_code(node, pipefail, depth):
        return True
    core = _unwrap_node(node)
    if core.kind in ("list", "compound_statement", "subshell", "do_group", "else_clause", "elif_clause"):
        return _check_sequence(_sequence_steps(core, source_bytes), source_bytes, pipefail, depth)
    if core.kind in ("for_statement", "c_style_for_statement", "while_statement", "until_statement"):
        for child in core.children:
            if child.kind == "do_group" and _check_node_internal(child, source_bytes, pipefail, depth):
                return True
        return False
    if core.kind == "if_statement":
        return any(_check_node_internal(child, source_bytes, pipefail, depth) for child in core.children[1:])
    if core.kind == "pipeline":
        return any(_check_node_internal(child, source_bytes, pipefail, depth) for child in core.children)
    return False


def _fallback_has_masked_commit(command, pipefail, depth):
    """Fallback for zsh-only syntax or unclosed quotes where tree-sitter-bash emits ERROR."""
    steps = shell_pipelines.command_steps(command)
    states = shell_pipelines.pipefail_states(steps, pipefail)
    commit_indexes = []
    for index, (_op, text) in enumerate(steps):
        words = shell_pipelines.command_words(step_parts(text)[0])
        if any(git_subcommand(words[s:]) == "commit" for s in git_call_starts(words)):
            commit_indexes.append(index)
        elif depth > 0:
            nested = nested_code_text(words)
            if nested is not None:
                start = shell_pipelines.nested_pipefail_start(words, states[index])
                if has_masked_commit(nested, start, depth - 1):
                    return True
    for index in range(len(steps)):
        if states[index]:
            continue
        last_words = shell_pipelines.last_stage_words(steps, index)
        if not last_words or os.path.basename(last_words[0]) not in OUTPUT_CUTTERS:
            continue
        later = [ci for ci in commit_indexes if ci > index]
        if later and runs_only_after_success(steps[index:], 0, later[0] - index):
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
