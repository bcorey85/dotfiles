#!/usr/bin/env python3
"""PreToolUse hook on Bash: block the inline interpreter runs that bash-safety-gate.sh blocks, with the way around.

The safety gate is generated and must not be edited, and its own block text names no other path, so agents retry
another inline form. This hook runs the gate's own interpreter-inline patterns through the system grep, as the gate
does, so it blocks what the gate blocks on each platform: macOS grep matches the rule across `|`, `;` and `&&` where
GNU grep stops at them. It matches them on the command with its quoted text blanked, as the gate does on a
command it judges read-only; on other commands the gate matches the raw text. So a quoted argument that names a
`-c` flag blocks nothing. It also blocks code fed on stdin to a bare interpreter (`python3 -`, a heredoc or
here-string, a pipe in, also into `manage.py shell`), which the gate also blocks. It blocks with text that says
what to do instead. An error while reading the input or judging the command exits 0 with no output; an error in
the scoped-run check is reported on stderr and the call goes on to the later answers.

The same hook also handles a test run that is not inside a memory-capped systemd scope (lib/memory_cap_scope.py) on a
machine that can run one: a command whose uncapped test steps are each a plain step whose program word is a test
runner, in any list, loop or pipe, is rewritten with the capped prefix added to each through updatedInput (other
tool_input keys kept), with no permission decision, so the normal permission flow still judges the rewritten command;
any other uncapped test command (wrapped, in a subshell, or a runner word only among arguments) is blocked with the
capped form to run. A full-suite test run in the foreground of a main
session (no agent_id, run_in_background not true) is blocked with the way to background it, never rewritten. A plain
runner step that the inline check matches is blocked, even when the auto-mode pilot lets it pass. Any other error there
passes the call. The answers come in this order: the inline block, the scoped-run block (a full suite while the
uncommitted change is one toolkit script and its test: scoped_run_deny_text(), any call), the foreground full-suite
block (background_deny_text()), the cap rewrite, then the cap block (DENY_TEXT). So an uncapped foreground full suite
in a chain gets the background text, unless the scoped-run block answers first.

The same hook also rewrites unquoted `grep`/`egrep`/`fgrep` `--include`, `--exclude`, and `--exclude-dir` glob flags
with single quotes through `updatedInput` (with no permission decision) so zsh passes the pattern to grep instead of
aborting with `no matches found`.
"""

import json
import os
import re
import subprocess
import sys
import time

sys.path[:0] = [os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "lib")]
import bash_ast
import command_words
import hook_input
import launched_command
import memory_cap_scope
import tool_call_flags

INLINE_FLAGS = r"-(c|e|r)|--?(eval|command)"
INLINE = rf"\b(python3?|node|perl|ruby|php)\b[^;|&]*\s({INLINE_FLAGS})\b"
# One word of INLINE's flags, matched as the gate matches them: case-insensitive.
INLINE_FLAG = re.compile(INLINE_FLAGS, re.I)
ALLOWED = (
    r"import\s+(json|sys|os\.path|pathlib|re|math|hashlib|base64|urllib|collections|struct|platform|sysconfig|"
    r"ast|tomllib?|configparser|csv|io|textwrap|shutil|tempfile|glob|fnmatch|copy|pprint|inspect|importlib|"
    r"pkg_resources|packaging|setuptools|distutils)|JSON\.(parse|stringify)|require\(|"
    r"console\.(log|error|warn|dir)|process\.(version|arch|platform|cwd)|Buffer\.(from|alloc)"
)
INTERPRETER_FAMILIES = launched_command.INTERPRETER_FAMILIES
INTERPRETER = launched_command.INTERPRETER
ROUTE = "Write the code to a script file in {place} with the Write tool, then run the file: "
GENERAL_PLACE = "your scratchpad directory"
TEXT = (
    ROUTE + "python3 <file>, node <file>, or python manage.py shell < <file>. "
    "Inline interpreter runs (python3 -c, node -e, perl -e, manage.py shell -c) and code fed on stdin to a bare "
    "interpreter (python3 -, python3 <<'EOF', cat file | python3) are blocked: do not retry another inline form. "
    "A script file may still read data on stdin (python3 <file> <<'EOF'). If the command holds no inline code, "
    "run the interpreter step as its own Bash call, apart from any later -c, -e or -r flag."
)


def deny_text(payload):
    """TEXT with the route naming the session's scratchpad folder when it exists, else the general words."""
    scratchpad = hook_input.existing_session_scratchpad(payload.get("transcript_path"), payload.get("session_id"))
    return TEXT.format(place=scratchpad or GENERAL_PLACE)


def grep(pattern, command):
    return subprocess.run(["grep", "-qiE", pattern], input=command + "\n", text=True).returncode == 0


def runs_stdin_code(command):
    parsed = bash_ast.read_command(command)
    if not parsed.readable:
        return False
    for statement in parsed.statements:
        words = list(statement.all_words)
        redirects = list(statement.redirect_pairs)
        if launched_command.reads_code_from_stdin(words, redirects, bash_ast.is_piped(statement)):
            return True
        if (
            statement.heredocs
            and not launched_command.reads_heredoc_as_data(words, redirects)
            and any(runs_stdin_code(heredoc.body) for heredoc in statement.heredocs)
        ):
            return True
    return False


def _blank_spans(text, spans):
    chars = list(text)
    for span in spans:
        for index in range(max(0, span.start), min(len(chars), span.end)):
            chars[index] = "_"
    return "".join(chars)


def without_quoted_text(parsed):
    """The command with every character inside quotes, escapes and comments replaced by `_`, so a `-c` inside a
    quoted argument or comment is not read as an interpreter flag."""
    spans = (*bash_ast.quoted_spans(parsed), *parsed.comments)
    return _blank_spans(parsed.text, spans)


def flags_before_script_run_inline_code(parsed):
    """True when an interpreter's options before its script file hold an inline-code flag even once its quotes are
    removed, as in `python3 "-c" 'print(1)'`. A word after the script file is the script's own argument."""
    for statement in parsed.statements:
        words = launched_command.command_after_wrappers(list(statement.all_words))
        if not words or not INTERPRETER.fullmatch(os.path.basename(words[0])):
            continue

        value_options = INTERPRETER_FAMILIES[launched_command.interpreter_family(words[0])]["value_options"]
        options_end = command_words.skip_options(words, 1, value_options)
        if any(INLINE_FLAG.fullmatch(word) for word in words[1:options_end]):
            return True
    return False


def _substitution_body(text):
    if text.startswith(("$(", "<(", ">(")) and text.endswith(")"):
        return text[2:-1]
    if text.startswith("`") and text.endswith("`") and len(text) >= 2:
        return text[1:-1]
    return text


def nested_shell_runs_inline_code(parsed):
    """True when a shell, eval or ssh step carries a command string that runs inline code, as in
    `bash -c "python3 -c 'print(1)'"`, or a `$(...)` or backtick span does, as in `echo "$(python3 -c 'x')"`;
    blanking quoted text hides that code from the main match."""
    for compound in parsed.compounds:
        if compound.kind in ("command_substitution", "process_substitution"):
            inner = _substitution_body(parsed.text[compound.span.start : compound.span.end])
            if runs_inline_code(inner):
                return True

    for statement in parsed.statements:
        nested_code = launched_command.nested_code_text(list(statement.all_words))
        if nested_code is not None and runs_inline_code(nested_code):
            return True
    return False


def runs_inline_code(command):
    parsed = bash_ast.read_command(command)
    if not parsed.readable:
        return grep(INLINE, command)
    return (
        grep(INLINE, without_quoted_text(parsed))
        or flags_before_script_run_inline_code(parsed)
        or nested_shell_runs_inline_code(parsed)
    )


def blocked(command):
    # Stdin code gets no ALLOWED excuse: the gate does not block it, and `import pathlib` is on that list.
    if runs_stdin_code(command):
        return True
    return bool(INTERPRETER.search(command)) and runs_inline_code(command) and not grep(ALLOWED, command)


PILOT_OFF_SWITCH = os.path.expanduser("~/.claude/security-pilot-off")
SHADOW_LOG = os.path.expanduser("~/.claude/security-hook-shadow-log.jsonl")


def pilot_passes(payload, command):
    """Pilot: under auto mode the safety gate records an inline run and lets it go on to the classifier, so this
    hook does the same. A run that cannot be recorded is blocked as before."""
    if payload.get("permission_mode") != "auto" or os.path.exists(PILOT_OFF_SWITCH):
        return False

    row = {
        "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "hook": "inline-interpreter-hint",
        "reason": "[inline_interpreter_hint]",
        "value": command,
        "mode": "auto",
        "session_id": payload.get("session_id"),
        "tool_use_id": payload.get("tool_use_id"),
        "transcript_path": payload.get("transcript_path"),
        "agent_id": payload.get("agent_id"),
    }
    try:
        with open(SHADOW_LOG, "a") as handle:
            handle.write(json.dumps(row) + "\n")
    except OSError:
        return False
    return True


GREP_CMD = re.compile(r"\b[ef]?grep\b")
GREP_GLOB_FLAG = re.compile(r"(?:(?<=^)|(?<=[\s;|&(]))(--(?:include|exclude(?:-dir)?))(=|[ \t]+)([^\s;|&()\"'`]+)")
GLOB_CHARS = frozenset("*?[")


def _has_unquoted_glob(value, value_start, quoted):
    return any(ch in GLOB_CHARS and (value_start + offset) not in quoted for offset, ch in enumerate(value))


def quote_grep_globs(command):
    """Rewrite unquoted grep --include/--exclude/--exclude-dir glob flags with single quotes so zsh does not abort
    with 'no matches found', or None when no flag needs quoting."""
    if "grep" not in command or "--" not in command:
        return None
    parsed = bash_ast.read_command(command)
    if not parsed.readable or bash_ast.code_text(parsed) != command:
        return None
    if not GREP_CMD.search(without_quoted_text(parsed)):
        return None

    quoted = {index for span in bash_ast.quoted_spans(parsed) for index in range(span.start, span.end)}
    pieces = []
    last_end = 0
    changed = False
    for match in GREP_GLOB_FLAG.finditer(command):
        value = match.group(3)
        if match.start(1) in quoted or "{" in value or "}" in value:
            continue
        if not _has_unquoted_glob(value, match.start(3), quoted):
            continue
        pieces.append(command[last_end : match.start(3)])
        pieces.append(f"'{value}'")
        last_end = match.end(3)
        changed = True
    if not changed:
        return None
    pieces.append(command[last_end:])
    return "".join(pieces)


def emit_grep_glob_rewrite(tool_input, rewritten):
    """Prints an allow-with-update reply that quotes unquoted grep glob flags so zsh passes them to grep."""
    reason = "Quoted unquoted grep glob flag so zsh passes it to grep instead of failing with no matches found."
    updated_input = {**tool_input, "command": rewritten}
    sys.stdout.write(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecisionReason": reason,
                    "updatedInput": updated_input,
                }
            }
        )
    )


def emit_capped_rewrite(tool_input):
    """Prints an allow-with-update reply that puts the memory cap in front of the test run."""
    command = tool_input["command"]
    reason = f"Added the memory cap `{memory_cap_scope.CAPPED_PREFIX}` in front of the test run."
    updated_input = {**tool_input, "command": memory_cap_scope.capped_command(command)}
    sys.stdout.write(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecisionReason": reason,
                    "updatedInput": updated_input,
                }
            }
        )
    )


DISABLED_ENV_FALSE = {"", "0", "false", "no"}


def background_tasks_disabled():
    return os.environ.get("CLAUDE_CODE_DISABLE_BACKGROUND_TASKS", "").strip().lower() not in DISABLED_ENV_FALSE


def runs_in_foreground(payload):
    """True for a main session's Bash call without run_in_background. A subagent (agent_id set) waits on its own
    tests, and a session with CLAUDE_CODE_DISABLE_BACKGROUND_TASKS set has no run_in_background parameter, so neither
    gets the foreground full-suite block."""
    if payload.get("agent_id") or background_tasks_disabled():
        return False
    return not tool_call_flags.runs_in_background(payload.get("tool_input") or {})


def scoped_run_deny_text(payload, command, cap_available):
    """The scoped-run block text when a full-suite step runs in a toolkit checkout whose uncommitted change is one
    script and its test (lib/one_script_change.py), else None. No absolute `cwd` in the payload gives None. Fails open
    on purpose: an error here is reported on stderr and the call goes on to the later answers."""
    cwd = payload.get("cwd")
    if not isinstance(cwd, str) or not os.path.isabs(cwd):
        return None
    try:
        places = memory_cap_scope.full_suite_places(command, cwd)
        if not places:
            return None
        import one_script_change  # pylint: disable=import-outside-toplevel

        return one_script_change.one_script_deny_text(places, cap_available)
    except Exception as error:
        sys.stderr.write(f"[inline-interpreter-hint] scoped-run check failed, call passed on: {error}\n")
        return None


def main():
    try:
        payload = json.loads(sys.stdin.read())
        command = (payload.get("tool_input") or {}).get("command")
        if os.environ.get("CLAUDE_SKIP_HOOKS") or not isinstance(command, str):
            sys.exit(0)
        parsed = bash_ast.read_command(command)
        if not parsed.readable:
            sys.stderr.write(f"inline-interpreter-hint: command not read ({parsed.unreadable_reason})\n")
            sys.exit(0)
        is_blocked = blocked(command)
        cap_available = memory_cap_scope.cap_available()
        scoped_text = scoped_run_deny_text(payload, command, cap_available)
        rewritten_grep = quote_grep_globs(command)
        if is_blocked and not pilot_passes(payload, command):
            hook_input.emit_decision("deny", deny_text(payload))
        elif scoped_text is not None:
            hook_input.emit_decision("deny", scoped_text)
        elif runs_in_foreground(payload) and memory_cap_scope.foreground_full_suite(command):
            hook_input.emit_decision("deny", memory_cap_scope.background_deny_text())
        elif cap_available and not is_blocked and memory_cap_scope.is_rewritable_test_run(command):
            emit_capped_rewrite(payload["tool_input"])
        elif cap_available and memory_cap_scope.uncapped_test_run(command):
            hook_input.emit_decision("deny", memory_cap_scope.DENY_TEXT)
        elif rewritten_grep is not None:
            emit_grep_glob_rewrite(payload["tool_input"], rewritten_grep)
    except Exception as error:
        print(f"inline-interpreter-hint: {type(error).__name__}: {error}", file=sys.stderr)
    sys.exit(0)


if __name__ == "__main__":
    main()
