"""reader_compaction.py: which prints of a hillclimb run a compacted reader lost. A print id is in the page header, so
it is in the tool_result row that carried the page to the reader. A print is lost when a `compact_boundary` system row
or an `isCompactSummary` row follows that row in the same transcript file. The transcripts of a session are its
top-level file and its subagent files (`run_transcripts.every_transcript_of`). Standard library, `run_transcripts`,
`read_run_store`, `script_utils` and `transcript_lines`."""

import collections
import re

import read_run_store
import run_transcripts
import script_utils
import transcript_lines

LOST = "lost"
HELD = "held"
NO_TRANSCRIPT_HOLDS = "no transcript holds it"
NOT_LOOKED_UP = "not looked up"
COMPACT_BOUNDARY = "compact_boundary"
TOOL_RESULT_WORD = b"tool_result"
GENERIC_WORD = b"GENERIC"
COMPACT_WORDS = (COMPACT_BOUNDARY.encode(), b"isCompactSummary", b"CHECKPOINT")
VERDICT_PRIORITY = {NOT_LOOKED_UP: 0, NO_TRANSCRIPT_HOLDS: 1, HELD: 2, LOST: 3}
PRINT_HEADER = re.compile(read_run_store.PRINT_MARK.pattern.encode())


def _merge_fallback_verdicts(verdicts, updates):
    for print_id, verdict in updates.items():
        current = verdicts.get(print_id, NOT_LOOKED_UP)
        if verdict in (HELD, LOST) and VERDICT_PRIORITY[verdict] > VERDICT_PRIORITY[current]:
            verdicts[print_id] = verdict


def look_up(prints, since_epoch=None, fallback_sessions=()):
    """{print id: verdict} for each print of `prints`, a list of dicts with `print_id` and `session` (None when the call
    had no session id). A verdict is LOST, HELD (a transcript holds it and no compaction follows), NO_TRANSCRIPT_HOLDS
    (the session has transcripts and none holds it, or all were last written before `since_epoch` and are not opened)
    or NOT_LOOKED_UP (no session id, or the session has no transcript). When a print has no `session`,
    `fallback_sessions` are searched if given, upgrading NOT_LOOKED_UP only when a transcript holds the print."""
    by_session = collections.defaultdict(set)
    unscoped = set()
    verdicts = {}
    for print_row in prints:
        session = print_row.get("session")
        if not session:
            unscoped.add(print_row["print_id"])
            verdicts[print_row["print_id"]] = NOT_LOOKED_UP
            continue
        by_session[session].add(print_row["print_id"])
    for session, print_ids in by_session.items():
        verdicts.update(_session_verdicts(session, print_ids, since_epoch))
    if unscoped and fallback_sessions:
        for session in fallback_sessions:
            _merge_fallback_verdicts(verdicts, _session_verdicts(session, unscoped, since_epoch))
    return verdicts


def _session_verdicts(session, print_ids, since_epoch):
    files = [transcript.path for transcript in run_transcripts.every_transcript_of(session)]
    if not files:
        return dict.fromkeys(print_ids, NOT_LOOKED_UP)
    verdicts = dict.fromkeys(print_ids, NO_TRANSCRIPT_HOLDS)
    for file in files:
        if run_transcripts.written_before(file, since_epoch):
            continue
        try:
            lines = file.read_bytes().split(b"\n")
        except OSError:
            continue
        for print_id, verdict in file_verdicts(lines, print_ids).items():
            if verdicts[print_id] != LOST:
                verdicts[print_id] = verdict
    return verdicts


def file_verdicts(lines, print_ids):
    """{print id: LOST or HELD} for the ids that a tool_result line of `lines` holds: LOST when a compaction row
    follows that line."""
    positions = print_positions(lines, print_ids)
    if not positions:
        return {}
    last_compaction = max(compaction_positions(lines), default=-1)
    return {print_id: LOST if last_compaction > number else HELD for print_id, number in positions.items()}


def print_positions(lines, print_ids):
    """{print id: the index of the first line of `lines` that is a tool_result row holding it} for the ids that some
    line holds."""
    wanted = set(print_ids)
    found = {}
    for number, line in enumerate(lines):
        if TOOL_RESULT_WORD not in line and GENERIC_WORD not in line:
            continue
        header_ids = {match.decode() for match in PRINT_HEADER.findall(line)}
        if not header_ids & wanted:
            continue
        row = transcript_lines.parse_object(line)
        if row is None:
            continue
        for print_id in _ids_in_tool_results(row, wanted):
            found.setdefault(print_id, number)
    return found


def compaction_positions(lines):
    """The indexes of the lines of `lines` that are a compaction row: a `system` row with the subtype
    `compact_boundary`, or a row with `isCompactSummary` true."""
    found = []
    for number, line in enumerate(lines):
        if not any(word in line for word in COMPACT_WORDS):
            continue
        row = transcript_lines.parse_object(line)
        if row is not None and is_compaction_row(row):
            found.append(number)
    return found


def is_compaction_row(row):
    """Whether a parsed transcript row is a compaction boundary, compaction summary, or agy CHECKPOINT."""
    if row.get("type") == "system" and row.get("subtype") == COMPACT_BOUNDARY:
        return True
    if row.get("type") == "CHECKPOINT":
        return True
    return row.get("isCompactSummary") is True


def _ids_in_tool_results(row, print_ids):
    held = set()
    for block in script_utils.record_blocks(row, "tool_result"):
        content = str(block.get("content"))
        content_ids = set(read_run_store.PRINT_MARK.findall(content))
        held.update(content_ids & print_ids)
    if row.get("type") == "GENERIC":
        content = row.get("content")
        if isinstance(content, str):
            content_ids = set(read_run_store.PRINT_MARK.findall(content))
            held.update(content_ids & print_ids)
    return held


def not_looked_up_line(pages):
    """The one check line for the pages whose reader was not looked up; None when there are none."""
    if not pages:
        return None
    return (
        f"note: {pages} pages counted read with no look at their reader (the call had no session id, or the "
        "session has no transcript)"
    )
