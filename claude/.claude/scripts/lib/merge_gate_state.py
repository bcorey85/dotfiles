"""merge_gate_state.py: persistent state for merge_gate.py — pause file, merge/revert history, and 30-day revert rate.

State lives under `$MERGE_GATE_STATE_DIR` when set, else `<config_dir>/state/merge-gate` (normally
`~/.claude/state/merge-gate`)."""

import contextlib
import datetime
import json
import os
import pathlib
from typing import NamedTuple

import file_lock
import iso_time
import script_utils
import session_registry

STATE_DIR_ENV = "MERGE_GATE_STATE_DIR"
PAUSE_FILE_NAME = "paused"
HISTORY_FILE_NAME = "history.jsonl"
LOCK_FILE_NAME = "merge-gate.lock"
LOCK_TIMEOUT_SECONDS = 30
EVENT_MERGE = "merge"
EVENT_REVERT = "revert"
EVENT_RESUME = "resume"
REVERT_RATE_WINDOW_DAYS = 30
REVERT_RATE_THRESHOLD = 0.20
REVERT_RATE_MIN_MERGES = 5


class RevertRate(NamedTuple):
    """30-day revert rate of gate merges and whether it reached the self-pause threshold."""

    merges: int
    reverted: int
    rate: float
    window_days: int
    threshold: float
    min_merges: int
    over_threshold: bool


def state_dir():
    """Folder holding the merge gate's pause file and history log."""
    override = os.environ.get(STATE_DIR_ENV)
    if override:
        return pathlib.Path(override).expanduser()
    return session_registry.config_dir() / "state" / "merge-gate"


def pause_file_path():
    """Path of the file whose presence pauses merge_gate.py."""
    return state_dir() / PAUSE_FILE_NAME


def history_file_path():
    """Path of the JSONL log of gate merges and gate reverts."""
    return state_dir() / HISTORY_FILE_NAME


def lock_file_path():
    """Path of the lock file serializing merge_gate and merge_gate_revert operations on main/push."""
    return state_dir() / LOCK_FILE_NAME


@contextlib.contextmanager
def hold_lock(timeout_seconds=LOCK_TIMEOUT_SECONDS):
    """Hold an exclusive lock on the merge gate's lock file."""
    target = lock_file_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    with file_lock.hold_exclusive(target, timeout_seconds):
        yield


def utc_now(now=None):
    """`now` as a UTC datetime, defaulting to the current UTC time."""
    if now is None:
        return datetime.datetime.now(datetime.timezone.utc)
    if now.tzinfo is None:
        return now.replace(tzinfo=datetime.timezone.utc)
    return now.astimezone(datetime.timezone.utc)


def pause_reason():
    """Reason text from the pause file when the gate is paused, else None."""
    target = pause_file_path()
    if not target.exists():
        return None
    text = target.read_text(encoding="utf-8").strip()
    return text or "paused"


def pause_gate(reason, now=None):
    """Write the pause file atomically with a timestamped reason; return its path."""
    target = pause_file_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    stamp = iso_time.utc_millisecond_text(utc_now(now))
    body = f"{stamp} {reason.strip()}\n"
    script_utils.write_text_atomically(target, body)
    return target


def resume_gate(now=None):
    """Remove the pause file and record a resume marker so prior reverts do not immediately re-trigger self-pause.
    Return True when the gate was paused, False when it was already active."""
    target = pause_file_path()
    if not target.exists():
        return False
    target.unlink()
    record_gate_resume(now=now)
    return True


def append_history_row(row):
    """Append one JSON object line to the history file, creating parent folders if needed."""
    target = history_file_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(row, sort_keys=True) + "\n")


def record_merge(commit, base, main, now=None):
    """Record a commit pushed by merge_gate.py and the main checkout of the repo it landed in."""
    append_history_row(
        {
            "at": iso_time.utc_millisecond_text(utc_now(now)),
            "base": base,
            "commit": commit,
            "event": EVENT_MERGE,
            "main": str(main),
        }
    )


def record_revert(reverted_commit, revert_commit, now=None):
    """Record a revert commit pushed by merge_gate_revert.py."""
    append_history_row(
        {
            "at": iso_time.utc_millisecond_text(utc_now(now)),
            "event": EVENT_REVERT,
            "revert_commit": revert_commit,
            "reverted_commit": reverted_commit,
        }
    )


def record_gate_resume(now=None):
    """Record a manual resume of the merge gate."""
    append_history_row(
        {
            "at": iso_time.utc_millisecond_text(utc_now(now)),
            "event": EVENT_RESUME,
        }
    )


def load_history():
    """All valid JSON object rows from history.jsonl, in file order."""
    target = history_file_path()
    if not target.exists():
        return []
    rows = []
    for line in target.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        try:
            parsed = json.loads(stripped)
        except json.JSONDecodeError:
            continue
        if isinstance(parsed, dict):
            rows.append(parsed)
    return rows


def newest_unreverted_merge(main=None):
    """Newest `merge` row whose commit has no `revert` row, or None. With `main`, a row naming another main checkout
    is passed over."""
    rows = load_history()
    reverted = {
        row.get("reverted_commit")
        for row in rows
        if row.get("event") == EVENT_REVERT and isinstance(row.get("reverted_commit"), str)
    }
    for row in reversed(rows):
        if row.get("event") != EVENT_MERGE:
            continue
        if main and row.get("main", main) != main:
            continue
        commit = row.get("commit")
        if isinstance(commit, str) and commit not in reverted:
            return row
    return None


def has_merge_row(commit):
    """True when a merge history row already names `commit`."""
    return any(row.get("event") == EVENT_MERGE and row.get("commit") == commit for row in load_history())


def has_revert_row(commit):
    """True when a revert history row already names `commit` as the reverted commit."""
    return any(row.get("event") == EVENT_REVERT and row.get("reverted_commit") == commit for row in load_history())


def row_timestamp(row):
    """Parsed UTC datetime of a history row's `at` field, or None."""
    raw = row.get("at")
    if not isinstance(raw, str):
        return None
    try:
        return iso_time.parse_zoned_iso_timestamp(raw).astimezone(datetime.timezone.utc)
    except iso_time.IsoTimestampError:
        return None


def revert_rate(
    now=None,
    window_days=REVERT_RATE_WINDOW_DAYS,
    threshold=REVERT_RATE_THRESHOLD,
    min_merges=REVERT_RATE_MIN_MERGES,
    since_resume=False,
):
    """Compute reverted gate merges over gate merges in the trailing `window_days` days. When `since_resume` is True,
    only merges and reverts recorded after the latest `resume` marker are counted."""
    cutoff = utc_now(now) - datetime.timedelta(days=window_days)
    rows = load_history()
    if since_resume:
        resume_indexes = [index for index, row in enumerate(rows) if row.get("event") == EVENT_RESUME]
        if resume_indexes:
            last_resume_index = resume_indexes[-1]
            resumed_at = row_timestamp(rows[last_resume_index])
            if resumed_at is not None and resumed_at > cutoff:
                cutoff = resumed_at
            rows = rows[last_resume_index + 1 :]
    merged_commits = set()
    for row in rows:
        if row.get("event") != EVENT_MERGE:
            continue
        moment = row_timestamp(row)
        commit = row.get("commit")
        if moment is not None and moment >= cutoff and isinstance(commit, str):
            merged_commits.add(commit)
    reverted_commits = {
        row.get("reverted_commit")
        for row in rows
        if row.get("event") == EVENT_REVERT and row.get("reverted_commit") in merged_commits
    }
    merges = len(merged_commits)
    reverted = len(reverted_commits)
    rate = (reverted / merges) if merges else 0.0
    over = merges >= min_merges and rate >= threshold
    return RevertRate(
        merges=merges,
        reverted=reverted,
        rate=rate,
        window_days=window_days,
        threshold=threshold,
        min_merges=min_merges,
        over_threshold=over,
    )


def format_rate_line(reading):
    """One-line human summary of a RevertRate."""
    percent = round(reading.rate * 100, 1)
    threshold_percent = round(reading.threshold * 100, 1)
    return (
        f"merge-gate revert rate ({reading.window_days}d): {reading.reverted}/{reading.merges} "
        f"({percent}%; threshold {threshold_percent}%, min {reading.min_merges} merges)"
    )


def check_and_self_pause(
    now=None, window_days=REVERT_RATE_WINDOW_DAYS, threshold=REVERT_RATE_THRESHOLD, min_merges=REVERT_RATE_MIN_MERGES
):
    """Check the 30-day revert rate since the last resume; pause the gate when at or past the threshold. Return
    (RevertRate, reason|None)."""
    reading = revert_rate(
        now=now, window_days=window_days, threshold=threshold, min_merges=min_merges, since_resume=True
    )
    if not reading.over_threshold:
        return reading, None
    percent = round(reading.rate * 100, 1)
    threshold_percent = round(reading.threshold * 100, 1)
    reason = (
        f"auto-paused: {reading.window_days}d revert rate {percent}% "
        f"({reading.reverted}/{reading.merges}) reached threshold {threshold_percent}%"
    )
    if pause_reason() is None:
        pause_gate(reason, now=now)
    return reading, reason
