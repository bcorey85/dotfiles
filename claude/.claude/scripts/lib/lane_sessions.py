"""lane_sessions.py: the lane sessions a session started. Two optional sources: the lane entries whose
`orchestrator` key is the session (`lane_entries.all_entries`), and the branches of the `herdr-worktree` calls in the
session's own transcript. A session with no lane gives none, and works with no lanes folder and no git.

A lane session of a branch is a top-level transcript that is no subprocess child, with an mtime after the call or the
entry's start, whose first `gitBranch` within the first BRANCH_SEARCH_BYTES is the branch. A session forked from the
current one holds the parent's rows first, so any of its rows may hold the branch (within BRANCH_SEARCH_BYTES when the
file is old). When the current session is itself a fork, a call whose row its parent's transcript also holds is the
parent's and is skipped, unless that row is only in an old copy of the parent, which is not read. A lane's own lanes
are not followed. Standard library, `lane_entries`, `run_transcripts`, `script_utils`, `session_registry`,
`bash_ast`, `command_words`, `launched_command`, `transcript_lines`, `api_error_stop` and `iso_time`."""

from typing import NamedTuple

import api_error_stop
import bash_ast
import command_words
import iso_time
import lane_entries
import run_transcripts
import script_utils
import session_registry
import transcript_lines
from launched_command import command_call_statements

LAUNCHER = "herdr-worktree"
VALUE_OPTIONS = ("--prompt", "--prompt-file", "--base")
HELP_OPTIONS = ("--help", "-h")
BRANCH_SEARCH_BYTES = 4 * 1024 * 1024


class LaneBranchError(Exception):
    """A herdr-worktree call whose branch cannot be read. The message names the transcript row."""


class LaneCall(NamedTuple):
    """A lane branch and the epoch second after which its session's file was written: the call's, or the entry's."""

    branch: str
    started: float


class LaneScan(NamedTuple):
    """The lane sessions found, the lane branches with none, and notes on what was not read."""

    sessions: list
    branches_without_session: list
    notes: list


def lane_sessions(session_id, heads, until_epoch=None, since_epoch=None):
    """The LaneScan of the lanes that session `session_id` started. `heads` is the command's
    `run_transcripts.HeadCache`. A transcript call made after `until_epoch` (when given) is skipped before its branch
    is read, and so is a lane entry started after it. A file last written before `since_epoch` is old: an old fork
    parent is not read whole, the first-branch search stops at BRANCH_SEARCH_BYTES in every file, and the any-row search
    of a forked lane stops there only in an old file. Raises LaneBranchError for
    a call whose branch the shell expands (`call_branch`)."""
    sessions = []
    covered = set()
    notes = []
    calls = _entry_calls(session_id, until_epoch, sessions, covered, notes)
    transcript_calls, call_notes = _transcript_calls(session_id, until_epoch, heads, since_epoch)
    calls.extend(transcript_calls)
    notes.extend(call_notes)
    head_table = _HeadTable(session_id, heads, since_epoch)
    without_session = []
    for call in _earliest_by_branch(calls):
        found = head_table.branch_sessions(call)
        sessions.extend(found)
        if found:
            covered.add(call.branch)
        elif call.branch not in covered:
            without_session.append(call.branch)
    notes.extend(head_table.notes)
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


def _transcript_calls(session_id, until_epoch, heads, since_epoch):
    """(calls, notes): the LaneCall of each herdr-worktree call the session made itself: a row that a session it was
    forked from also holds is the parent's call, unless that row is only in an old copy of the parent. An old copy of
    the session's own transcript is skipped with a note. A row after `until_epoch` is left out."""
    inherited, notes = _parent_row_ids(session_id, heads, since_epoch)
    own_copies = session_registry.session_transcripts(session_id)
    if any(run_transcripts.written_before(copy, since_epoch) for copy in own_copies):
        notes.append(
            f"session {session_id} has a transcript last written before the window that is not read; "
            "the launcher calls in it are not counted"
        )
    calls = []
    for number, row in _launcher_rows(session_id, since_epoch):
        if _row_id(row) in inherited:
            continue
        row_epoch = api_error_stop.record_epoch(row)
        if until_epoch is not None and row_epoch is not None and row_epoch > until_epoch:
            continue
        calls.extend(_row_calls(row, number))
    return calls, notes


def _launcher_rows(session_id, since_epoch):
    """(line number, row) of each row of the session's transcripts whose line names the launcher, read line by line. A
    copy last written before `since_epoch` is skipped."""
    needle = LAUNCHER.encode()
    for transcript in session_registry.session_transcripts(session_id):
        if run_transcripts.written_before(transcript, since_epoch):
            continue
        with open(transcript, "rb") as handle:
            for number, line in enumerate(handle, 1):
                if needle not in line:
                    continue
                row = transcript_lines.parse_object(line)
                if row is not None:
                    yield number, row


def _fork_parents_of(transcript, heads, since_epoch):
    """The sessions a transcript was forked from: every `derived-from` row of the whole file, or only its head rows
    when the file is old."""
    if not run_transcripts.written_before(transcript, since_epoch):
        return run_transcripts.whole_file_fork_parents(transcript)
    rows = heads.rows(transcript)
    return run_transcripts.fork_parents(rows or [])


def _parent_row_ids(session_id, heads, since_epoch):
    """(ids, notes): the ids of the launcher rows in the transcripts of the sessions that `session_id` was forked
    from, and a note for each fork parent with a file that is old and so not read whole. The fork link may follow
    the inherited rows, so a file written in the window is read whole."""
    ids = set()
    notes = []
    for transcript in session_registry.session_transcripts(session_id):
        for parent in _fork_parents_of(transcript, heads, since_epoch):
            copies = session_registry.session_transcripts(parent)
            if any(run_transcripts.written_before(copy, since_epoch) for copy in copies):
                notes.append(
                    f"fork parent {parent} has a transcript last written before the window that is not "
                    "read; lanes of its rows join the run"
                )
            ids.update(_row_id(parent_row) for _number, parent_row in _launcher_rows(parent, since_epoch))
    ids.discard(None)
    return ids, list(dict.fromkeys(notes))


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
        parsed = bash_ast.read_command(command)
        for statement, index in command_call_statements(parsed, LAUNCHER):
            branch = call_branch(statement.words[index + 1 :], number, statement.word_nodes[index + 1 :])
            if branch is not None:
                row_epoch = api_error_stop.record_epoch(row)
                calls.append(LaneCall(branch, row_epoch or 0.0))
    return calls


def _branch_position(arguments):
    """The position of the one bare word among a call's arguments, None when there is none."""
    skip_next = False
    for position, argument in enumerate(arguments):
        if skip_next:
            skip_next = False
        elif argument in VALUE_OPTIONS:
            skip_next = True
        elif not argument.startswith("-"):
            return position
    return None


def _branch_node(branch_word, row_number):
    """The word node of a branch word read on its own, as `echo <word>` reads it."""
    parsed = bash_ast.read_command("echo " + branch_word)
    if not parsed.readable or len(parsed.statements) != 1 or len(parsed.statements[0].word_nodes) != 2:
        raise LaneBranchError(
            f"transcript row {row_number} calls {LAUNCHER} with a branch the script cannot read; give the session ids"
        )
    return parsed.statements[0].word_nodes[1]


def call_branch(arguments, row_number, nodes=None):
    """The branch a herdr-worktree call names: the one bare word, or None when the call has none or asks for help.
    `--prompt`, `--prompt-file` and `--base` take a value; the other options take none. `nodes` are the word nodes of
    `arguments` as the call's statement holds them; without them the branch word is read alone. Raises
    LaneBranchError for a branch the shell expands: a `$` or backtick substitution, a leading `~`, an unquoted glob
    character or qualifier `(`, a leading `=command`, or a brace list."""
    if any(argument in HELP_OPTIONS for argument in arguments):
        return None
    position = _branch_position(arguments)
    if position is None:
        return None
    branch_word = arguments[position]
    branch_node = nodes[position] if nodes is not None else _branch_node(branch_word, row_number)
    if command_words.has_substitution_or_tilde(branch_node) or command_words.unquoted_expanding_word(branch_node):
        raise LaneBranchError(
            f"transcript row {row_number} calls {LAUNCHER} with a branch the script cannot read "
            "(it holds a substitution, a tilde, a glob, an =command or a brace list); "
            "give the session ids"
        )
    return branch_word


class _Head(NamedTuple):
    """What one top-level file says: whether a session started it as a subprocess (read from its head), and the
    sessions it was forked from (read from every `derived-from` row of the whole file, or only its head rows when the
    file is old; empty for a child, which is never read further)."""

    is_child: bool
    forked_from: tuple


class _HeadTable:
    """What each top-level file says (`_Head`), read once, for every branch of one `lane_sessions` call."""

    def __init__(self, session_id, head_cache, since_epoch):
        self.session_id = session_id
        self.head_cache = head_cache
        self.since_epoch = since_epoch
        self.files = [file for file in run_transcripts.top_level_files() if file.stem != session_id]
        self.mtimes = {file: run_transcripts.file_mtime_or_zero(file) for file in self.files}
        self.heads = {}
        self.first_branches = {}
        self.notes = []
        self.noted = set()

    def _note_stopped(self, transcript_file):
        """Note, once for each session, that the branch search of its file stopped at BRANCH_SEARCH_BYTES."""
        if transcript_file.stem in self.noted:
            return
        self.noted.add(transcript_file.stem)
        self.notes.append(
            f"lane search stopped at {BRANCH_SEARCH_BYTES} bytes of session {transcript_file.stem} "
            "before the branch was found"
        )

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
            forked_from = _fork_parents_of(transcript_file, self.head_cache, self.since_epoch)
        except OSError:
            forked_from = run_transcripts.fork_parents(rows)
        return _Head(is_child, tuple(forked_from))

    def _holds_branch(self, transcript_file, head, branch):
        try:
            if self.session_id in head.forked_from:
                return self._any_row_holds(transcript_file, branch)
            return self._first_branch(transcript_file) == branch
        except OSError:
            return False

    def _any_row_holds(self, transcript_file, branch):
        """Whether any row of the file holds the branch: the whole file, or its first BRANCH_SEARCH_BYTES when the
        file is old."""
        limit = None
        if run_transcripts.written_before(transcript_file, self.since_epoch):
            limit = BRANCH_SEARCH_BYTES
        needle = transcript_lines.field_needle("gitBranch", branch)
        with transcript_lines.mapped_file(transcript_file) as mapped:
            if not mapped:
                return False
            if mapped.find(needle, 0, limit if limit is not None else len(mapped)) != -1:
                return True
            if limit is not None and len(mapped) > limit:
                self._note_stopped(transcript_file)
        return False

    def _first_branch(self, transcript_file):
        if transcript_file not in self.first_branches:
            branch, stopped = _first_branch(transcript_file)
            if stopped:
                self._note_stopped(transcript_file)
            self.first_branches[transcript_file] = branch
        return self.first_branches[transcript_file]


def _first_branch(transcript_file):
    """(branch, stopped): the first `gitBranch` of the file, read line by line from its first BRANCH_SEARCH_BYTES;
    `stopped` is True when that limit ended the search with no answer."""
    read_bytes = 0
    with open(transcript_file, "rb") as handle:
        while read_bytes < BRANCH_SEARCH_BYTES:
            line = handle.readline(BRANCH_SEARCH_BYTES - read_bytes)
            if not line:
                return None, False
            read_bytes += len(line)
            row = transcript_lines.parse_object(line)
            if row is not None and isinstance(row.get("gitBranch"), str):
                return row["gitBranch"], False
        return None, bool(handle.read(1))
