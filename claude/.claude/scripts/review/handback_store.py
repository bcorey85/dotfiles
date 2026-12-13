#!/usr/bin/env python3
"""handback_store.py: the per-session store of hand-back rows (the open-child and taskstop block records).
The store is one append-only JSON-lines file per session under $HANDBACK_STORE_DIR
(default ~/.claude/state/handback)."""

import os
import pathlib
import sys
import time

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parent / folder) for folder in (".", "../lib")]
import script_utils

STALE_STORE_SECONDS = 7 * 86400


def store_dir():
    override = os.environ.get("HANDBACK_STORE_DIR")
    return pathlib.Path(override) if override else pathlib.Path.home() / ".claude" / "state" / "handback"


def session_file(session_id):
    suffix = ".jsonl"
    path = script_utils.state_file_path(store_dir(), session_id, suffix)
    if not path.name[: -len(suffix)].strip("._"):
        raise ValueError("session id is empty")
    return path


ANY_AGENT = object()


def session_rows(session_id, kind=None, agent_id=ANY_AGENT):
    """The rows of the session's file in append order, only those of `kind` and of `agent_id` when given. Raises
    ValueError for an empty session id. `agent_id=None` selects the rows that name no agent."""
    return [
        row
        for row in script_utils.read_jsonl(session_file(session_id))
        if (kind is None or row.get("kind") == kind) and (agent_id is ANY_AGENT or row.get("agent_id") == agent_id)
    ]


def was_recorded(session_id, agent_id, kind):
    """True when the session's file holds a row of this kind from this agent."""
    return bool(session_rows(session_id, kind, agent_id))


def prune_stale(keep):
    """Deletes session files older than STALE_STORE_SECONDS, except `keep`, the file the caller is about to append
    to."""
    cutoff = time.time() - STALE_STORE_SECONDS
    directory = store_dir()
    if not directory.is_dir():
        return
    for path in directory.glob("*.jsonl"):
        if path == keep:
            continue
        try:
            if path.stat().st_mtime < cutoff:
                path.unlink()
        except OSError:
            pass


def record(session_id, kind, **fields):
    """Append one row to `session_id`'s file. A caller may name another session's file."""
    row = {"kind": kind, "ts": time.time(), "session_id": session_id, **fields}
    own_file = session_file(session_id)
    prune_stale(keep=own_file)
    script_utils.append_jsonl(own_file, row)
    return row
