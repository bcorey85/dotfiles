"""cut_off_turn.py: what a session's last turn was, read from the tail of its transcript: cut off mid-run, finished,
stopped on an API error, interrupted, or waiting on a question. `judge_last_turn` is the one entry point.

A conversation record is a user or assistant record that is no sidechain record. A passed record is one the judgment
looks through: a task notification, a tagged record (a command or shell echo), a meta record or a synthetic reply.
The decided record is the newest conversation record that is not a passed record."""
from typing import NamedTuple

import loop_transcript
import script_utils
import user_prompts
from api_error_stop import API_ERROR
from code_context import SYNTHETIC_MODEL
from loop_transcript import is_interrupt

CUT_OFF = "cut off"
FINISHED = "finished"
INTERRUPTED = "interrupted"
QUESTION_PENDING = "question pending"
NOT_JUDGED = "not judged"
TAIL_BYTES = 1 << 20
QUESTION_TOOLS = ("AskUserQuestion", "ExitPlanMode")
TAG_PREFIXES = (*user_prompts.ECHO_PREFIXES, "<command-")
PROMPT_MARKER = "[automatic, from herdr-lane-continue]"
END_TURN = "end_turn"
TOOL_USE = "tool_use"
TORN = "torn line"
# Origin kinds of a record a person or a peer session sent: a meta record with one of them is not a passed record.
SENT_ORIGIN_KINDS = ("peer", "human")


class LastTurn(NamedTuple):
    """What the last turn was, and the uuid of the last conversation record (None when it has none)."""
    kind: str
    uuid: str | None


class PendingCalls(NamedTuple):
    """The tool names of the open calls, plus those of the calls the decided tool result's run answers, and whether
    a result of that run answers a call outside the tail."""
    names: set
    unmatched: bool


NOT_JUDGED_TURN = LastTurn(NOT_JUDGED, None)


def read_tail(lines):
    """Each nonblank line newest first, as its conversation record or the TORN marker. Other record types and
    sidechain records are left out."""
    records = []
    for line in reversed(lines):
        if not line.strip():
            continue
        record = script_utils.transcript_record(line)
        if record is None:
            records.append(TORN)
            continue
        if record.get("type") not in script_utils.CONVERSATION_RECORD_TYPES:
            continue
        if record.get("isSidechain"):
            continue
        records.append(record)
    return records


def _first_text(record):
    texts = loop_transcript.record_texts(record)
    if not texts:
        return ""
    return texts[0].lstrip()


def _is_user(record):
    return record.get("type") == "user"


def _has_tool_result(record):
    return bool(script_utils.record_blocks(record, "tool_result"))


def _stop_reason(record):
    message = record.get("message")
    if not isinstance(message, dict):
        return None
    return message.get("stop_reason")


def _is_end_turn(record):
    return record.get("type") == "assistant" and _stop_reason(record) == END_TURN


def is_task_notification(record):
    """A user record sent as a task notification, by its origin or by its text."""
    if not _is_user(record):
        return False
    origin = record.get("origin")
    if isinstance(origin, dict) and origin.get("kind") == "task-notification":
        return True
    return _first_text(record).startswith("<task-notification")


def is_tagged(record):
    """A user record with no tool result whose first text starts with a command or shell echo tag."""
    if not _is_user(record) or _has_tool_result(record):
        return False
    return _first_text(record).startswith(TAG_PREFIXES)


def is_meta(record):
    """A meta user record with no tool result and no origin of a person or a peer session."""
    if not _is_user(record) or not record.get("isMeta") or _has_tool_result(record):
        return False
    origin = record.get("origin")
    if not isinstance(origin, dict):
        return True
    return origin.get("kind") not in SENT_ORIGIN_KINDS


def is_synthetic(record):
    """An assistant reply the harness made up, which is no API error record."""
    if record.get("type") != "assistant" or script_utils.is_api_error_record(record):
        return False
    message = record.get("message")
    return isinstance(message, dict) and message.get("model") == SYNTHETIC_MODEL


def _is_compact_summary(record):
    return bool(record.get("isCompactSummary"))


def _is_own_prompt(record):
    return _is_user(record) and _first_text(record).startswith(PROMPT_MARKER)


def is_passed(record):
    """A record the judgment looks through. An interrupt, a compaction summary and a tool result never are."""
    if is_interrupt(record) or _is_compact_summary(record) or _has_tool_result(record):
        return False
    return is_task_notification(record) or is_tagged(record) or is_meta(record) or is_synthetic(record)


def ends_on_question(record):
    """True when the last non-blank line of the record's text blocks holds a `?`."""
    text_lines = "\n".join(loop_transcript.record_texts(record)).splitlines()
    last_line = script_utils.last_nonblank_line(text_lines)
    return "?" in last_line


def _conversation_oldest_first(records):
    return [record for record in reversed(records) if record is not TORN]


def _call_blocks(record):
    """The (id, name) of each tool call a record makes. A synthetic reply makes none."""
    if is_synthetic(record):
        return []
    calls = []
    for block in script_utils.record_blocks(record, "tool_use"):
        call_id = block.get("id")
        name = block.get("name")
        if isinstance(call_id, str) and isinstance(name, str):
            calls.append((call_id, name))
    return calls


def _result_ids(record):
    ids = []
    for block in script_utils.record_blocks(record, "tool_result"):
        call_id = block.get("tool_use_id")
        if isinstance(call_id, str):
            ids.append(call_id)
    return ids


def _since_newest_end_turn(conversation):
    """The records after the newest end_turn of a real assistant turn; all of them when the tail holds none."""
    for position in range(len(conversation) - 1, -1, -1):
        record = conversation[position]
        if _is_end_turn(record) and not is_synthetic(record):
            return conversation[position + 1:]
    return conversation


def _result_run_ending_at(conversation, decided):
    """The consecutive tool result records that end at `decided`, oldest first."""
    position = next(index for index, record in enumerate(conversation) if record is decided)
    run = []
    while position >= 0 and _has_tool_result(conversation[position]):
        run.insert(0, conversation[position])
        position -= 1
    return run


def pending_calls(records, decided):
    """The names of the calls after the newest end_turn that no result in the tail answers; for a decided tool
    result, also the in-tail calls the run of results ending at it answers. `unmatched` is true when a result of
    that run answers a call that is not in the tail."""
    conversation = _conversation_oldest_first(records)
    names_by_id = {}
    for record in conversation:
        names_by_id.update(_call_blocks(record))
    answered = {call_id for record in conversation for call_id in _result_ids(record)}

    names = set()
    for record in _since_newest_end_turn(conversation):
        for call_id, name in _call_blocks(record):
            if call_id not in answered:
                names.add(name)

    if not _has_tool_result(decided):
        return PendingCalls(names, False)

    unmatched = False
    for record in _result_run_ending_at(conversation, decided):
        for call_id in _result_ids(record):
            if call_id not in names_by_id:
                unmatched = True
                continue
            names.add(names_by_id[call_id])
    return PendingCalls(names, unmatched)


def _decided_index(records):
    for index, record in enumerate(records):
        if record is TORN:
            continue
        if not is_passed(record):
            return index
    return None


def _end_turn_kind(decided, newer):
    if not "\n".join(loop_transcript.record_texts(decided)).strip():
        return NOT_JUDGED
    if ends_on_question(decided):
        return QUESTION_PENDING
    if any(_is_user(record) and not is_tagged(record) for record in newer):
        return CUT_OFF
    if newer:
        return NOT_JUDGED
    return FINISHED


def _assistant_kind(decided, newer):
    stop_reason = _stop_reason(decided)
    if stop_reason == END_TURN:
        return _end_turn_kind(decided, newer)
    if stop_reason is None or stop_reason == TOOL_USE:
        return CUT_OFF
    return NOT_JUDGED


def _user_kind(decided):
    content = loop_transcript.record_content(decided)
    if content:
        return CUT_OFF
    return NOT_JUDGED


def _decided_kind(records, index):
    decided = records[index]
    if script_utils.is_api_error_record(decided):
        return API_ERROR
    if is_interrupt(decided):
        return INTERRUPTED
    if _is_compact_summary(decided):
        return NOT_JUDGED

    pending = pending_calls(records, decided)
    if not _is_end_turn(decided) and not pending.names.isdisjoint(QUESTION_TOOLS):
        return QUESTION_PENDING
    if _has_tool_result(decided) and pending.unmatched:
        return NOT_JUDGED
    if decided.get("type") == "assistant":
        return _assistant_kind(decided, records[:index])
    return _user_kind(decided)


def judge_last_turn(transcript_path):
    """The LastTurn of the transcript, read from its last TAIL_BYTES bytes. Every case that cannot be told is
    NOT_JUDGED."""
    if not transcript_path:
        return NOT_JUDGED_TURN
    try:
        lines = script_utils.transcript_tail_lines(transcript_path, TAIL_BYTES)
    except OSError:
        return NOT_JUDGED_TURN

    records = read_tail(lines)
    last = next((record for record in records if record is not TORN), None)
    if last is None:
        return NOT_JUDGED_TURN
    uuid = last.get("uuid")
    if not isinstance(uuid, str) or not uuid:
        return NOT_JUDGED_TURN
    if is_tagged(last) or _is_compact_summary(last) or _is_own_prompt(last):
        return LastTurn(NOT_JUDGED, uuid)

    index = _decided_index(records)
    if index is None or TORN in records[:index]:
        return LastTurn(NOT_JUDGED, uuid)
    return LastTurn(_decided_kind(records, index), uuid)
