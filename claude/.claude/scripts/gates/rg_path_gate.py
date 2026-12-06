#!/usr/bin/env python3
"""PreToolUse hook on Bash: rewrite or deny an `rg` call that has no path and no piped input.

When the command has no comments or heredocs and every step parses cleanly, each hanging `rg` step gets `.` appended
through `updatedInput` with no `permissionDecision`, so Claude Code's normal permission flow still judges the rewritten
command. Any hanging command that cannot be rewritten safely (subshells, comments, heredocs, dangling options) is
denied, with the command to run instead when that command would not hang.

The Bash tool gives a command a stdin that is not a terminal. ripgrep then searches stdin and waits until the
timeout. A step that is fed by a pipe (`cmd | rg foo`) or by a `<` redirection reads that input on purpose and passes.
`rg foo | head` has rg first in its pipeline, so it hangs too. The gate is fail-open: a command the shared parser
cannot trust exits 0 with no output, and a crash in the check exits 0 after a report on
stderr; a broken import exits 1, which also lets the call run.
"""

import json
import os
import shlex
import sys

_SCRIPT_DIR = os.path.dirname(os.path.realpath(__file__))
sys.path[:0] = [os.path.join(os.path.dirname(_SCRIPT_DIR), "lib")]
import gate_refusal
from shell_command import (
    split_command_steps,
    without_assignments,
)
from shell_options import parse_piped_commands
from shell_statements import shell_code

# rg options that take a value; `--opt=value` is one word and needs no entry.
VALUE_SHORT_OPTIONS = set("efEmjgdtTABCMr")
VALUE_LONG_OPTIONS = {
    "--regexp",
    "--file",
    "--encoding",
    "--max-count",
    "--threads",
    "--glob",
    "--max-depth",
    "--type",
    "--type-not",
    "--after-context",
    "--before-context",
    "--context",
    "--max-columns",
    "--replace",
    "--pre",
    "--pre-glob",
    "--dfa-size-limit",
    "--engine",
    "--regex-size-limit",
    "--iglob",
    "--ignore-file",
    "--max-filesize",
    "--type-add",
    "--type-clear",
    "--color",
    "--colors",
    "--context-separator",
    "--field-context-separator",
    "--field-match-separator",
    "--hostname-bin",
    "--hyperlink-format",
    "--path-separator",
    "--sort",
    "--sortr",
    "--generate",
}
PATTERN_SHORT_OPTIONS = set("ef")
PATTERN_LONG_OPTIONS = {"--regexp", "--file"}
# Options after which rg searches no input at all, or the working directory.
NO_SEARCH_OPTIONS = {"--files", "--type-list", "--help", "-h", "--version", "-V", "--generate", "--pcre2-version"}
REWRITABLE_OPERATORS = {"", ";", "&&", "||", "|"}

REASON_NO_FIX = (
    "`rg` with no path searches stdin, and the Bash tool's stdin never closes, so it hangs until the "
    "timeout. Pass the path."
)
REASON = REASON_NO_FIX + " Run this instead: {fixed}"


def is_rg(word):
    return word == "rg" or word.endswith("/rg")


def positional_count_and_flags(arguments):
    """(positional words, whether -e/-f/--regexp/--file gave the pattern, whether a no-search option is present)."""
    positionals = []
    has_pattern_option = False
    has_no_search = False
    index = 0
    while index < len(arguments):
        word = arguments[index]
        index += 1
        if word == "--":
            positionals.extend(arguments[index:])
            break
        if word.split("=", 1)[0] in NO_SEARCH_OPTIONS:
            has_no_search = True
        if word.startswith("--"):
            name = word.split("=", 1)[0]
            has_pattern_option = has_pattern_option or name in PATTERN_LONG_OPTIONS
            if "=" not in word and name in VALUE_LONG_OPTIONS:
                index += 1
            continue
        if word.startswith("-") and len(word) > 1:
            for position, letter in enumerate(word[1:], start=1):
                if letter not in VALUE_SHORT_OPTIONS:
                    continue
                has_pattern_option = has_pattern_option or letter in PATTERN_SHORT_OPTIONS
                if position == len(word) - 1:
                    index += 1
                break
            continue
        positionals.append(word)
    return positionals, has_pattern_option, has_no_search


def rg_without_path(words):
    """True when the simple command's words are an rg call that would search stdin."""
    words = without_assignments(words)
    if not words or not is_rg(words[0]):
        return False
    positionals, has_pattern_option, has_no_search = positional_count_and_flags(words[1:])
    if has_no_search:
        return False
    paths = positionals if has_pattern_option else positionals[1:]
    return not paths


def is_hanging_command(words, redirections, piped):
    """True when one parsed simple command is a non-piped, non-redirected `rg` with no path."""
    if piped:
        return False
    reads_input_file = any("<" in redirect_op for redirect_op, _target in redirections)
    return not reads_input_file and rg_without_path(words)


def hanging_rg(command):
    """The words of the first rg call in the command that would hang, or None."""
    joined = shell_code(command)
    for operator, step in split_command_steps(joined):
        if operator == "|":
            continue
        try:
            piped_commands = parse_piped_commands(step)
        except ValueError:
            continue
        for words, redirections, piped in piped_commands:
            if is_hanging_command(words, redirections, piped):
                return without_assignments(words)
    return None


def _rewrite_step(operator, step_text):
    """Return (rewritten_text, changed) for one step, or None if the step cannot be rewritten safely."""
    stripped = step_text.strip()
    if operator not in REWRITABLE_OPERATORS or not stripped:
        return None
    try:
        piped_commands = parse_piped_commands(stripped)
    except ValueError:
        return None
    if len(piped_commands) != 1:
        return None
    words, redirections, piped = piped_commands[0]
    if any(target == "" for _op, target in redirections):
        return None
    if is_hanging_command(words, redirections, piped or operator == "|"):
        return stripped + " .", True
    return stripped, False


def _join_steps(rebuilt):
    parts = []
    for operator, step_text in rebuilt:
        if not parts:
            parts.append(step_text)
        elif operator == ";":
            parts[-1] = parts[-1] + ";"
            parts.append(step_text)
        else:
            parts.append(f"{operator} {step_text}")
    return " ".join(parts)


def rewrite_hanging_rg(command):
    """Rewrite each hanging `rg` step in a plain chain/pipeline by appending `.`, or None if unsafe to rewrite."""
    joined = shell_code(command)
    if joined.strip() != command.strip() or "\n" in command.strip():
        return None
    steps = split_command_steps(joined.strip())
    if not steps:
        return None
    rebuilt = []
    changed = False
    for operator, step_text in steps:
        step_result = _rewrite_step(operator, step_text)
        if step_result is None:
            return None
        rewritten_text, step_changed = step_result
        changed = changed or step_changed
        rebuilt.append((operator, rewritten_text))
    if not changed:
        return None
    updated = command.rstrip() + " ." if len(rebuilt) == 1 else _join_steps(rebuilt)
    return None if hanging_rg(updated) is not None else updated


def decision(tool_input, command, words):
    """The hook output for a hanging rg call: an updatedInput rewrite with no permissionDecision, or a deny naming the
    fixed command when that command would not hang."""
    rewritten = rewrite_hanging_rg(command)
    if rewritten is not None:
        return {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "updatedInput": {**tool_input, "command": rewritten},
            }
        }
    fixed = shlex.join([*words, "."])
    reason = REASON_NO_FIX if hanging_rg(fixed) is not None else REASON.format(fixed=fixed)
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": gate_refusal.refusal_reason(reason),
        }
    }


def main():
    try:
        payload = json.loads(sys.stdin.read())
        tool_input = payload.get("tool_input") or {}
        command = tool_input.get("command")
        if os.environ.get("CLAUDE_SKIP_HOOKS") or not isinstance(command, str) or "rg" not in command:
            sys.exit(0)
        words = hanging_rg(command)
        if words is not None:
            sys.stdout.write(json.dumps(decision(tool_input, command, words)))
    except Exception as error:
        # Fail-open: a crash never blocks the call, but it is reported.
        sys.stderr.write(f"rg_path_gate: crashed, call allowed unchecked: {error!r}\n")
    sys.exit(0)


if __name__ == "__main__":
    main()
