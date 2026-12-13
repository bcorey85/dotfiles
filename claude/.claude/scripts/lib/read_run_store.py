"""read_run_store.py: the state files of one hillclimb read run, `<cache home>/hillclimb-reads/<run id>/`.

`run.json` holds the run's transcripts and groups; `reads.jsonl` holds one row per page print,
per accepted quote and per lost print. Those two files hold ids, print ids, session ids, paths, sizes, offsets,
hashes, agent types (a worker's holds its custom title's bracket), labels, time bounds, group names, page numbers,
shown row ranges and
the process id and start time of a print's Bash call, and no transcript text. `moments.jsonl`
(`reader_moments`) holds quotes. `steering.json` and `steering-answers.json` (`steering_answers`) hold file paths and
line numbers, and no transcript text. Standard library, `file_lock`, `script_utils` and `transcript_pages`."""

import json
import re
import uuid

import file_lock
import script_utils
from transcript_pages import text_hash

RUN_ID_LENGTH = 12
RUN_ID_PATTERN = re.compile(f"[0-9a-f]{{{RUN_ID_LENGTH}}}")
PRINT_ROW = "print"
QUOTE_ROW = "quote"
NOT_PRINTED = "not printed"
NO_QUOTE = "no quote"
CHANGED = "changed since it was read"
LOST = "its reader compacted after it"
NO_TRANSCRIPT = "no transcript holds its print"
NO_GROUP = "it is in no group"
LOST_ROW = "lost"
REF_PREFIX = "ref:"
PRINT_ID_LENGTH = 16
LOCK_TIMEOUT_SECONDS = 10
PRINT_MARK = re.compile(f"print ([0-9a-f]{{{PRINT_ID_LENGTH}}})")


def print_mark(print_id):
    """The words of a page header that carry the print id: `print <id>`. `PRINT_MARK` reads them back."""
    return f"print {print_id}"


class RunStoreError(Exception):
    """A run id that names no run, or a run file that cannot be read. The message says which."""


def new_run_id():
    """A new random run id."""
    return uuid.uuid4().hex[:RUN_ID_LENGTH]


def run_dir(run_id):
    """The folder of a run. Raises RunStoreError for text that is no run id."""
    if not RUN_ID_PATTERN.fullmatch(str(run_id)):
        raise RunStoreError(f"{run_id!r} is not a run id ({RUN_ID_LENGTH} hex characters)")
    return script_utils.xdg_cache_home() / "hillclimb-reads" / run_id


def _reads_file(run_id):
    return run_dir(run_id) / "reads.jsonl"


def _is_print_of(row, body_hash):
    return row.get("kind") == PRINT_ROW and row.get("hash") == body_hash


def _is_quote_of(row, body_hash):
    return row.get("kind") == QUOTE_ROW and row.get("page_hash") == body_hash


def write_run(run_id, run):
    """Save the run's `run.json` in one atomic write."""
    folder = run_dir(run_id)
    folder.mkdir(parents=True, exist_ok=True)
    with _run_lock(run_id):
        _replace_run_file(run_id, run)


def save_shown(run_id, item, shown):
    """Save the `shown` value of one item in `run.json` and leave the rest as it is on the disk. Does nothing for a run
    or an item that is not saved."""
    if not (run_dir(run_id) / "run.json").exists():
        return
    with _run_lock(run_id):
        run = load_run(run_id)
        for entry in run["items"]:
            if entry["item"] == item:
                entry["shown"] = shown
                _replace_run_file(run_id, run)
                return


def _run_lock(run_id):
    return file_lock.hold_exclusive(run_dir(run_id) / "run.lock", LOCK_TIMEOUT_SECONDS)


def _replace_run_file(run_id, run):
    script_utils.write_text_atomically(run_dir(run_id) / "run.json", json.dumps(run, indent=1))


def load_run(run_id):
    """The run's `run.json` as a dict. Raises RunStoreError when the run is not there or does not parse."""
    run_file = run_dir(run_id) / "run.json"
    run = script_utils.read_json_object(run_file)
    if not run:
        raise RunStoreError(f"no run {run_id}: {run_file} is missing or is not a JSON object")
    problem = _shape_problem(run)
    if problem:
        raise RunStoreError(
            f"{run_file} is not a run file: {problem}; expected `items` a list and `groups` a dict "
            f"of lists of [item, first page, last page]"
        )
    return run


def _shape_problem(run):
    """What is wrong with the `items` and `groups` of a loaded run; None when both have the expected form."""
    if not isinstance(run.get("items"), list):
        return "`items` is not a list"
    groups = run.get("groups")
    if not isinstance(groups, dict):
        return "`groups` is not a dict"
    for name, ranges in groups.items():
        if not isinstance(ranges, list):
            return f"group {name} is not a list"
        for found in ranges:
            if not isinstance(found, list) or len(found) != 3:
                return f"group {name} holds {found!r}, not a [item, first, last] list"
    return None


def new_print_id():
    """A new random print id, printed in the page header and recorded with the print."""
    return uuid.uuid4().hex[:PRINT_ID_LENGTH]


def record_print(run_id, item, page, body, print_id, session, call):
    """Append the row that says page `page` (1-based) of `item`, with the text `body`, was printed whole under
    `print_id` and its stdout flushed. `session` is the CLAUDE_CODE_SESSION_ID of the call, None when it had none.
    `call` is the BashCall the print ran in, None when it is not known."""
    row = {
        "kind": PRINT_ROW,
        "item": item,
        "page": page,
        "hash": text_hash(body),
        "print_id": print_id,
        "session": session,
        "call_session": call.session if call else None,
        "call_started": call.started if call else None,
    }
    script_utils.append_jsonl(_reads_file(run_id), row)


def printed_in_call(rows, call):
    """Whether a print row of a page (an item that does not start with `ref:`) carries the BashCall `call`. `rows` is
    the list from `read_log_rows`."""
    for row in rows:
        if row.get("kind") != PRINT_ROW or str(row.get("item")).startswith(REF_PREFIX):
            continue
        if row.get("call_session") == call.session and row.get("call_started") == call.started:
            return True
    return False


def record_lost(run_id, print_row):
    """Append the row that says the reader of the print `print_row` compacted after it."""
    row = {
        "kind": LOST_ROW,
        "item": print_row.get("item"),
        "page": print_row.get("page"),
        "print_id": print_row.get("print_id"),
    }
    script_utils.append_jsonl(_reads_file(run_id), row)


def record_quote(run_id, item, page, quote, body):
    """Append the row for a quote that is on the page `body`: its offset, length and hash, never its text."""
    row = {
        "kind": QUOTE_ROW,
        "item": item,
        "page": page,
        "page_hash": text_hash(body),
        "offset": body.rfind(quote),
        "length": len(quote),
        "hash": text_hash(quote),
    }
    script_utils.append_jsonl(_reads_file(run_id), row)


def read_log_rows(run_id):
    """The rows of `reads.jsonl`, in order. Raises RunStoreError for a line that is not a JSON object."""
    return read_state_rows(_reads_file(run_id))


def read_state_rows(rows_file):
    """The rows of a JSON-lines state file, in order; [] when the file is absent. Raises RunStoreError for a line that
    is not a JSON object."""
    try:
        text = rows_file.read_text(encoding="utf-8")
    except FileNotFoundError:
        return []
    except OSError as error:
        raise RunStoreError(f"{rows_file} cannot be read: {error}") from error
    return [row for _, row in numbered_json_objects(text, rows_file, "one JSON object per line")]


def numbered_json_objects(text, source, expected):
    """(line number from 1, dict) for each non-blank line of `text`, split on newlines only. Raises RunStoreError
    naming `source`, the line number and the `expected` form for a line that is not JSON or not an object."""
    for number, line in enumerate(text.split("\n"), 1):
        if not line.strip():
            continue
        try:
            parsed = json.loads(line)
        except ValueError as error:
            raise RunStoreError(f"{source} line {number}: not JSON ({error}); expected {expected}") from error
        if not isinstance(parsed, dict):
            raise RunStoreError(f"{source} line {number}: not a JSON object; expected {expected}")
        yield number, parsed


def index_rows(rows):
    """The rows by (item, page), for a check of many pages."""
    index = {}
    for row in rows:
        index.setdefault((row.get("item"), row.get("page")), []).append(row)
    return index


def lost_print_ids(rows):
    """The set of print ids that a `lost` row of `rows` (a list of rows) names."""
    return {row.get("print_id") for row in rows if row.get("kind") == LOST_ROW}


def unlost_prints(rows):
    """The print rows of `rows` (a list of rows) that have a print id and no `lost` row, in order."""
    lost_ids = lost_print_ids(rows)
    return [
        row for row in rows if row.get("kind") == PRINT_ROW and row.get("print_id") and row["print_id"] not in lost_ids
    ]


def live_prints(rows, item, page, body, not_held=frozenset()):
    """[(position, row)] of the print rows of the page `body` as it renders now whose reader did not compact after
    them and whose print id is not in `not_held` (the prints that no transcript holds), each with its position among
    the rows of the page, in order. `rows` is `index_rows`."""
    page_rows = rows.get((item, page), [])
    lost_ids = lost_print_ids(page_rows)
    body_hash = text_hash(body)
    found = []
    for position, row in enumerate(page_rows):
        if not _is_print_of(row, body_hash):
            continue
        if row.get("print_id") in lost_ids or row.get("print_id") in not_held:
            continue
        found.append((position, row))
    return found


def unread_reason(rows, item, page, body, not_held=frozenset()):
    """None when a print AND a quote hold the hash of the page `body` as it renders now and the quote's offset, length
    and hash still match; else why the page is unread: NOT_PRINTED, CHANGED, LOST, NO_TRANSCRIPT or NO_QUOTE. `rows`
    is `index_rows`. A print whose reader compacted after it (a `lost` row) or that no transcript holds (`not_held`)
    does not count, and a quote counts only when it follows a print that does: such a page is read again by a new
    print and quote. A quote of an older text of the page does not count: the page then needs a new quote
    (NO_QUOTE)."""
    page_rows = rows.get((item, page), [])
    if not any(row.get("kind") == PRINT_ROW for row in page_rows):
        return NOT_PRINTED
    body_hash = text_hash(body)
    if not any(_is_print_of(row, body_hash) for row in page_rows):
        return CHANGED
    live = live_prints(rows, item, page, body, not_held)
    if not live:
        if live_prints(rows, item, page, body):
            return NO_TRANSCRIPT
        return LOST
    if counted_prints(rows, item, page, body, not_held):
        return None
    first_live = live[0][0]
    quotes = [row for position, row in enumerate(page_rows) if _is_quote_of(row, body_hash) and position > first_live]
    if not quotes:
        return NO_QUOTE
    return CHANGED


def counted_prints(rows, item, page, body, not_held=frozenset()):
    """[(position, row)] of the live prints of the page `body` (`live_prints`) that a valid quote follows: a quote of
    the page as it renders now whose offset, length and hash still match. `rows` is `index_rows`."""
    page_rows = rows.get((item, page), [])
    body_hash = text_hash(body)
    holding_positions = [
        position for position, row in enumerate(page_rows) if _is_quote_of(row, body_hash) and _quote_holds(row, body)
    ]
    if not holding_positions:
        return []
    last_holding = max(holding_positions)
    live = live_prints(rows, item, page, body, not_held)
    return [(position, row) for position, row in live if position < last_holding]


def is_printed(rows, item, page, body, not_held=frozenset()):
    """Whether a print row of the page `body` as it renders now has no `lost` row and is not in `not_held`. `rows` is
    `index_rows`."""
    return bool(live_prints(rows, item, page, body, not_held))


def _quote_holds(row, body):
    offset = row.get("offset")
    length = row.get("length")
    if not isinstance(offset, int) or not isinstance(length, int) or offset < 0:
        return False
    return text_hash(body[offset : offset + length]) == row.get("hash")
