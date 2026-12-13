"""agy_transcripts.py: discover and parse Antigravity CLI (agy) conversation transcripts.

agy writes each conversation to `<brain>/<conversation-id>/.system_generated/logs/transcript.jsonl` under
`~/.gemini/antigravity-cli/brain` (override with `$AGY_BRAIN_DIR`). Child subagents are linked from `invoke_subagent`
tool calls and their `GENERIC` result rows (`Created the following subagent:` JSON holding `conversationId`). Standard
library and `transcript_lines` only."""

import json
import os
import pathlib
import re

import transcript_lines

AGY_RECORD_TYPES = ("USER_INPUT", "PLANNER_RESPONSE", "GENERIC", "SYSTEM_MESSAGE", "CHECKPOINT")
AGY_SUBAGENT_MARKER = "Created the following subagent:"
AGY_TRANSCRIPT_REL = pathlib.Path(".system_generated") / "logs" / "transcript.jsonl"
AGY_DEFAULT_AGENT_TYPE = "agy-subagent"
CONVERSATION_ID_RE = re.compile(r'"conversationId"\s*:\s*"([A-Za-z0-9_-]+)"')
EXIT_CODE_RE = re.compile(r"Command exited with code (\d+)\.")


def brain_dir():
    """The agy brain directory: `$AGY_BRAIN_DIR` when set, else `~/.gemini/antigravity-cli/brain`."""
    override = os.environ.get("AGY_BRAIN_DIR")
    if override:
        return pathlib.Path(override)
    return pathlib.Path.home() / ".gemini" / "antigravity-cli" / "brain"


def transcript_path(conversation_id):
    """The `transcript.jsonl` path for `conversation_id`, or None when it does not exist."""
    candidate = brain_dir() / conversation_id / AGY_TRANSCRIPT_REL
    if candidate.is_file():
        return candidate
    return None


def is_agy_record(record):
    """Whether `record` is one of the five Antigravity CLI transcript row types."""
    return isinstance(record, dict) and record.get("type") in AGY_RECORD_TYPES


def record_timestamp(record):
    """The ISO timestamp string of a Claude or agy record (`timestamp` or `created_at`), else None."""
    if not isinstance(record, dict):
        return None
    stamp = record.get("timestamp")
    if isinstance(stamp, str) and stamp:
        return stamp
    created = record.get("created_at")
    if isinstance(created, str) and created:
        return created
    return None


def decode_tool_args(raw_args):
    """Normalize an agy tool call's `args` dict. Values that are JSON-encoded strings are decoded when valid."""
    if not isinstance(raw_args, dict):
        return {}
    decoded = {}
    for key, value in raw_args.items():
        if isinstance(value, str) and value and value[0] in ('"', "{", "["):
            try:
                decoded[key] = json.loads(value)
                continue
            except ValueError:
                pass
        decoded[key] = value
    return decoded


def _subagent_role(tool_call):
    """Best agent type label from an `invoke_subagent` tool call's args."""
    args = decode_tool_args(tool_call.get("args"))
    role = args.get("Role") or args.get("TypeName")
    if isinstance(role, str) and role.strip():
        return role.strip()
    return AGY_DEFAULT_AGENT_TYPE


def _invoked_subagent_roles(record):
    """Roles of `invoke_subagent` tool calls in a `PLANNER_RESPONSE` record, in order."""
    return [
        _subagent_role(call)
        for call in record.get("tool_calls") or []
        if isinstance(call, dict) and call.get("name") == "invoke_subagent"
    ]


def _created_subagent_id(record):
    """The child conversationId from a `GENERIC` subagent-creation record, or None."""
    content = record.get("content")
    if not isinstance(content, str) or AGY_SUBAGENT_MARKER not in content:
        return None
    match = CONVERSATION_ID_RE.search(content)
    return match.group(1) if match else None


def child_conversations(transcript_file):
    """List of `(child_conversation_id, agent_type)` dispatched via `invoke_subagent` in `transcript_file`, in order."""
    children = []
    seen = set()
    pending_roles = []
    try:
        raw_lines = pathlib.Path(transcript_file).read_bytes().splitlines()
    except OSError:
        return []
    for line in raw_lines:
        record = transcript_lines.parse_object(line)
        if not is_agy_record(record):
            continue
        kind = record.get("type")
        if kind == "PLANNER_RESPONSE":
            pending_roles.extend(_invoked_subagent_roles(record))
        elif kind == "GENERIC":
            child_id = _created_subagent_id(record)
            if child_id is None:
                continue
            role = pending_roles.pop(0) if pending_roles else AGY_DEFAULT_AGENT_TYPE
            if child_id not in seen:
                seen.add(child_id)
                children.append((child_id, role))
    return children


def generic_error_text(record):
    """Non-empty error text when an agy `GENERIC` row represents a failed tool call, else None."""
    error = record.get("error")
    if isinstance(error, str) and error.strip():
        return error.strip()
    if error:
        return json.dumps(error, ensure_ascii=False)
    content = record.get("content")
    if not isinstance(content, str):
        return None
    exit_match = EXIT_CODE_RE.search(content)
    if exit_match and int(exit_match.group(1)) != 0:
        return f"Exit code {exit_match.group(1)}"
    return None
