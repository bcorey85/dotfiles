"""unread_overwrite.py: the deny reason for a Write that would replace a file the writing session has not seen in its
current state. Owner of that check. Standard library, `transcript_lines` and `transcript_time` (standard library and
`iso_time` only) at import; script_utils and session_registry load only when a subagent transcript, a call line to pair
or a last-writer name is needed.

A session has seen the current content when its transcript holds a Read, Write or Edit result of the path, or an
@-mentioned file attachment of it, stamped at or after the file's mtime. A result is recorded in one of two shapes:
a user line with `toolUseResult` (read by `result_stamp`), or a successful user line without it, paired with its
Read, Write or Edit call by tool_use id (read by `paired_result`). A Bash command's own edit of the path, which Claude
Code records as `bashEditDiff`, counts as a write.
"""
import math
import os
import pathlib
import stat

import transcript_lines
import transcript_time

CALL_KINDS = {"Read": "read", "Write": "write", "Edit": "write"}

DENY_TEXT = ("[unread-overwrite] {file_path} exists and this session has not read it since it last changed "
             "({writer}). Read it first, then Edit it or Write the merged text, so the other writer's content is kept.")
# A Claude Write or Edit result, or a Bash edit record, names a writer; a Bash redirect, an editor, a script or an ended
# session leaves none.
NO_SESSION_WRITER = ("no live Claude session's Write, Edit or Bash edit record of it was found; a Bash command "
                     "(this session's included), an editor, a script or an ended session changed it")


class TranscriptStampError(ValueError):
    """A transcript line that matches the path has no readable timestamp."""


def is_file_attachment_of(attachment, file_path):
    """True when `attachment` is an @-mentioned full file read of `file_path`."""
    if not isinstance(attachment, dict) or attachment.get("type") != "file":
        return False
    content = attachment.get("content")
    if not isinstance(content, dict):
        return False
    attached_file = content.get("file")
    return isinstance(attached_file, dict) and attached_file.get("filePath") == file_path


def is_bash_edit_of(tool_result, file_path):
    """True when a user line's `toolUseResult.bashEditDiff.files` lists `file_path`."""
    bash_edit = tool_result.get("bashEditDiff")
    if not isinstance(bash_edit, dict):
        return False
    edited_files = bash_edit.get("files")
    if not isinstance(edited_files, list):
        return False
    return any(isinstance(entry, dict) and entry.get("filePath") == file_path for entry in edited_files)


def result_stamp(line_object, file_path, kinds, transcript):
    """The timestamp (epoch seconds) of a transcript line that is a tool result or an @-mentioned file of `file_path`,
    else None. `kinds` is the set of result shapes that count: "read" (a user line's `toolUseResult.file.filePath`,
    or an attachment line's `attachment.content.file.filePath`) and "write" (a user line's `toolUseResult.filePath`,
    the Write and Edit results, or a `toolUseResult.bashEditDiff.files[]` entry of the path, a Bash edit).
    Raises TranscriptStampError, naming `transcript`, when a matching line has no readable timestamp."""
    line_type = line_object.get("type")
    if line_type == "attachment":
        is_read = is_file_attachment_of(line_object.get("attachment"), file_path)
        is_write = False
    elif line_type == "user":
        tool_result = line_object.get("toolUseResult")
        if not isinstance(tool_result, dict):
            return None
        read_file = tool_result.get("file")
        is_read = isinstance(read_file, dict) and read_file.get("filePath") == file_path
        is_write = tool_result.get("filePath") == file_path or is_bash_edit_of(tool_result, file_path)
    else:
        return None
    if not (("read" in kinds and is_read) or ("write" in kinds and is_write)):
        return None
    return stamp_of(line_object, file_path, transcript)


def stamp_of(line_object, file_path, transcript):
    """The timestamp (epoch seconds) of a matched transcript line. Raises TranscriptStampError, naming `transcript`,
    when the line has no readable timestamp."""
    stamp_text = line_object.get("timestamp")
    try:
        return transcript_time.epoch_of_timestamp(stamp_text)
    except (ValueError, AttributeError) as error:
        raise TranscriptStampError(f"{transcript}: a result of {file_path} has an unreadable timestamp {stamp_text!r}; "
                                   f"expected an ISO 8601 string such as 2026-11-15T06:22:12.305Z") from error


def milliseconds_of_mtime(mtime):
    """The mtime in whole milliseconds, the precision of a transcript timestamp."""
    return math.floor(mtime * 1000)


def milliseconds_of_stamp(stamp):
    """A transcript timestamp in whole milliseconds."""
    return round(stamp * 1000)


def recorded_result(mapped, file_path, kinds, transcript):
    """(line end, stamp) of the last result of `file_path` on a line with `toolUseResult`, or in an attachment, else
    None. A line that is not JSON is skipped: a transcript line can be cut mid-write."""
    needle = transcript_lines.field_needle("filePath", file_path)
    for found in transcript_lines.records_backward(mapped, needle):
        stamp = result_stamp(found.record, file_path, kinds, transcript)
        if stamp is not None:
            return found.end, stamp
    return None


def matching_call_ids(record, file_path, kinds):
    """The ids of the Read, Write and Edit calls of `file_path` (of a kind in `kinds`) in an assistant record, last
    block first. Any other record type gives [] before script_utils loads."""
    if record.get("type") != "assistant":
        return []
    import script_utils
    call_ids = []
    for block in reversed(script_utils.record_blocks(record, "tool_use")):
        call_kind = CALL_KINDS.get(block.get("name"))
        if call_kind not in kinds:
            continue
        if script_utils.block_input(block).get("file_path") != file_path:
            continue
        call_id = block.get("id")
        if isinstance(call_id, str):
            call_ids.append(call_id)
    return call_ids


def is_success_of(record, call_id):
    """True when `record` is a user line with no `toolUseResult` key and a `tool_result` block of `call_id` that is
    not an error."""
    if record.get("type") != "user" or "toolUseResult" in record:
        return False
    import script_utils
    for block in script_utils.record_blocks(record, "tool_result"):
        if block.get("tool_use_id") == call_id and not block.get("is_error"):
            return True
    return False


def paired_result(mapped, start, file_path, kinds, transcript):
    """The stamp of the successful result with no `toolUseResult` of the last call of `file_path` at or after offset
    `start` that has one, found by the call's tool_use id, else None. Calls are ordered by call line, so parallel
    results written in reverse order give the earlier stamp."""
    needle = transcript_lines.field_needle("file_path", file_path)
    for call in transcript_lines.records_backward(mapped, needle, start, also=b'"tool_use"'):
        for call_id in matching_call_ids(call.record, file_path, kinds):
            id_needle = transcript_lines.field_needle("tool_use_id", call_id)
            for found in transcript_lines.records_forward(mapped, id_needle, call.end):
                if is_success_of(found.record, call_id):
                    return stamp_of(found.record, file_path, transcript)
    return None


def last_result_stamp(transcript, file_path, kinds):
    """The timestamp of the result of `file_path` that decides, searched from the end of the transcript file, else
    None. The last recorded result (`recorded_result`) is read first, then a result with no `toolUseResult` of a call
    made after that line; the second wins. A call made before that line is not paired."""
    with transcript_lines.mapped_file(transcript) as mapped:
        recorded = recorded_result(mapped, file_path, kinds, transcript)
        start = recorded[0] if recorded else 0
        paired = paired_result(mapped, start, file_path, kinds, transcript)
        if paired is not None:
            return paired
        return recorded[1] if recorded else None


def writing_transcript(hook):
    """The transcript of the writing session, or of its subagent when the hook event names an `agent_id`."""
    if not hook.get("agent_id"):
        return hook["transcript_path"]
    import script_utils
    return script_utils.agent_transcript_path(hook)


def live_session_transcripts():
    """(transcript, writer name) for each live session and each of its subagents. Only live sessions are read: a
    global scan of every transcript is too slow for a hook that runs on every Write. A session is named by its
    ListAgents name, else its id; a subagent by its agent id and its parent session."""
    import script_utils
    import session_registry
    subagent_name = script_utils.subagent_transcript_name("*")
    found = []
    for row in session_registry.live_session_rows():
        session_id = row.get("sessionId")
        if not isinstance(session_id, str) or not session_id:
            continue
        session_name = session_registry.holder_label(row)
        for transcript in session_registry.session_transcripts(session_id):
            found.append((transcript, session_name))
        subagents_dir = session_registry.session_subagents_dir(session_id)
        if subagents_dir is None:
            continue
        for transcript in subagents_dir.glob(subagent_name):
            agent_id = transcript.stem.removeprefix(script_utils.SUBAGENT_NAME_PREFIX)
            found.append((transcript, f"subagent {agent_id} of {session_name}"))
    return found


def candidate_transcripts(mtime):
    """(transcript, writer name) for every live session and subagent transcript modified at or after `mtime`, newest
    first. A transcript that vanishes between the listing and the stat is left out: the lookup only names a writer,
    and must not cancel the deny."""
    found = []
    for candidate, name in live_session_transcripts():
        try:
            modified = candidate.stat().st_mtime
        except FileNotFoundError:
            continue
        if modified >= mtime:
            found.append((modified, candidate, name))
    found.sort(key=lambda entry: entry[0], reverse=True)
    return [(candidate, name) for _, candidate, name in found]


def last_writer(file_path, mtime, own_transcript):
    """The name of the session or subagent whose transcript (modified since `mtime`) holds a Write or Edit result, or
    a Bash edit record, of the path at or after `mtime`. NO_SESSION_WRITER when none does."""
    own_resolved = pathlib.Path(own_transcript).resolve() if own_transcript else None
    mtime_ms = milliseconds_of_mtime(mtime)
    for candidate, name in candidate_transcripts(mtime):
        if candidate.resolve() == own_resolved:
            continue
        try:
            stamp = last_result_stamp(candidate, file_path, {"write"})
        except FileNotFoundError:
            # The transcript vanished between the listing and the read. Any other OSError (a permission error)
            # reaches writer_description, which names it in the deny.
            continue
        if stamp is None or milliseconds_of_stamp(stamp) < mtime_ms:
            continue
        return name
    return NO_SESSION_WRITER


def unread_overwrite_reason(file_path, hook):
    """The deny text for a Write of `file_path` by the session or subagent that the hook event `hook` names, else
    None. None when the target is missing, not a regular file or empty, when no transcript is named, or when the
    session has seen the current content. Raises OSError when the transcript cannot be read, and TranscriptStampError
    when a result line of the path has no readable timestamp."""
    if not file_path or not hook.get("transcript_path"):
        return None
    try:
        file_stat = os.stat(file_path)
    except OSError:
        return None
    if not stat.S_ISREG(file_stat.st_mode) or file_stat.st_size == 0:
        return None
    transcript = writing_transcript(hook)
    # An unreadable transcript raises OSError; the gate fails open on it and names the error on stderr.
    seen = last_result_stamp(transcript, file_path, {"read", "write"})
    if seen is not None and milliseconds_of_stamp(seen) >= milliseconds_of_mtime(file_stat.st_mtime):
        return None
    writer_text = writer_description(file_path, file_stat.st_mtime, transcript)
    return DENY_TEXT.format(file_path=file_path, writer=writer_text)


def writer_description(file_path, mtime, own_transcript):
    """The deny text's account of the writer. A crash in the lookup keeps the deny: the lookup only names the writer,
    so the deny text says the writer could not be looked up and names the error."""
    try:
        writer = last_writer(file_path, mtime, own_transcript)
    except Exception as error:
        return f"writer could not be looked up ({type(error).__name__}: {error})"
    if writer == NO_SESSION_WRITER:
        return NO_SESSION_WRITER
    return f"last written by {writer}"
