"""reader_moments.py: the moments file of one hillclimb read run, `<run folder>/moments.jsonl`. Owner of the file and
its only writer; every other module reads it through `load`. It is the one state file of a run that holds transcript
text (the moments' quotes, and the call targets in mechanical lines). Standard library, `read_run_store` and
`script_utils`."""
import collections
import json
import os
from typing import NamedTuple

import read_run_store
import script_utils

RUN_GROUP = "run"
MOMENT_RECORD = "moment"
DONE_RECORD = "done"
MECHANICAL_RECORD = "mechanical"
FILE_MODE = 0o600
INPUT_KEYS = ("kind", "file", "page", "row", "times", "target", "what", "quote")
TEXT_KEYS = tuple(key for key in INPUT_KEYS if key not in ("page", "row"))
INPUT_FORM = (f"one JSON object per line with exactly the keys {', '.join(INPUT_KEYS)} "
              "(page an integer of 1 or more, or null; row an integer or null; the rest non-empty text)")
ROW_FORM = "a `moment`, `done` or `mechanical` record with exactly its keys"
RECORD_KEYS = {
    MOMENT_RECORD: {"record", "group", *INPUT_KEYS},
    DONE_RECORD: {"record", "group", "count"},
    MECHANICAL_RECORD: {"record", "kind", "harness", "line"},
}


class MomentsError(read_run_store.RunStoreError):
    """A moments line or file that does not have the expected form. The message says where."""


class SaveResult(NamedTuple):
    """What `save` did: moments written, moments already saved, and the group's moment count after the save."""
    saved: int
    already_saved: int
    group_total: int


class KindCount(NamedTuple):
    """The moment rows and the non-harness mechanical rows of one kind."""
    moments: int
    mechanical: int


class KindCounts(NamedTuple):
    """`KindCount` of each kind, sorted by kind, and the number of harness mechanical rows."""
    by_kind: dict
    harness: int


def moments_file(run_id):
    """The path of the run's moments file."""
    return read_run_store.run_dir(run_id) / "moments.jsonl"


def _input_problem(found):
    """What is wrong with one parsed stdin line; None when it has the input form."""
    if not isinstance(found, dict):
        return "not a JSON object"
    if set(found) != set(INPUT_KEYS):
        return f"keys are {sorted(found)}"
    for key in TEXT_KEYS:
        if not isinstance(found[key], str) or not found[key]:
            return f"`{key}` is not non-empty text"
    page = found["page"]
    if page is not None and (not script_utils.is_int(page) or page < 1):
        return "`page` is not an integer of 1 or more, or null"
    row = found["row"]
    if row is not None and not script_utils.is_int(row):
        return "`row` is not an integer or null"
    return None


def _parse_line(number, line):
    try:
        found = json.loads(line)
    except ValueError as error:
        raise MomentsError(f"stdin line {number}: not JSON ({error}); expected {INPUT_FORM}") from error
    problem = _input_problem(found)
    if problem:
        raise MomentsError(f"stdin line {number}: {problem}; expected {INPUT_FORM}")
    return {key: found[key] for key in INPUT_KEYS}


def parse_lines(text):
    """The stdin lines of `text` as moment dicts with the input keys, blank lines left out. Raises MomentsError naming
    the stdin line number and the expected form."""
    moments = []
    for number, line in enumerate(text.split("\n"), 1):
        if not line.strip():
            continue
        moments.append(_parse_line(number, line))
    return moments


def _row_problem(row):
    record = row.get("record")
    keys = RECORD_KEYS.get(record)
    if keys is None:
        return f"unknown record {record!r}"
    if set(row) != keys:
        return f"a `{record}` record has the keys {sorted(row)}"
    return None


def load(run_id):
    """The rows of the run's moments file, in order; [] when the file is absent. Raises MomentsError for a row that is
    no `moment`, `done` or `mechanical` record with exactly its keys, naming the file and the row's number."""
    rows_file = moments_file(run_id)
    rows = read_run_store.read_rows(rows_file)
    for number, row in enumerate(rows, 1):
        problem = _row_problem(row)
        if problem:
            raise MomentsError(f"{rows_file} line {number}: {problem}; expected {ROW_FORM}")
    return rows


def _append_new(run_id, rows):
    """The one writer: create the file with mode 0600 when absent, then append each row."""
    rows_file = moments_file(run_id)
    rows_file.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(rows_file, os.O_CREAT | os.O_WRONLY, FILE_MODE)
    os.close(descriptor)
    for row in rows:
        script_utils.append_jsonl(rows_file, row)


def save(run_id, group, moments, done):
    """Save the moments (dicts with the input keys) of `group` that equal no saved moment of the group and no earlier
    moment of the call, then a done row when `done` and the group has none with this count. Returns a SaveResult."""
    saved_rows = load(run_id)
    rows = [{"record": MOMENT_RECORD, "group": group, **moment} for moment in moments]
    new_rows, already_saved = script_utils.split_new(rows, saved_rows)
    group_total = counts_by_group(saved_rows).get(group, 0) + len(new_rows)
    to_write = list(new_rows)
    done_row = {"record": DONE_RECORD, "group": group, "count": group_total}
    if done and done_row not in saved_rows:
        to_write.append(done_row)
    _append_new(run_id, to_write)
    return SaveResult(len(new_rows), already_saved, group_total)


def mechanical_row(kind, harness, line):
    """The row of one mechanical waste moment: its kind, whether the harness caused it, its printed line."""
    return {"record": MECHANICAL_RECORD, "kind": kind, "harness": harness, "line": line}


def save_mechanical(run_id, rows):
    """Save each `mechanical_row` of `rows` that equals no saved row and no earlier row of the call. Returns (written,
    already saved)."""
    saved_rows = load(run_id)
    new_rows, already_saved = script_utils.split_new(rows, saved_rows)
    _append_new(run_id, new_rows)
    return len(new_rows), already_saved


def done_groups(rows):
    """The set of groups that a done row names."""
    return {row["group"] for row in rows if row["record"] == DONE_RECORD}


def counts_by_group(rows):
    """{group: moment rows}, sorted by group, from the moment rows only."""
    counts = collections.Counter(row["group"] for row in rows if row["record"] == MOMENT_RECORD)
    sorted_counts = sorted(counts.items())
    return dict(sorted_counts)


def counts_by_kind(rows):
    """The KindCounts of `rows`: for each kind, sorted, its moment rows and its non-harness mechanical rows apart, and
    the number of harness mechanical rows."""
    moments = collections.Counter()
    mechanical = collections.Counter()
    harness = 0
    for row in rows:
        if row["record"] == MOMENT_RECORD:
            moments[row["kind"]] += 1
        elif row["record"] == MECHANICAL_RECORD and row["harness"]:
            harness += 1
        elif row["record"] == MECHANICAL_RECORD:
            mechanical[row["kind"]] += 1
    kinds = sorted(set(moments) | set(mechanical))
    return KindCounts({kind: KindCount(moments[kind], mechanical[kind]) for kind in kinds}, harness)


def matches_reader_moment(rows, file, row, quote):
    """Whether a moment row of a reader's group (any group but `run`) has this file label, row and quote. Mechanical
    rows are ignored."""
    for found in rows:
        if found["record"] != MOMENT_RECORD or found["group"] == RUN_GROUP:
            continue
        if found["file"] == file and found["row"] == row and found["quote"] == quote:
            return True
    return False


def counts_text(run_id, groups, rows):
    """The `check` line with the moments path and the moment count of each of `groups`, then of `run`."""
    counts = counts_by_group(rows)
    parts = [f"{name} {counts.get(name, 0)}" for name in [*groups, RUN_GROUP]]
    return f"moments: {moments_file(run_id)}: {', '.join(parts)}"


def kinds_text(rows):
    """The `check` line with the count of each kind, the mechanical rows of a kind in brackets, and the harness
    total."""
    counts = counts_by_kind(rows)
    parts = []
    for kind, count in counts.by_kind.items():
        part = f"{kind} {count.moments}"
        if count.mechanical:
            part += f" (+{count.mechanical} mechanical)"
        parts.append(part)
    return f"kinds: {', '.join(parts) or 'none'}; harness {counts.harness}"
