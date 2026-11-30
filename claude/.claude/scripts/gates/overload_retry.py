"""The overload-retry reason of staged_claim_gate.py on Stop. Not a hook itself; raises OSError on an unreadable
transcript. Folded from the first failure line of the last 8 MB, sidechain records skipped; a call whose
tool_result is an error or reports `success: false` never counts:
- failure: a /code (or /claude:code) notice, status `failed`, last `(error type ...)` `server_error` or HTTP 5xx,
  none after a wait; pending until a wait or relaunch.
- wait: a background Bash with `sleep`, a Monitor or a CronCreate naming a pending id:
  clears pending, marks waited. Relaunch: a `code` or `claude:code` Skill call or a SendMessage to a pending id:
  clears pending.
- a `finished` /code notice or a typed message clears both. Notices of either kind from an `sdk` entrypoint are
  ignored."""
import json
import os
import re
import sys

sys.path[:0] = [os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "lib")]
import loop_transcript
import script_utils
import user_prompts
from api_error_stop import SERVER_ERROR, SERVER_ERROR_WAIT_SECONDS
from code_fork_runs import is_code_skill
from tool_call_flags import runs_in_background

TAIL_BYTES = 8 << 20  # covers the largest measured distance from a notice to the next Stop (4.06 MB)
FAILURE_WORDS = "terminated early due to an API error"
NOTICE = re.compile(r"\s*<task-notification>\s*<task-id>([^<]+)</task-id>(?:(?!<summary>).)*?"
                    r"<status>([^<]+)</status>\s*<summary>(.*?)</summary>", re.S)
CODE_RUN = re.compile(r'Agent "/(?:claude:)?code(?=[\s"])')  # not /code-steps
ERROR_DETAIL = re.compile(r"\(error type (\w+)(?:, HTTP (\d{3}))?")
WAIT_TOOLS = ("Monitor", "CronCreate")


def queued_command(record, command_mode):
    """The attachment of a mid-turn queued_command record with that commandMode, else None."""
    attachment = record.get("attachment") if record.get("type") == "attachment" else None
    wanted = isinstance(attachment, dict) and attachment.get("type") == "queued_command"
    return attachment if wanted and attachment.get("commandMode") == command_mode else None


def origin_kind(holder):
    origin = holder.get("origin")
    return origin.get("kind") if isinstance(origin, dict) else None


def notice_text(record):
    """The text of a task notice in a mid-turn attachment or a turn-start user record, else None."""
    attachment = queued_command(record, "task-notification")
    if attachment:
        return attachment.get("prompt")
    content = (record.get("message") or {}).get("content") if record.get("type") == "user" else None
    if origin_kind(record) == "task-notification" and isinstance(content, str):
        return content
    return None


def code_notice(record):
    """(task id, status, summary) of a /code task notice, else None."""
    text = notice_text(record)
    notice = NOTICE.match(text) if isinstance(text, str) else None
    if notice is None or not CODE_RUN.match(notice.group(3)):
        return None
    return notice.groups()


def is_server_failure(summary):
    details = ERROR_DETAIL.findall(summary)
    error_type, http_status = details[-1] if details else ("", "")
    return error_type == SERVER_ERROR or http_status.startswith("5")


def user_typed(record):
    """Whether the record is a message the user typed, at turn start or mid-turn."""
    attachment = queued_command(record, "prompt")
    if attachment:
        return origin_kind(attachment) == "human"
    return user_prompts.prompt_text(record) is not None


def is_wait(name, tool_input, pending_ids):
    if name == "Bash":
        launches_wait = runs_in_background(tool_input) and "sleep" in str(tool_input.get("command"))
    else:
        launches_wait = name in WAIT_TOOLS
    call_text = json.dumps(tool_input)
    return launches_wait and any(task_id in call_text for task_id in pending_ids)


def undelivered_call_ids(record):
    """The tool_use ids of a record whose toolUseResult reports `success: false`, as an undeliverable SendMessage
    does with no `is_error`."""
    result = record.get("toolUseResult")
    if not isinstance(result, dict) or result.get("success") is not False:
        return set()
    results = script_utils.record_blocks(record, "tool_result")
    return {block.get("tool_use_id") for block in results}


class RetryState:
    def __init__(self, failed_ids):
        self.failed_ids = failed_ids
        self.pending_ids = []
        self.waited = False

    def read_record(self, record):
        if record.get("isSidechain"):
            return
        if user_typed(record):
            self.pending_ids, self.waited = [], False
            return
        notice = code_notice(record)
        if notice:
            self.read_notice(record, *notice)
            return
        if record.get("type") != "assistant":
            return
        for block in script_utils.record_blocks(record, "tool_use"):
            if block.get("id") in self.failed_ids:
                continue
            self.read_call(block.get("name"), script_utils.block_input(block))

    def read_notice(self, record, task_id, status, summary):
        if str(record.get("entrypoint")).startswith("sdk"):
            return
        if status == "completed" and summary.endswith(" finished"):
            self.pending_ids, self.waited = [], False
            return
        is_new_failure = (status == "failed" and is_server_failure(summary) and not self.waited
                          and task_id not in self.pending_ids)
        if is_new_failure:
            self.pending_ids.append(task_id)

    def read_call(self, name, tool_input):
        is_skill = name == "Skill" and is_code_skill(tool_input.get("skill"))
        is_message = name == "SendMessage" and tool_input.get("to") in self.pending_ids
        if is_wait(name, tool_input, self.pending_ids):
            self.pending_ids, self.waited = [], True
        elif is_skill or is_message:
            self.pending_ids = []


def retry_reason(transcript_path):
    """The block reason when a /code run died on a server error and no wait or relaunch followed, else None."""
    if not transcript_path:
        return None
    lines = script_utils.transcript_tail_lines(transcript_path, TAIL_BYTES)
    first = next((number for number, line in enumerate(lines) if FAILURE_WORDS in line), None)
    if first is None:
        return None
    records = [record for record in map(script_utils.transcript_record, lines[first:]) if record is not None]
    failed_ids = {call_id for line in lines[first:] for call_id in loop_transcript.refused_call_ids(line)}
    for record in records:
        failed_ids |= undelivered_call_ids(record)
    state = RetryState(failed_ids)
    for record in records:
        state.read_record(record)
    if not state.pending_ids:
        return None
    ids = ", ".join(state.pending_ids)
    return (f"/code run {ids} died on an API server error. Before you stop, run this with Bash run_in_background: "
            f'`sleep {SERVER_ERROR_WAIT_SECONDS}; echo "Send {ids} a message to go on"`\n'
            f"When it ends, SendMessage {ids}. If that fails too, report it as a blocker.")
