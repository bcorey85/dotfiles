"""lane_sessions.py: the lane sessions a session started. Two optional sources: the lane entries whose `orchestrator` is
the session (`lane_entries.all_entries`), and the branches of the `herdr-worktree` calls in the session's own
transcript. A session with no lane gives none, and works with no lanes folder and no git.

A lane session of a branch is a top-level transcript that is no subprocess child, with an mtime after the call or the
entry's start, whose first `gitBranch` is the branch. A session forked from the current one holds the parent's rows
first, so any of its rows may hold the branch. When the current session is itself a fork, a call whose row its parent's
transcript also holds is the parent's and is skipped. A lane's own lanes are not followed. Standard library,
`lane_entries`, `run_transcripts`, `script_utils`, `session_registry`, `shell_command_words`, `shell_expansion`,
`transcript_lines`, `api_error_stop` and `iso_time`."""
import pathlib
from typing import NamedTuple

import api_error_stop
import iso_time
import lane_entries
import run_transcripts
import script_utils
import session_registry
import shell_expansion
import transcript_lines
from shell_command_words import command_call_arguments

LAUNCHER = "herdr-worktree"
VALUE_OPTIONS = ("--prompt", "--prompt-file", "--base")
HELP_OPTIONS = ("--help", "-h")


class LaneBranchError(Exception):
    """A herdr-worktree call whose branch cannot be read. The message names the transcript row."""


class LaneCall(NamedTuple):
    """A lane branch and the epoch second after which its session's file was written: the call's, or the entry's."""
    branch: str
    started: float


class LaneScan(NamedTuple):
    """The lane sessions found, the lane branches with none, and what could not be read."""
    sessions: list
    branches_without_session: list
    notes: list


def lane_sessions(session_id, heads, until_epoch=None):
    """The LaneScan of the lanes that session `session_id` started. `heads` is the command's
    `run_transcripts.HeadCache`. A transcript call made after `until_epoch` (when given) is skipped before its branch
    is read, and so is a lane entry started after it. Raises LaneBranchError for a call whose branch the shell
    expands (`call_branch`)."""
    sessions = []
    covered = set()
    notes = []
    calls = _entry_calls(session_id, until_epoch, sessions, covered, notes)
    calls.extend(_transcript_calls(session_id, until_epoch))
    head_table = _HeadTable(session_id, heads)
    without_session = []
    for call in _earliest_by_branch(calls):
        found = head_table.branch_sessions(call)
        sessions.extend(found)
        if found:
            covered.add(call.branch)
        elif call.branch not in covered:
            without_session.append(call.branch)
    unique_sessions = list(dict.fromkeys(sessions))
    return LaneScan(unique_sessions, without_session, notes)


def _earliest_by_branch(calls):
    """One LaneCall for each branch, in the order of first appearance, with the earliest start."""
    earliest = {}
    for call in calls:
        known = earliest.get(call.branch)
        if known is None or call.started < known.started:
            earliest[call.branch] = call
    return list(earliest.values())


def _entry_calls(session_id, until_epoch, sessions, covered, notes):
    """The LaneCall of each lane entry that session `session_id` owns and started no later than `until_epoch` (when
    given); an entry's own session id goes into `sessions` and its branch into `covered` when that session has a
    transcript."""
    try:
        entries = lane_entries.all_entries()
    except lane_entries.LaneFileError as error:
        notes.append(f"lane entries not read: {error}")
        return []
    calls = []
    for entry in entries:
        if entry.get("orchestrator") != session_id:
            continue
        started = iso_time.parse_zoned_iso_timestamp(entry["started_at"]).timestamp()
        if until_epoch is not None and started > until_epoch:
            continue
        entry_session = entry.get("session_id")
        if entry_session:
            sessions.append(entry_session)
            if session_registry.session_transcripts(entry_session):
                covered.add(entry["branch"])
        calls.append(LaneCall(entry["branch"], started))
    return calls


def _transcript_calls(session_id, until_epoch):
    """The LaneCall of each herdr-worktree call the session made itself: a row that a session it was forked from also
    holds is the parent's call. A row after `until_epoch` is left out."""
    inherited = _parent_row_ids(session_id)
    calls = []
    for number, row in _launcher_rows(session_id):
        if _row_id(row) in inherited:
            continue
        row_epoch = api_error_stop.record_epoch(row)
        if until_epoch is not None and row_epoch is not None and row_epoch > until_epoch:
            continue
        calls.extend(_row_calls(row, number))
    return calls


def _launcher_rows(session_id):
    """(line number, row) of each row of the session's transcripts whose line names the launcher."""
    for transcript in session_registry.session_transcripts(session_id):
        for number, line in enumerate(transcript.read_bytes().split(b"\n"), 1):
            if LAUNCHER.encode() not in line:
                continue
            row = transcript_lines.parse_object(line)
            if row is not None:
                yield number, row


def _parent_row_ids(session_id):
    """The ids of the launcher rows in the transcripts of the sessions that `session_id` was forked from. The fork
    link may follow the inherited rows, so the whole transcript is read."""
    ids = set()
    for transcript in session_registry.session_transcripts(session_id):
        for parent in _whole_file_fork_parents(transcript):
            ids.update(_row_id(parent_row) for _number, parent_row in _launcher_rows(parent))
    ids.discard(None)
    return ids


def _whole_file_fork_parents(transcript):
    """The sessions the transcript was forked from, read from every `derived-from` row of the whole file."""
    with transcript_lines.mapped_file(transcript) as mapped:
        link_rows = [found.record for found in transcript_lines.records_forward(mapped, b'"derived-from"')]
    return run_transcripts.fork_parents(link_rows)


def _row_id(row):
    """The assistant message id of a row, else its uuid; None when it has neither."""
    message = row.get("message")
    if isinstance(message, dict) and isinstance(message.get("id"), str):
        return message["id"]
    if isinstance(row.get("uuid"), str):
        return row["uuid"]
    return None


def _row_calls(row, number):
    if row.get("type") != "assistant":
        return []
    calls = []
    for _name, tool_input in script_utils.record_tool_calls(row):
        command = tool_input.get("command")
        if not isinstance(command, str):
            continue
        for arguments in command_call_arguments(command, LAUNCHER):
            branch = call_branch(arguments, number)
            if branch is not None:
                row_epoch = api_error_stop.record_epoch(row)
                calls.append(LaneCall(branch, row_epoch or 0.0))
    return calls


def call_branch(arguments, row_number):
    """The branch a herdr-worktree call names: the one bare word, or None when the call has none or asks for help.
    `--prompt`, `--prompt-file` and `--base` take a value; the other options take none. Raises LaneBranchError for a
    branch the shell expands: a `$` or backtick substitution, a leading `~`, an unquoted glob character or qualifier
    `(`, a leading `=command`, or a brace list."""
    if any(argument in HELP_OPTIONS for argument in arguments):
        return None
    words = []
    skip_next = False
    for argument in arguments:
        if skip_next:
            skip_next = False
        elif argument in VALUE_OPTIONS:
            skip_next = True
        elif not argument.startswith("-"):
            words.append(argument)
    if not words:
        return None
    branch_word = words[0]
    if shell_expansion.has_substitution_or_tilde(branch_word) or shell_expansion.unquoted_expanding_word(branch_word):
        raise LaneBranchError(f"transcript row {row_number} calls {LAUNCHER} with a branch the script cannot read "
                              "(it holds a substitution, a tilde, a glob, an =command or a brace list); "
                              "give the session ids")
    return branch_word


class _Head(NamedTuple):
    """What one top-level file says: whether a session started it as a subprocess (read from its head), and the
    sessions it was forked from (read from every `derived-from` row of the whole file; empty for a child, which is
    never read further)."""
    is_child: bool
    forked_from: tuple


class _HeadTable:
    """What each top-level file says (`_Head`), read once, for every branch of one `lane_sessions` call."""

    def __init__(self, session_id, head_cache):
        self.session_id = session_id
        self.head_cache = head_cache
        self.files = [file for file in run_transcripts.top_level_files() if file.stem != session_id]
        self.mtimes = {file: run_transcripts.file_mtime_or_zero(file) for file in self.files}
        self.heads = {}
        self.first_branches = {}

    def branch_sessions(self, call):
        found = []
        for transcript_file in self.files:
            if self.mtimes[transcript_file] <= call.started:
                continue
            head = self._head(transcript_file)
            if head.is_child:
                continue
            if self._holds_branch(transcript_file, head, call.branch):
                found.append(transcript_file.stem)
        return found

    def _head(self, transcript_file):
        if transcript_file not in self.heads:
            self.heads[transcript_file] = self._read_head(transcript_file)
        return self.heads[transcript_file]

    def _read_head(self, transcript_file):
        rows = self.head_cache.rows(transcript_file)
        if rows is None:
            return _Head(False, ())
        is_child = run_transcripts.child_of_rows(transcript_file, rows) is not None
        if is_child:
            return _Head(True, ())
        try:
            forked_from = _whole_file_fork_parents(transcript_file)
        except OSError:
            forked_from = run_transcripts.fork_parents(rows)
        return _Head(is_child, tuple(forked_from))

    def _holds_branch(self, transcript_file, head, branch):
        try:
            if self.session_id in head.forked_from:
                return _any_row_holds(transcript_file, branch)
            return self._first_branch(transcript_file) == branch
        except OSError:
            return False

    def _first_branch(self, transcript_file):
        if transcript_file not in self.first_branches:
            self.first_branches[transcript_file] = _first_branch(transcript_file)
        return self.first_branches[transcript_file]


def _any_row_holds(transcript_file, branch):
    needle = transcript_lines.field_needle("gitBranch", branch)
    with transcript_lines.mapped_file(pathlib.Path(transcript_file)) as mapped:
        return bool(mapped) and mapped.find(needle) != -1


def _first_branch(transcript_file):
    with open(transcript_file, "rb") as handle:
        for line in handle:
            row = transcript_lines.parse_object(line)
            if row is not None and isinstance(row.get("gitBranch"), str):
                return row["gitBranch"]
    return None
