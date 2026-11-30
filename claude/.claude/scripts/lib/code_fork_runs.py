"""code_fork_runs.py: owner of a session's code-fork launches, their plan paths, and whether a fork runs.

`code_forks` reads a session transcript for its background `code` Skill launches and the agent id each started.
`fork_is_running` reads the tail of a fork's own transcript. The meta file and task notifications are never read:
both can still say finished after SendMessage resumed the fork."""
import os

import transcript_lines
from api_error_stop import record_epoch
from loop_transcript import background_fork_id, is_interrupt
from script_utils import block_input, makes_own_calls, record_blocks

CODE_SKILLS = frozenset({"code", "claude:code"})
HANDBACK_TOOL = "SubagentHandback"
RESUME_WORD = "resume"
PLAN_SUFFIX = ".md"


def is_code_skill(skill):
    """True when a Skill call's `skill` value names the code skill, plain or namespaced."""
    return isinstance(skill, str) and skill in CODE_SKILLS


def plan_path(args, cwd):
    """The real path of the plan a `code` launch names: the first word after an optional `resume` and any `+` words,
    when it ends in `.md` once trailing periods are stripped. `~` is expanded and a relative path is read from `cwd`.
    None for anything else."""
    if not isinstance(args, str):
        return None
    words = args.split()
    resume_skipped = False
    index = 0
    while index < len(words):
        word = words[index]
        if word.startswith("+"):
            index += 1
        elif word == RESUME_WORD and not resume_skipped:
            resume_skipped = True
            index += 1
        else:
            break
    if index >= len(words):
        return None
    plan_word = words[index].rstrip(".")
    if not plan_word.endswith(PLAN_SUFFIX):
        return None

    expanded = os.path.expanduser(plan_word)
    if not os.path.isabs(expanded):
        if not isinstance(cwd, str) or not cwd:
            return None
        expanded = os.path.join(cwd, expanded)
    return os.path.realpath(expanded)


def launched_plans(mapped):
    """{Skill tool_use id: plan path} for each `code` Skill call of the transcript whose args name a plan."""
    plans = {}
    for found in transcript_lines.records_forward(mapped, b'"Skill"'):
        record = found.record
        if record.get("type") != "assistant":
            continue
        for block in record_blocks(record, "tool_use"):
            tool_input = block_input(block)
            if block.get("name") != "Skill" or not is_code_skill(tool_input.get("skill")):
                continue
            plan = plan_path(tool_input.get("args"), record.get("cwd"))
            if plan is not None:
                plans[block.get("id")] = plan
    return plans


def code_forks(session_transcript):
    """[(agent id, plan path)] of the background forked runs the session's `code` launches started, in launch order."""
    forks = []
    with transcript_lines.mapped_file(session_transcript) as mapped:
        plans = launched_plans(mapped)
        for found in transcript_lines.records_forward(mapped, b'"forked"'):
            record = found.record
            if record.get("type") != "user":
                continue
            agent_id = background_fork_id(record.get("toolUseResult"))
            if not isinstance(agent_id, str):
                continue
            for block in record_blocks(record, "tool_result"):
                plan = plans.get(block.get("tool_use_id"))
                if plan is not None:
                    forks.append((agent_id, plan))
    return forks


def ends_turn(record):
    """True for an assistant record that calls no tool and whose stop reason is not `tool_use`: the model finished,
    or an API error record ended the run."""
    if record.get("type") != "assistant" or record_blocks(record, "tool_use"):
        return False
    message = record.get("message")
    return isinstance(message, dict) and message.get("stop_reason") != "tool_use"


def is_delivered_handback(last, older):
    """True when `last` holds a tool_result that is no error and whose call, found by reading `older` (the earlier
    records, newest first), is a SubagentHandback."""
    answered = {block.get("tool_use_id") for block in record_blocks(last, "tool_result") if not block.get("is_error")}
    if not answered:
        return False
    for found in older:
        for block in record_blocks(found.record, "tool_use"):
            if block.get("id") in answered:
                return block.get("name") == HANDBACK_TOOL
    return False


def fork_is_running(fork_transcript, process_start):
    """True when the fork's last user or assistant record shows it at work: not interrupted, not ended on a turn or
    an API error, not a delivered hand-back, and written at or after `process_start` (epoch seconds, the session
    process's start; a fork older than it died with the process). False for what cannot be told: no
    transcript, no record, no readable timestamp. Any other OSError passes through."""
    try:
        with transcript_lines.mapped_file(fork_transcript) as mapped:
            found = transcript_lines.records_backward(mapped, b'"message"')
            records = (entry for entry in found if makes_own_calls(entry.record))
            newest = next(records, None)
            if newest is None:
                return False
            last = newest.record
            if is_interrupt(last) or ends_turn(last) or is_delivered_handback(last, records):
                return False
            epoch = record_epoch(last)
            return epoch is not None and epoch >= process_start
    except FileNotFoundError:
        return False
