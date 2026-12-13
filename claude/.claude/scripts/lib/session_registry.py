"""session_registry.py: the live Claude Code session registry and the config folders it sits in.

A live session has one `<pid>.json` row in the sessions folder (fields `name`, `sessionId`, `pid`);
`row_for_name` and `row_for_session_id` find one live row; `live_row` finds the one session a name or id names.
The sessions and projects folders are under `$CLAUDE_CONFIG_DIR` when it is set, else under the home config
folder. Standard library and `process_group`, `script_utils` and `transcript_lines` only (none imports any other
toolkit module at load time)."""

import json
import os
import pathlib

import script_utils
import transcript_lines
from process_group import pid_is_alive

FILE_WRITE_TOOLS = frozenset({"Edit", "Write", "MultiEdit", "NotebookEdit"})


def config_dir_override():
    """`$CLAUDE_CONFIG_DIR` as a path, or None when it is unset or empty."""
    config_dir = os.environ.get("CLAUDE_CONFIG_DIR")
    if not config_dir:
        return None
    return pathlib.Path(config_dir)


def sessions_dir():
    """The live-session registry folder: `$CLAUDE_CONFIG_DIR/sessions`, else the home config's sessions folder."""
    override = config_dir_override()
    if override is not None:
        return override / "sessions"
    return pathlib.Path.home() / ".claude" / "sessions"


def config_dir():
    """The config folder: the one that holds the sessions folder."""
    return sessions_dir().parent


def projects_dir():
    """The transcript folder: `projects` in the config folder."""
    return config_dir() / "projects"


def session_transcripts(session_id):
    """Every `<session_id>.jsonl` transcript under any project folder, sorted by path."""
    return sorted(projects_dir().glob(f"*/{session_id}.jsonl"))


def session_subagents_dir(session_id):
    """The `subagents` folder of a session's transcripts (first match under any project), None when it has none."""
    for folder in projects_dir().glob(f"*/{session_id}/subagents"):
        return folder
    return None


def live_session_rows():
    """The readable `<pid>.json` rows of the registry folder whose pid is alive. A row that is not a JSON object with
    an integer `pid` (not a bool) is not a registry row (the folder also holds `.key` files) and is left out."""
    rows = []
    for row_file in sorted(sessions_dir().glob("*.json")):
        try:
            row = json.loads(row_file.read_text())
        except (OSError, ValueError):
            continue
        if not isinstance(row, dict):
            continue
        pid = row.get("pid")
        if isinstance(pid, int) and not isinstance(pid, bool) and pid_is_alive(pid):
            rows.append(row)
    return rows


def identified_session_rows():
    """The live rows (as `live_session_rows`) that hold a non-empty string `sessionId`.

    A row without one is no session.
    """
    return [row for row in live_session_rows() if isinstance(row.get("sessionId"), str) and row["sessionId"]]


def row_for_name(name):
    """The first live row (file order, as `live_session_rows`) named `name`; None when none is."""
    for row in live_session_rows():
        if row.get("name") == name:
            return row
    return None


def row_for_session_id(session_id):
    """The one live row whose `sessionId` equals `session_id`; None when no live row holds it."""
    for row in live_session_rows():
        if row.get("sessionId") == session_id:
            return row
    return None


def process_start_epoch(session_id):
    """When the live process of `session_id` started, in epoch seconds (the row's `startedAt` is in milliseconds).
    None when no live row holds the id or `startedAt` is not a number (a bool is not one)."""
    row = row_for_session_id(session_id)
    if row is None:
        return None
    started_at = row.get("startedAt")
    if isinstance(started_at, bool) or not isinstance(started_at, (int, float)):
        return None
    return started_at / 1000


class SessionLookupError(Exception):
    """A session name or id that does not name exactly one live session, or a live session that cannot own a lane.
    The message says why; the refusals of `live_row` and of a session with no name list the live names."""


def live_names(rows):
    """The sorted, distinct non-empty string names of `rows`."""
    names = {row["name"] for row in rows if isinstance(row.get("name"), str) and row["name"]}
    return sorted(names)


def live_names_text(rows):
    """The live names of `rows` joined by `, `, or `none`."""
    return ", ".join(live_names(rows)) or "none"


def live_row(name_or_id):
    """The live row of the session `name_or_id` names: an exact session id first, else a name that one session holds
    (several rows of one id are one session). Rows without a non-empty string `sessionId` are not sessions. Raises
    SessionLookupError for empty text, no match, or a name that several sessions hold."""
    rows = identified_session_rows()
    names_text = live_names_text(rows)
    if not name_or_id:
        raise SessionLookupError(f"a session name or id is needed; live sessions: {names_text}")

    for row in rows:
        if row["sessionId"] == name_or_id:
            return row

    named = [row for row in rows if row.get("name") == name_or_id]
    session_ids = sorted({row["sessionId"] for row in named})
    if len(session_ids) == 1:
        return named[0]
    if session_ids:
        raise SessionLookupError(
            f"{len(session_ids)} live sessions are named {name_or_id} "
            f"({', '.join(session_ids)}); give a session id; live sessions: {names_text}"
        )
    raise SessionLookupError(f"no live session has the name or id {name_or_id}; live sessions: {names_text}")


def other_live_sessions_in(folder, own_session_id):
    """Every live registry row of a session other than `own_session_id` whose `cwd` is `folder` or inside it, in
    registry order. A row with no string `cwd` is no match."""
    folder_path = pathlib.Path(folder).resolve()
    found = []
    for row in live_session_rows():
        if row.get("sessionId") == own_session_id:
            continue
        cwd = row.get("cwd")
        if not isinstance(cwd, str) or not cwd:
            continue
        if pathlib.Path(cwd).resolve().is_relative_to(folder_path):
            found.append(row)
    return found


def session_transcript(session_id):
    """The transcript file of a session (first match in sorted order under any project), None when it has none or
    `session_id` is not a non-empty string."""
    if not isinstance(session_id, str) or not session_id:
        return None
    found = session_transcripts(session_id)
    if not found:
        return None
    return found[0]


def session_and_subagent_transcripts(session_id):
    """The transcript of a session and the transcripts of its subagents (coder dispatches edit through them); empty
    when the session has no main transcript."""
    transcript = session_transcript(session_id)
    if transcript is None:
        return []
    subagent_pattern = pathlib.Path(script_utils.subagent_transcript_path(str(transcript), "*"))
    subagent_matches = subagent_pattern.parent.glob(subagent_pattern.name)
    subagent_transcripts = sorted(subagent_matches)
    return [transcript, *subagent_transcripts]


def holder_label(row):
    """What names the live session of a registry row: its name, else its session id, else its pid, else
    `unknown session`."""
    pid = row.get("pid")
    return row.get("name") or row.get("sessionId") or (f"pid {pid}" if pid is not None else "unknown session")


def session_display_name(session_id):
    """The name ListAgents shows for a live Claude Code session, read from the live registry rows. None when no
    live row holds that session id with a non-empty name."""
    for row in live_session_rows():
        if row.get("sessionId") == session_id and row.get("name"):
            return row["name"]
    return None


def live_owner_label(session_id):
    """How a lane's owner prints: the live name of `session_id`, else the id when a live row holds it with no name,
    else None when no live row holds it."""
    live_name = session_display_name(session_id)
    if live_name:
        return live_name
    if row_for_session_id(session_id) is not None:
        return session_id
    return None


def wrote_inside(session_id, folder):
    """True when the session or one of its subagents made an Edit, Write, MultiEdit or NotebookEdit call on a file
    inside `folder`. False for a session with no transcript or with no such call."""
    folder_path = pathlib.Path(folder).resolve()
    for transcript in session_and_subagent_transcripts(session_id):
        with transcript_lines.mapped_file(transcript) as mapped:
            for found in transcript_lines.records_forward(mapped, b'"tool_use"'):
                for block in script_utils.record_blocks(found.record, "tool_use"):
                    if block.get("name") not in FILE_WRITE_TOOLS:
                        continue
                    tool_input = script_utils.block_input(block)
                    target = tool_input.get("file_path") or tool_input.get("notebook_path")
                    if isinstance(target, str) and pathlib.Path(target).resolve().is_relative_to(folder_path):
                        return True
    return False


def checkout_holder_refusal(repo, own_session_id, caller):
    """The refusal text when another live session holds `repo` (its cwd is `repo` or inside it, and it has written a
    file inside `repo`), naming each holder; None when no other live session holds `repo` or `own_session_id` is
    empty. A session that only reads the checkout, such as a peer review working in its own worktree, holds nothing.
    Linked worktrees are their own checkouts with their own `repo` path, so a session in another worktree never
    matches."""
    if not own_session_id:
        return None
    in_checkout = other_live_sessions_in(repo, own_session_id)
    others = [row for row in in_checkout if wrote_inside(row.get("sessionId"), repo)]
    if not others:
        return None
    holders = ", ".join(dict.fromkeys(holder_label(row) for row in others))
    return (
        f"{caller}: checkout {repo} is already held by live session {holders}. "
        "One live session per checkout: start work in a separate worktree, or close the other session first."
    )
