#!/usr/bin/env python3
"""PreToolUse hook on Bash: block unbounded waits in subagent Bash calls, with the bounded form to use.

A subagent that waits on a condition that never comes true runs until the 10-minute Bash ceiling. This hook blocks
six shapes, only when the payload shows a subagent (agent_type or agent_id is set). The main session is exempt.

  1. an until or while loop that runs sleep
  2. a for loop that runs sleep, unless its count is literal and count x sleep seconds <= 120
  3. follow mode (tail -f, docker logs -f, docker compose logs -f, kubectl logs -f, journalctl -f, watch),
     unless the whole call starts with `timeout N` and N <= 120
  4. a standalone sleep longer than 30 seconds
  5. any background job from review-loop or code-fork (run_in_background, a lone &, nohup, setsid, detach, disown): it
     ends its turn waiting on jobs whose results never come back. A code-fork payload with no agent_id is the main
     session's `--agent code-fork` seat and stays exempt. A code-fork runs the review loop of
     `_shared/review-loop.md` (/code and /review findings=), whose reviewers and coders are foreground Agent calls
     this gate passes
  6. pkill, killall, and kill with any target that is not a literal pid or `$!` (a job spec, a variable, a
     substitution, a process group, or targets fed by xargs). Only agent_id marks a subagent here: agent_type alone
     is the main session's `--agent` seat.

Heredoc bodies, quoted strings and comments are ignored. Fail-open: any error exits 0 with no decision and names the
gate on stderr.
"""
import json
import os
import re
import sys

_SCRIPT_DIR = os.path.dirname(os.path.realpath(__file__))
sys.path[:0] = [os.path.join(os.path.dirname(_SCRIPT_DIR), "lib")]
import bash_ast
import gate_refusal
import launched_command
import tool_call_flags
from agent_names import FORK_AGENT_TYPE, REVIEW_LOOP_AGENT_TYPE
from harness_limits import BACKGROUND_AFTER_SECONDS

MAX_TOTAL_WAIT = 120
MAX_STANDALONE_SLEEP = 30
LOOP_KINDS = ("for_statement", "c_style_for_statement", "while_statement", "until_statement", "select_statement")
DURATION = re.compile(r"^(\d+(?:\.\d+)?)([smhd]?)$")
BRACE_RANGE = re.compile(r"^\{(\d+)\.\.(\d+)\}$")
FOLLOW_FLAGS = re.compile(r"^-[A-Za-z0-9]*[fF][A-Za-z0-9]*$")
LOG_COMMANDS = {"docker", "docker-compose", "podman", "podman-compose", "kubectl"}
TIMEOUT_FLAGS_WITH_VALUE = {"-s", "-k", "--signal", "--kill-after"}

LOOP_REASON = ("This loop has no time limit. If the check never passes, the call runs until the 10-minute limit. "
               "Use a counted loop, for example `for i in $(seq 30); do <check> && break; sleep 3; done`. "
               "Keep the total wait at most 120 seconds. If the check still fails, stop waiting and report it "
               "in your hand-back.")
FOR_REASON = ("This for loop can wait longer than 120 seconds, or its count is not a fixed number. Use a counted "
              "loop, for example `for i in $(seq 30); do <check> && break; sleep 3; done`. Keep count times sleep "
              "at most 120 seconds. If the check still fails, stop waiting and report it in your hand-back.")
FOLLOW_REASON = ("Follow mode never ends, so the call runs until the 10-minute limit. Read a fixed slice instead, "
                 "for example `docker logs --tail 200 <name>` or `--since 2m`. If you must follow, start the call "
                 "with `timeout 120` or less.")
SLEEP_REASON = ("A long sleep wastes the call. Sleep 30 seconds or less. To wait on a condition, use a counted loop, "
                "for example `for i in $(seq 30); do <check> && break; sleep 3; done`. If the check still fails, "
                "stop waiting and report it in your hand-back.")
FOREGROUND_LIMIT_TEXT = (f"Each foreground call must finish within {BACKGROUND_AFTER_SECONDS} seconds, with the Bash "
                         "timeout raised above the 2-minute default for a call that runs past 2 minutes; the "
                         "harness moves a longer call to the background. Split a longer job into steps that each "
                         "fit, for example by running tests by name.")
DETACH_WORDS = ("nohup","setsid", "detach", "disown")
DETACH_WORDS_TEXT = ", ".join(DETACH_WORDS[:-1]) + " or " + DETACH_WORDS[-1]
BACKGROUND_REASON = ("Review-loop runs every check in the foreground. A background job's result does not come back "
                     "to this loop, so it waits for nothing. Run the same command without run_in_background, a "
                     f"trailing &, {DETACH_WORDS_TEXT}. {FOREGROUND_LIMIT_TEXT}")
CODE_FORK_BACKGROUND_REASON = ("A background job ends the code-fork's turn, which hands back before the phase ends. "
                               "Run the command in the foreground: no run_in_background, trailing &, "
                               f"{DETACH_WORDS_TEXT}. {FOREGROUND_LIMIT_TEXT}")
BACKGROUND_REASONS = {REVIEW_LOOP_AGENT_TYPE: BACKGROUND_REASON, FORK_AGENT_TYPE: CODE_FORK_BACKGROUND_REASON}
KILL_REASON = ("Other sessions run on this machine, so a kill by name, pattern, job spec or variable can end a "
               "process you did not start. Kill only a pid you started and recorded, by its number: `kill 4242`.")
PATTERN_KILLERS = {"pkill", "killall"}
KILL_VALUE_OPTIONS = {"-s", "-n", "--signal"}
KILL_LIST_OPTIONS = {"-l", "-L", "--list", "--table"}
LITERAL_PID = re.compile(r"^[1-9]\d*$")
LAST_BACKGROUND_PID = "$!"
PGREP_VALUE_OPTIONS = {"-d", "--delimiter", "-F", "--pidfile", "-g", "--pgroup", "-G", "--group",
                       "-O", "--older", "-P", "--parent", "-s", "--session", "-t", "--terminal",
                       "-u", "--euid", "-U", "--uid", "--ns", "--nslist"}
PGREP_SELF_MATCH_REASON = (
    "This wait loop's `pgrep -f` pattern matches its own shell command line, so it will wait forever. "
    "Start the run itself as the background job, wait on a pid with `kill -0`, or bracket the first character "
    "(e.g. `[r]un_round3.sh`) so the pattern cannot match itself."
)


def seconds_of(word):
    found = DURATION.match(word or "")
    if not found:
        return None
    unit = {"": 1, "s": 1, "m": 60, "h": 3600, "d": 86400}[found.group(2)]
    return float(found.group(1)) * unit


def _seq_count(item):
    if item.startswith("$(") and item.endswith(")"):
        body = item[2:-1]
    elif item.startswith("`") and item.endswith("`") and len(item) >= 2:
        body = item[1:-1]
    else:
        return None
    inner = bash_ast.read_command(body)
    if not inner.readable or len(inner.statements) != 1:
        return None
    words = inner.statements[0].words
    if not words or words[0] != "seq":
        return None
    numbers = words[1:]
    if not numbers or not all(re.match(r"^-?\d+$", number) for number in numbers):
        return None
    nums = [int(number) for number in numbers]
    if len(nums) == 1:
        return max(nums[0], 0)
    if len(nums) == 2:
        return max(nums[1] - nums[0] + 1, 0)
    if len(nums) == 3 and nums[1] != 0:
        return max((nums[2] - nums[0]) // nums[1] + 1, 0)
    return None


def for_count(compound):
    # Returns the iteration count of a `for x in ...` compound, or None when it is not a literal.
    if compound.kind == "c_style_for_statement":
        return None
    items = list(compound.values)
    if not items:
        return None
    if len(items) == 1:
        brace = BRACE_RANGE.match(items[0])
        if brace:
            return abs(int(brace.group(2)) - int(brace.group(1))) + 1
        seq = _seq_count(items[0])
        if seq is not None:
            return seq
    if any(re.search(r"[$*?`<>{}\x00]", item) for item in items):
        return None
    return len(items)


def _sleep_statements_in(parsed, compound_index):
    return [
        statement.words for statement in parsed.statements
        if statement.words and statement.words[0] == "sleep"
        and any(idx == compound_index for _kind, _part, idx in statement.compound)
    ]


def bad_loop(parsed, compound_index, compound):
    sleeps = _sleep_statements_in(parsed, compound_index)
    if not sleeps:
        return None
    if compound.kind in ("until_statement", "while_statement"):
        return LOOP_REASON
    if compound.kind == "select_statement":
        return None

    count = for_count(compound)
    sleep_seconds = [seconds_of(words[1] if len(words) > 1 else None) for words in sleeps]
    if count is None or None in sleep_seconds:
        return FOR_REASON
    if count * sum(sleep_seconds) > MAX_TOTAL_WAIT:
        return FOR_REASON
    return None


def strip_timeout(words):
    # Returns (timeout seconds or None, the words of the wrapped command).
    if not words or words[0] != "timeout":
        return None, words
    index = 1
    while index < len(words) and words[index].startswith("-"):
        index += 2 if words[index] in TIMEOUT_FLAGS_WITH_VALUE else 1
    if index >= len(words):
        return None, []
    return seconds_of(words[index]), words[index + 1:]


def is_follow(words):
    if not words:
        return False
    name = words[0]
    if name == "watch":
        return True
    if name in ("tail", "journalctl"):
        return any(FOLLOW_FLAGS.match(word) or word.startswith("--follow") for word in words[1:])
    if name in LOG_COMMANDS and "logs" in words:
        after = words[words.index("logs") + 1:]
        return any(FOLLOW_FLAGS.match(word) or word.startswith("--follow") for word in after)
    return False


def _standalone_sleep_reason(parsed):
    for statement in parsed.statements:
        words = statement.words
        if not words or words[0] != "sleep":
            continue
        if any(kind in LOOP_KINDS for kind, _part, _idx in statement.compound):
            continue
        sleep_seconds = seconds_of(words[1] if len(words) > 1 else None)
        if sleep_seconds is not None and sleep_seconds > MAX_STANDALONE_SLEEP:
            return SLEEP_REASON
    return None


def deny_reason(command):
    parsed = bash_ast.read_command(command)
    if not parsed.readable or not parsed.statements:
        return None

    for index, compound in enumerate(parsed.compounds):
        if compound.kind in LOOP_KINDS:
            reason = bad_loop(parsed, index, compound)
            if reason:
                return reason

    for statement in parsed.statements:
        words = list(statement.words)
        timeout_seconds, wrapped = strip_timeout(words)
        step_bounded = timeout_seconds is not None and timeout_seconds <= MAX_TOTAL_WAIT
        if is_follow(wrapped) and not step_bounded:
            return FOLLOW_REASON

    return _standalone_sleep_reason(parsed)


def kill_targets(words):
    # Returns the target words of a kill command, or None when it only lists signals.
    targets = []
    index = 1
    while index < len(words):
        word = words[index]
        if word == "--":
            return targets + words[index + 1:]
        if word in KILL_LIST_OPTIONS:
            return None
        if word in KILL_VALUE_OPTIONS:
            index += 2
            continue
        if not word.startswith("-"):
            targets.append(word)
        index += 1
    return targets


def kills_unrecorded_process(words):
    name = os.path.basename(words[0])
    if name == "xargs":
        return any(os.path.basename(word) in PATTERN_KILLERS | {"kill"} for word in words[1:])
    if name in PATTERN_KILLERS:
        return True
    if name != "kill":
        return False
    targets = kill_targets(words)
    if targets is None:
        return False
    if not targets:
        return True
    return not all(LITERAL_PID.match(target) or target == LAST_BACKGROUND_PID for target in targets)


def kill_reason(command):
    parsed = bash_ast.read_command(command)
    if not parsed.readable:
        return None
    for statement in parsed.statements:
        words = launched_command.command_after_wrappers(list(statement.all_words))
        if words and kills_unrecorded_process(words):
            return KILL_REASON
    return None


def starts_detached_job(command):
    parsed = bash_ast.read_command(command)
    if not parsed.readable:
        return False
    if any(statement.background for statement in parsed.statements):
        return True
    return any(
        set(DETACH_WORDS) & set(launched_command.wrapper_chain(list(statement.all_words)))
        for statement in parsed.statements
    )


def subagent_reason(payload, tool_input, command):
    in_background = tool_call_flags.runs_in_background(tool_input) or starts_detached_job(command)
    agent_type = payload.get("agent_type")
    background_reason = BACKGROUND_REASONS.get(agent_type)
    is_fork_seat = agent_type == FORK_AGENT_TYPE and not payload.get("agent_id")
    if in_background and background_reason and not is_fork_seat:
        return background_reason
    if payload.get("agent_id"):
        reason = kill_reason(command)
        if reason:
            return reason
    return deny_reason(command)


def _pgrep_full_pattern(words):
    """(pattern, flags) if `words` is a `pgrep -f PATTERN` command, else None."""
    if not words or os.path.basename(words[0]) != "pgrep":
        return None
    full_match = False
    ignore_case = False
    pattern = None
    index = 1
    while index < len(words):
        word = words[index]
        if word == "--":
            pattern = words[index + 1] if index + 1 < len(words) else None
            break
        if word in PGREP_VALUE_OPTIONS:
            index += 2
            continue
        if word.startswith("--"):
            full_match = full_match or word == "--full"
            ignore_case = ignore_case or word == "--ignore-case"
        elif word.startswith("-") and len(word) > 1:
            full_match = full_match or "f" in word[1:]
            ignore_case = ignore_case or "i" in word[1:]
        elif pattern is None:
            pattern = word
        index += 1
    if not full_match or not pattern:
        return None
    return pattern, (re.IGNORECASE if ignore_case else 0)


def self_matching_pgrep_reason(command):
    """Deny an `until`/`while` loop whose `pgrep -f` pattern matches the command line itself."""
    parsed = bash_ast.read_command(command)
    if not parsed.readable:
        return None
    if not any(compound.kind in ("until_statement", "while_statement") for compound in parsed.compounds):
        return None
    for statement in parsed.statements:
        found = _pgrep_full_pattern(list(statement.words))
        if not found:
            continue
        pattern, flags = found
        try:
            if re.search(pattern, command, flags):
                return PGREP_SELF_MATCH_REASON
        except re.error:
            continue
    return None


def main():
    try:
        payload = json.loads(sys.stdin.read())
        is_subagent = bool(payload.get("agent_type") or payload.get("agent_id"))
        tool_input = payload.get("tool_input") or {}
        command = tool_input.get("command")
        if not os.environ.get("CLAUDE_SKIP_HOOKS") and isinstance(command, str):
            parsed = bash_ast.read_command(command)
            if not parsed.readable:
                sys.stderr.write(f"wait_loop_gate: command not read ({parsed.unreadable_reason})\n")
                sys.exit(0)
            reason = self_matching_pgrep_reason(command)
            if not reason and is_subagent:
                reason = subagent_reason(payload, tool_input, command)
            if reason:
                gate_refusal.emit_decision("deny", reason)
    except Exception as error:  # fail-open: a gate bug never blocks a Bash call
        sys.stderr.write(f"wait_loop_gate: {type(error).__name__}: {error}\n")
    sys.exit(0)


if __name__ == "__main__":
    main()
