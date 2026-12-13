"""run_transcripts.py: the transcripts, stored results and workers of Claude Code sessions, read straight from the
projects folder (`session_registry.projects_dir`).

A session's transcripts are its top-level file `<projects>/*/<id>.jsonl` and every `*.jsonl` below
`<projects>/*/<id>/` outside `tool-results`.
Workers are the review loop's headless sessions: a subprocess child (its `derived-from` row names the parent) whose
`custom-title` starts `child of `. A subprocess child with no such title is a bench run and is counted, not read.
Standard library, `api_error_stop`, `loop_transcript`, `script_utils`, `session_registry` and
`transcript_lines`."""

import dataclasses
import pathlib
import re
from typing import NamedTuple

import agy_transcripts
import api_error_stop
import loop_transcript
import script_utils
import session_registry
import transcript_lines

HEAD_BYTES = 256 * 1024
TOP_LEVEL = "top-level"
UNKNOWN_AGENT_TYPE = "unknown agent type"
DERIVED_FROM = "derived-from"
SUBPROCESS = "subprocess"
FORK = "fork"
TOOL_RESULTS = "tool-results"
WORKER_TITLE_START = "child of "
WORKER_TYPE_START = "worker: "
TITLE_BRACKET = re.compile(r"\(([^()]*)\)\s*$")


class Transcript(NamedTuple):
    """One transcript file of a run: its path, the session that owns it, its agent type, and whether it is the
    top-level file of a session (a worker's file is top-level)."""

    path: pathlib.Path
    session_id: str
    agent_type: str
    top_level: bool


class StoredResult(NamedTuple):
    """One file of a session's `tool-results` folder: its path, the session, the project folder it sits in, and its
    name (the path below `tool-results`, as posix)."""

    path: pathlib.Path
    session_id: str
    project: str
    name: str


class Child(NamedTuple):
    """A subprocess child of a session, from the head of its file. `title` and `setting` are None when it has none."""

    session_id: str
    path: pathlib.Path
    parents: tuple
    title: str | None
    setting: str | None


@dataclasses.dataclass
class RunFiles:
    """Everything a set of sessions holds: its transcripts, stored results and other files (name, bytes), and the
    number and bytes of the bench children that were not read."""

    transcripts: list
    stored: list
    other_files: list
    bench_count: int
    bench_bytes: int


def _agy_transcripts_of(session_id):
    """Top-level and child `invoke_subagent` transcripts of an agy conversation id, in discovery order."""
    top_path = agy_transcripts.transcript_path(session_id)
    if top_path is None:
        return []
    found = [Transcript(top_path, session_id, TOP_LEVEL, True)]
    seen = {session_id}
    queue = [(top_path, session_id)]
    while queue:
        current_path, _current_id = queue.pop(0)
        for child_id, agent_type in agy_transcripts.child_conversations(current_path):
            if child_id in seen:
                continue
            seen.add(child_id)
            child_path = agy_transcripts.transcript_path(child_id)
            if child_path is None:
                continue
            found.append(Transcript(child_path, session_id, agent_type, False))
            queue.append((child_path, child_id))
    return found


def every_transcript_of(session_id):
    """Every transcript of one session, top-level files first, each folder in path order."""
    found = []
    for top_file in session_registry.session_transcripts(session_id):
        found.append(Transcript(top_file, session_id, TOP_LEVEL, True))
    for folder in sorted(session_registry.projects_dir().glob(f"*/{session_id}")):
        for nested in sorted(folder.rglob("*.jsonl")):
            if TOOL_RESULTS in nested.parts:
                continue
            agent_type = nested_agent_type(nested)
            found.append(Transcript(nested, session_id, agent_type, False))
    found.extend(_agy_transcripts_of(session_id))
    return found


def nested_agent_type(transcript_file):
    """`agentType` of the `<name>.meta.json` beside a subagent file; UNKNOWN_AGENT_TYPE when it has none or it is not
    readable."""
    agent_type = loop_transcript.agent_meta(transcript_file).get("agentType")
    if not isinstance(agent_type, str) or not agent_type:
        return UNKNOWN_AGENT_TYPE
    return agent_type


def stored_results(session_id):
    """The StoredResult of each file of `<projects>/*/<id>/tool-results/` and its subfolders, in path order."""
    found = []
    for folder in sorted(session_registry.projects_dir().glob(f"*/{session_id}/{TOOL_RESULTS}")):
        for item in sorted(item for item in folder.rglob("*") if item.is_file()):
            name = item.relative_to(folder).as_posix()
            found.append(StoredResult(item, session_id, folder.parent.parent.name, name))
    return found


def stored_file_paths(session_id, name):
    """The files named `name` in the `tool-results` folders of a session, one for each project folder that holds one."""
    found = []
    for folder in sorted(session_registry.projects_dir().glob(f"*/{session_id}/{TOOL_RESULTS}")):
        candidate = folder / name
        try:
            inside = candidate.is_file() and candidate.resolve().is_relative_to(folder.resolve())
        except OSError:
            # A name the file system refuses (a part over 255 bytes) is a file that is not there.
            continue
        if inside:
            found.append(candidate)
    return found


def other_files(session_id):
    """(path, bytes) of each file in the session folders that is neither a transcript nor a stored result."""
    found = []
    for folder in sorted(session_registry.projects_dir().glob(f"*/{session_id}")):
        for item in sorted(folder.rglob("*")):
            if not item.is_file() or item.suffix == ".jsonl" or TOOL_RESULTS in item.parts:
                continue
            found.append((item, item.stat().st_size))
    return found


def head_rows(transcript_file):
    """The parsed rows before the first user or assistant row, reading no more than HEAD_BYTES of the file. A line cut
    by the limit is dropped."""
    rows = []
    read_bytes = 0
    with open(transcript_file, "rb") as handle:
        while read_bytes < HEAD_BYTES:
            line = handle.readline(HEAD_BYTES - read_bytes)
            if not line:
                break
            read_bytes += len(line)
            if not line.endswith(b"\n") and read_bytes >= HEAD_BYTES:
                break
            row = transcript_lines.parse_object(line)
            if row is None:
                continue
            if row.get("type") in script_utils.CONVERSATION_RECORD_TYPES:
                break
            rows.append(row)
    return rows


class HeadCache:
    """The head rows of top-level files, each file read once. One cache serves every question of one command."""

    def __init__(self):
        self.cached = {}

    def rows(self, transcript_file):
        """`head_rows` of the file; None when it cannot be read."""
        if transcript_file not in self.cached:
            try:
                self.cached[transcript_file] = head_rows(transcript_file)
            except OSError:
                self.cached[transcript_file] = None
        return self.cached[transcript_file]


def read_child(transcript_file, heads):
    """The Child that the head of a top-level file describes, or None when it is no subprocess child."""
    rows = heads.rows(transcript_file)
    if rows is None:
        return None
    return child_of_rows(transcript_file, rows)


def child_of_rows(transcript_file, rows):
    """The Child that the head `rows` of a top-level file describe, or None when it is no subprocess child."""
    parents = []
    title = None
    setting = None
    for row in rows:
        parents.extend(derived_parents(row, SUBPROCESS))
        if row.get("type") == "custom-title" and isinstance(row.get("customTitle"), str):
            title = row["customTitle"]
        elif row.get("type") == "agent-setting" and isinstance(row.get("agentSetting"), str):
            setting = row["agentSetting"]
    if not parents:
        return None
    return Child(transcript_file.stem, transcript_file, tuple(parents), title, setting)


def derived_parents(row, via):
    """The session ids that a `derived-from` row names with the link `via` (SUBPROCESS or FORK); none for any other
    row."""
    sessions = row.get("sessions") if row.get("type") == DERIVED_FROM else None
    if not isinstance(sessions, list):
        return []
    return [
        entry["id"]
        for entry in sessions
        if isinstance(entry, dict) and entry.get("via") == via and isinstance(entry.get("id"), str)
    ]


def fork_parents(rows):
    """The session ids that the `derived-from` rows among `rows` name with the FORK link."""
    parents = []
    for row in rows:
        parents.extend(derived_parents(row, FORK))
    return parents


def whole_file_fork_parents(transcript):
    """The sessions the transcript was forked from, read from every `derived-from` row of the whole file."""
    needle = f'"{DERIVED_FROM}"'.encode()
    with transcript_lines.mapped_file(transcript) as mapped:
        link_rows = [found.record for found in transcript_lines.records_forward(mapped, needle)]
    return fork_parents(link_rows)


def title_bracket(title):
    """The text of the final bracket of a custom title, None when it has none."""
    bracket = TITLE_BRACKET.search(title or "")
    return bracket.group(1) if bracket else None


def worker_agent_type(child):
    """`worker: <the title's bracket> <agent setting>`, with `unknown` for a part the child's head lacks."""
    bracket = title_bracket(child.title)
    return f"{WORKER_TYPE_START}{bracket if bracket is not None else 'unknown'} {child.setting or 'unknown'}"


def agent_name(agent_type):
    """The agent name of an agent type: a worker's type (`worker: <bracket> <setting>`) gives its setting, any other
    type is returned as it is."""
    if not agent_type.startswith(WORKER_TYPE_START):
        return agent_type
    return agent_type[len(WORKER_TYPE_START) :].rsplit(" ", 1)[-1]


def is_worker(child):
    """Whether the child's title starts as a review-loop worker's."""
    return bool(child.title) and child.title.startswith(WORKER_TITLE_START)


def file_size_or_zero(file):
    """The size in bytes of a file, 0 when it cannot be read."""
    try:
        return file.stat().st_size
    except OSError:
        return 0


def file_mtime_or_zero(file):
    """The modification time of a file, 0.0 when it cannot be read."""
    try:
        return file.stat().st_mtime
    except OSError:
        return 0.0


def written_before(file, epoch):
    """Whether the file's modification time is before `epoch`. False when `epoch` is None or the file cannot be read."""
    if epoch is None:
        return False
    try:
        return file.stat().st_mtime < epoch
    except OSError:
        return False


def subprocess_children(heads, cutoff=None):
    """Every subprocess child among the top-level files of the projects folder, skipping a file whose mtime is before
    `cutoff`."""
    children = []
    for transcript_file in top_level_files():
        if cutoff is not None and file_mtime_or_zero(transcript_file) < cutoff:
            continue
        child = read_child(transcript_file, heads)
        if child is not None:
            children.append(child)
    return children


def top_level_files():
    """Every top-level transcript file of the projects folder, in path order."""
    return sorted(session_registry.projects_dir().glob("*/*.jsonl"))


def first_row_epoch(transcript_file):
    """The epoch of the first timestamp in the first HEAD_BYTES of a file; None when it holds none or cannot be read."""
    try:
        with open(transcript_file, "rb") as handle:
            text = handle.read(HEAD_BYTES)
    except OSError:
        return None
    for line in text.split(b"\n"):
        row = transcript_lines.parse_object(line)
        epoch = api_error_stop.record_epoch(row) if row is not None else None
        if epoch is not None:
            return epoch
    return None


def cutoff_epoch(session_ids, since_epoch):
    """The mtime before which no file can be a child of the sessions: a child cannot end before its parent starts, and
    before `since_epoch`. None when a session's start is unknown and no `since_epoch` is given."""
    starts = []
    for session_id in session_ids:
        for top_file in session_registry.session_transcripts(session_id):
            starts.append(first_row_epoch(top_file))
        agy_top = agy_transcripts.transcript_path(session_id)
        if agy_top is not None:
            starts.append(first_row_epoch(agy_top))
    known = [start for start in starts if start is not None]
    earliest = min(known) if known and len(known) == len(starts) else None
    bounds = [bound for bound in (since_epoch, earliest) if bound is not None]
    return max(bounds) if bounds else None


def workers_and_bench(session_ids, heads, since_epoch=None):
    """(workers, bench children) under `session_ids`, workers found transitively: a worker's own workers count."""
    children = subprocess_children(heads, cutoff_epoch(session_ids, since_epoch))
    known = set(session_ids)
    workers = []
    reached = True
    while reached:
        reached = False
        for child in children:
            if child.session_id in known or not known.intersection(child.parents) or not is_worker(child):
                continue
            workers.append(child)
            known.add(child.session_id)
            reached = True
    bench = [
        child
        for child in children
        if not is_worker(child) and known.intersection(child.parents) and child.session_id not in known
    ]
    return workers, bench


def collect_run_files(session_ids, heads, since_epoch=None):
    """The RunFiles of the sessions and their workers. `heads` is the HeadCache of the command."""
    workers, bench = workers_and_bench(session_ids, heads, since_epoch)
    transcripts = []
    stored = []
    others = []
    for session_id in session_ids:
        transcripts.extend(every_transcript_of(session_id))
        stored.extend(stored_results(session_id))
        others.extend(other_files(session_id))
    for worker in workers:
        agent_type = worker_agent_type(worker)
        for item in every_transcript_of(worker.session_id):
            transcripts.append(item._replace(agent_type=agent_type) if item.top_level else item)
        stored.extend(stored_results(worker.session_id))
        others.extend(other_files(worker.session_id))
    bench_bytes = sum(file_size_or_zero(child.path) for child in bench)
    unique_transcripts = _unique(transcripts)
    stored_files = sorted(set(stored))
    return RunFiles(unique_transcripts, stored_files, others, len(bench), bench_bytes)


def _unique(transcripts):
    by_path = {}
    for transcript in transcripts:
        by_path.setdefault(transcript.path, transcript)
    return list(by_path.values())
