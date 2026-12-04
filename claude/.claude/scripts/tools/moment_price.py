#!/usr/bin/env python3
"""moment_price.py: price one hillclimb moment, one or more block ranges or time windows of one session, as one line.

  moment_price.py price <export.md> <first>-<last> [<first>-<last> ...] [--json]    (`<n>` alone names one block)
                                                                       (`5-6,14-15` reads as `5-6 14-15`)
  moment_price.py price --session <id> --since <ts> --until <ts> [--since <ts> --until <ts> ...] [--json]
  moment_price.py check <export.md>

`--session` reads the transcripts of a session id, or the one transcript of a subagent's id, and reads the ledger when
the id names no transcript. A compaction inside a window is named in the label, not priced.

A block, request or minute shared by several ranges counts once. All three sources parse into one list of Call records,
and price_calls is the only function that sums them. A file that does not parse, a range outside the file, a window
with no rows, and a ledger that cannot be read all stop with a message and a non-zero exit; none prints a zero
price. Exit codes: 0 done, 1 a stop, 2 a bad command line."""
import argparse
import datetime
import json
import pathlib
import re
import sys
from typing import NamedTuple

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parent.parent / "lib")]
import code_context
import iso_time
import reader_compaction
import run_transcripts
import script_utils
import session_registry
import transcript_lines
import transcript_time
from merged_ranges import merged_ranges

SESSION_LINE = re.compile(r"# Session \S+: .+ \(repo: .+\)")
SESSION_FORM = "# Session <id>: <title> (repo: <name>)"
BLOCK_HEADER = re.compile(r"## Block (\d+) · (\d\d):(\d\d) · (\S[^·]*?)(?: · (\d[\d,]*) / (\d[\d,]*) / (\d[\d,]*))?")
BLOCK_FORM = "## Block <N> · <HH:MM> · <who> · <fresh> / <cache read> / <output>  (user: ## Block <N> · <HH:MM> · user)"
WHO_WITH_MODEL = re.compile(r".*\((.+)\)")
SESSION_ID = re.compile(r"[0-9a-f-]+")
RANGE = re.compile(r"(\d+)(?:-(\d+))?")
LEDGER_COLUMNS = ["ts", "model", "input_tokens", "cache_creation_tokens", "cache_read_tokens", "output_tokens",
                  "duration_ms"]
# A request row is stamped when the request ended and the blocks it made carry earlier times, so the query reaches
# this far past the window end and the script keeps every request whose span overlaps the window: ended at or after
# the start, started at or before the end.
REQUEST_SLACK = datetime.timedelta(hours=1)
SESSION_COLUMN = "session"
USAGE_KEYS = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")


class StopError(Exception):
    """A loud stop: the message is printed and the exit code is 1."""


class UsageError(Exception):
    """A bad command line that argparse could not see: reported through parser.error, exit code 2."""


class Call(NamedTuple):
    """One block, ledger row or transcript call. A user block has is_call False and no tokens; its time still counts."""
    index: int
    seconds: float
    model: str
    fresh: int
    cache_read: int
    output: int
    is_call: bool


class LiveRow(NamedTuple):
    """One ledger row or transcript call: its Call, stamped at the request's end, and the second the request started."""
    call: Call
    start_seconds: float


class LiveRead(NamedTuple):
    """The LiveRows of a session, the seconds of each compaction, and whether they came from transcripts."""
    rows: list
    compactions: list
    from_transcripts: bool


class Price(NamedTuple):
    label: str
    calls: int
    minutes: int
    per_model: dict


class Window(NamedTuple):
    """One `--since`/`--until` pair: the two datetimes and the text as given."""
    since: datetime.datetime
    until: datetime.datetime
    label: str


class Selection(NamedTuple):
    """The calls of every range, each once, the label of the ranges as given and the merged span in seconds."""
    calls: list
    label: str
    span_seconds: float


def parse_header(line, number, source):
    """The Call for one `## ` line, without its index order check. Stops on a header with a bad shape."""
    match = BLOCK_HEADER.fullmatch(line)
    if match is None:
        raise StopError(f"{source}:{number}: bad block header {line!r}; expected {BLOCK_FORM}")
    index, hours, minutes, who, fresh, cache_read, output = match.groups()
    if int(hours) > 23 or int(minutes) > 59:
        raise StopError(f"{source}:{number}: bad time in {line!r}; expected {BLOCK_FORM}")
    seconds = (int(hours) * 60 + int(minutes)) * 60
    if who == "user":
        if fresh is not None:
            raise StopError(f"{source}:{number}: a user block carries no tokens: {line!r}; expected {BLOCK_FORM}")
        return Call(int(index), seconds, "user", 0, 0, 0, False)
    if fresh is None:
        raise StopError(f"{source}:{number}: block header without tokens {line!r}; expected {BLOCK_FORM}")
    named = WHO_WITH_MODEL.fullmatch(who)
    model = named.group(1) if named else who
    tokens = [int(text.replace(",", "")) for text in (fresh, cache_read, output)]
    return Call(int(index), seconds, model, tokens[0], tokens[1], tokens[2], True)


def parse_export(path):
    """The Call list of an export file, in file order. Stops, naming file and line, on anything off the grammar."""
    try:
        text = pathlib.Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise StopError(f"{path}: cannot read ({error})") from None
    lines = text.splitlines()
    if not lines or SESSION_LINE.fullmatch(lines[0]) is None:
        raise StopError(f"{path}:1: missing session line; expected {SESSION_FORM}")

    calls = []
    for number, line in enumerate(lines[1:], start=2):
        if not line.startswith("## "):
            continue
        call = parse_header(line, number, path)
        if calls and call.index <= calls[-1].index:
            raise StopError(f"{path}:{number}: block {call.index} follows block {calls[-1].index}; "
                            f"expected block numbers in increasing order")
        calls.append(call)
    return calls


def select_range(calls, text, source):
    """The calls of an export range `<first>-<last>` or `<n>`. Stops on a bad range or a block not in the file."""
    match = RANGE.fullmatch(text)
    if match is None:
        raise StopError(f"{text!r}: expected a block range <first>-<last> or <n>")
    first = int(match.group(1))
    last = int(match.group(2) or first)
    if first > last:
        raise StopError(f"{text!r}: the first block is after the last; expected <first>-<last> with first <= last")
    chosen = calls_in_blocks(calls, first, last)
    present = {call.index for call in chosen}
    for wanted in (first, last):
        if wanted not in present:
            raise StopError(f"{source}: block {wanted} is not in the file (the range {text})")
    return chosen


def calls_in_blocks(calls, first, last):
    """The calls whose block number lies in first..last, in order."""
    return [call for call in calls if first <= call.index <= last]


def parse_timestamp(text):
    """A zone-aware datetime for an ISO timestamp such as 2026-11-22T14:55:42.777Z. Stops on any other form."""
    bad_form = f"{text!r}: expected an ISO timestamp such as 2026-11-22T14:55:42.777Z"
    try:
        return iso_time.parse_zoned_iso_timestamp(text)
    except iso_time.IsoTimestampError:
        raise StopError(bad_form) from None


def parse_windows(since_texts, until_texts):
    """The Window of each `--since`/`--until` pair, in order. Every pair is parsed and span-checked before any read."""
    windows = []
    for since_text, until_text in zip(since_texts, until_texts, strict=True):
        since = parse_timestamp(since_text)
        until = parse_timestamp(until_text)
        label = f"{since_text}..{until_text}"
        window_span_seconds(since, until, label)
        windows.append(Window(since, until, label))
    return windows


def window_clause(window):
    """The `ts` condition of one window. The ledger stores `ts` as UTC text with milliseconds. The start rounds up so
    a row before it stays out."""
    since_text = iso_time.utc_millisecond_text(window.since, round_up=True)
    until_text = iso_time.utc_millisecond_text(window.until + REQUEST_SLACK)
    return f"ts >= '{since_text}' and ts <= '{until_text}'"


def ledger_sql(session, windows):
    """The query for the windows. Every quoted value has passed a character check, so none can carry a quote."""
    if SESSION_ID.fullmatch(session) is None:
        raise StopError(f"{session!r}: expected a session id of characters 0-9, a-f and -")
    clauses = [window_clause(window) for window in windows]
    condition = clauses[0] if len(clauses) == 1 else "((" + ") or (".join(clauses) + "))"
    return (f"select {', '.join(LEDGER_COLUMNS)} from otel_api_request where {SESSION_COLUMN} = '{session}' "
            f"and {condition} order by ts")


def ledger_command(sql):
    return f'ledger query "{sql}"'


def read_live_rows(session, windows):
    """The LiveRow list of the ledger's otel_api_request rows that the windows' query returns. Stops when the ledger
    cannot be read or a row is bad; each stop carries the query."""
    sql = ledger_sql(session, windows)
    command = ledger_command(sql)
    not_read = f"not read: the otel_api_request rows of session {session}"
    try:
        done = script_utils.read_ledger(["query", sql])
    except script_utils.LedgerUnreadError as error:
        raise StopError(f"{not_read} ({error}); read them with: {command}") from None
    if done.returncode != 0:
        reason = script_utils.ledger_failure_reason(done)
        raise StopError(f"{not_read} ({reason}); read them with: {command}")

    lines = [line for line in done.stdout.splitlines() if line.strip()]
    rows = [line.split("\t") for line in lines[1:]]
    return [live_call(number, row, command) for number, row in enumerate(rows, start=1)]


def transcript_files(session):
    """The transcript files of a session id, or of an agent id (the one `agent-<id>.jsonl`); empty when the id names
    no transcript, so the ledger path runs."""
    if SESSION_ID.fullmatch(session) is None:
        return []
    found = [transcript.path for transcript in run_transcripts.every_transcript_of(session)]
    if found:
        return found
    agent_name = script_utils.subagent_transcript_name(session)
    return sorted(session_registry.projects_dir().glob(f"*/*/subagents/{agent_name}"))


def row_seconds(row, where):
    """The `timestamp` of a transcript row as epoch seconds; stops when it is missing or not ISO."""
    try:
        return transcript_time.epoch_of_timestamp(row.get("timestamp"))
    except (ValueError, AttributeError):
        raise StopError(f"{where}: bad timestamp {row.get('timestamp')!r}; expected an ISO timestamp") from None


def whole_counts(entry, where):
    """The four usage counts of `entry`; stops when one is not a whole number."""
    tokens = [entry.get(key) for key in USAGE_KEYS]
    if not all(isinstance(count, int) and not isinstance(count, bool) for count in tokens):
        raise StopError(f"{where}: usage needs whole numbers for {', '.join(USAGE_KEYS)}")
    return tokens


def usage_counts(usage, where):
    """The four usage counts of a row. A row whose top-level counts are all 0 and that has a non-empty `iterations`
    list holds its real counts there, so those are summed."""
    tokens = whole_counts(usage, where)
    iterations = usage.get("iterations")
    if any(tokens) or not isinstance(iterations, list) or not iterations:
        return tokens
    totals = [0, 0, 0, 0]
    for entry in iterations:
        if not isinstance(entry, dict):
            raise StopError(f"{where}: usage iterations needs objects with {', '.join(USAGE_KEYS)}")
        for position, count in enumerate(whole_counts(entry, where)):
            totals[position] += count
    return totals


def assistant_call(row, seconds, where):
    """(message id, Call) of an assistant row, stamped at the row's time; None for a `<synthetic>` row. Stops when the
    row lacks the id, model or token counts."""
    message = row.get("message")
    if not isinstance(message, dict):
        raise StopError(f"{where}: assistant row without a message object")
    model = message.get("model")
    if model == code_context.SYNTHETIC_MODEL:
        return None
    usage = message.get("usage")
    message_id = message.get("id")
    if not isinstance(message_id, str) or not isinstance(model, str) or not isinstance(usage, dict):
        raise StopError(f"{where}: assistant row needs message id, model and usage")
    tokens = usage_counts(usage, where)
    return message_id, Call(0, seconds, model, tokens[0] + tokens[1], tokens[2], tokens[3], True)


def read_transcripts(files):
    """The LiveRow list of the calls in the transcript files, each message id once with the tokens of its last row,
    and the seconds of every compaction. A call starts at the latest time of any earlier user or assistant row of its
    file, or at its own time when there is none or that time is later."""
    starts = {}
    calls = {}
    compactions = []
    for file in files:
        previous_seconds = None
        try:
            file_rows = transcript_lines.strict_rows(file)
        except transcript_lines.TranscriptReadError as error:
            raise StopError(str(error)) from None
        for number, row in file_rows:
            where = f"{file}:{number}"
            kind = row.get("type")
            if kind == "system" and row.get("subtype") == reader_compaction.COMPACT_BOUNDARY:
                compactions.append(row_seconds(row, where))
            if kind not in script_utils.CONVERSATION_RECORD_TYPES:
                continue
            seconds = row_seconds(row, where)
            made = assistant_call(row, seconds, where) if kind == "assistant" else None
            if made is not None:
                message_id, call = made
                start = seconds if previous_seconds is None else min(previous_seconds, seconds)
                starts.setdefault(message_id, start)
                calls[message_id] = call
            previous_seconds = seconds if previous_seconds is None else max(previous_seconds, seconds)
    rows = [LiveRow(call._replace(index=number), starts[message_id])
            for number, (message_id, call) in enumerate(calls.items(), start=1)]
    return LiveRead(rows, compactions, True)


def read_session(session, windows):
    """The LiveRead of a session: from its transcripts when it has any, else from the ledger."""
    files = transcript_files(session)
    if not files:
        return LiveRead(read_live_rows(session, windows), [], False)
    return read_transcripts(files)


def empty_window_message(session, window, read):
    if read.from_transcripts:
        return f"no transcript calls for session {session} in the window {window.label}"
    command = ledger_command(ledger_sql(session, [window]))
    return (f"no otel_api_request rows for session {session} in the window {window.label}; "
            f"rows may not be collected yet; rerun after `ledger collect`; check with: {command}")


def compaction_note(read, windows):
    """` (N compactions not priced)` for the compactions inside any window; empty when there are none."""
    inside = {seconds for seconds in read.compactions
              if any(window.since.timestamp() <= seconds <= window.until.timestamp() for window in windows)}
    if not inside:
        return ""
    return f" ({len(inside)} compactions not priced)"


def overlaps(row, window):
    """Whether the request ended at or after the window's start and started at or before its end."""
    return row.call.seconds >= window.since.timestamp() and row.start_seconds <= window.until.timestamp()


def live_selection(session, windows):
    """The calls of the rows that overlap any window, each row once, in row order. A window that no row overlaps
    stops the call, naming the window (and, for a ledger read, its query)."""
    read = read_session(session, windows)
    rows = read.rows
    for window in windows:
        if any(overlaps(row, window) for row in rows):
            continue
        raise StopError(empty_window_message(session, window, read))
    calls = [row.call for row in rows if any(overlaps(row, window) for window in windows)]
    merged = merged_ranges([(window.since, window.until) for window in windows])
    span_seconds = sum(window_span_seconds(since, until, "merged window") for since, until in merged)
    label = ", ".join(window.label for window in windows) + compaction_note(read, windows)
    return Selection(calls, label, span_seconds)


def export_selection(export, range_texts):
    """The calls of the export's block ranges, each block once. Every range is checked on its own, then the merged
    ranges give the calls and the span; a merged range that runs across midnight stops."""
    calls = parse_export(export)
    ranges = []
    parts = [part for text in range_texts for part in text.split(",")]
    for text in parts:
        chosen = select_range(calls, text, export)
        first, last = chosen[0].index, chosen[-1].index
        export_span_seconds(chosen, f"blocks {first}-{last}")
        ranges.append((first, last))
    chosen_calls = []
    span_seconds = 0
    for first, last in merged_ranges(ranges):
        block_calls = calls_in_blocks(calls, first, last)
        span_seconds += export_span_seconds(block_calls, f"{first}-{last}")
        chosen_calls += block_calls
    label = "blocks " + ", ".join(f"{first}-{last}" for first, last in ranges)
    return Selection(chosen_calls, label, span_seconds)


def live_call(number, row, command):
    """One ledger row as a LiveRow; stops when the row does not have the columns the query asked for."""
    if len(row) != len(LEDGER_COLUMNS):
        raise StopError(f"ledger row {number}: {len(row)} columns; expected {','.join(LEDGER_COLUMNS)} from: {command}")
    stamp, model, plain_input, cache_creation, cache_read, output, duration_ms = row
    try:
        tokens = [int(value) for value in (plain_input, cache_creation, cache_read, output)]
    except ValueError:
        raise StopError(f"ledger row {number}: token columns are not whole numbers {row!r}; from: {command}") from None
    try:
        seconds = iso_time.parse_zoned_iso_timestamp(stamp).timestamp()
    except iso_time.IsoTimestampError:
        raise StopError(f"ledger row {number}: bad ts {stamp!r}; expected an ISO timestamp; from: {command}") from None
    try:
        duration_seconds = int(duration_ms) / 1000
    except ValueError:
        raise StopError(f"ledger row {number}: duration_ms is not a whole number {row!r}; from: {command}") from None
    call = Call(number, seconds, model, tokens[0] + tokens[1], tokens[2], tokens[3], True)
    return LiveRow(call, seconds - duration_seconds)


def export_span_seconds(calls, label):
    """The seconds from the first block's time to the last's, user blocks included; a range that runs back in time
    (across midnight) stops."""
    span = calls[-1].seconds - calls[0].seconds
    if span < 0:
        raise StopError(f"{label}: the range runs across midnight; split it at midnight")
    return span


def window_span_seconds(since, until, label):
    """The seconds from `--since` to `--until` (datetimes), the same span an export range measures from its first
    block to its last; a window that runs back in time stops."""
    span = until.timestamp() - since.timestamp()
    if span < 0:
        raise StopError(f"{label}: --since is after --until; expected since <= until")
    return span


def price_calls(calls, label, span_seconds):
    """The only sum: the Price of a list of Call records over a span of seconds that the caller measured."""
    minutes = round(span_seconds / 60)

    per_model = {}
    for call in calls:
        if not call.is_call:
            continue
        totals = per_model.setdefault(call.model, {"fresh": 0, "cache_read": 0, "output": 0})
        totals["fresh"] += call.fresh
        totals["cache_read"] += call.cache_read
        totals["output"] += call.output
    call_count = sum(1 for call in calls if call.is_call)
    return Price(label, call_count, minutes, per_model)


def model_order(item):
    """Sort key for (model, totals): total tokens, largest first, ties by model name."""
    model, totals = item
    return (-sum(totals.values()), model)


def total_tokens(price):
    """Every token type of every model in a Price, summed."""
    grand_total = 0
    for totals in price.per_model.values():
        model_total = sum(totals.values())
        grand_total += model_total
    return grand_total


def format_line(price):
    """The output line of a Price."""
    parts = [price.label, f"{price.calls} calls", f"{price.minutes} min", f"{total_tokens(price):,} tokens"]
    for model, totals in sorted(price.per_model.items(), key=model_order):
        parts.append(f"{model} {totals['fresh']:,} fresh / {totals['cache_read']:,} cache read / "
                     f"{totals['output']:,} output")
    return " · ".join(parts)


def format_json(price):
    return json.dumps({"label": price.label, "calls": price.calls, "minutes": price.minutes,
                       "tokens": total_tokens(price), "models": price.per_model}, indent=2)


def check_session_usage(args):
    """Stops a bad `price --session` command line, before any read."""
    session_usage = "price --session <id> --since <ts> --until <ts>"
    if args.target or "" in args.since or "" in args.until:
        raise UsageError(session_usage)
    since_count, until_count = len(args.since), len(args.until)
    if since_count != until_count and max(since_count, until_count) >= 2:
        raise UsageError(f"{session_usage}, one --until for each --since: "
                         f"got {since_count} --since and {until_count} --until")
    if not args.since or not args.until:
        raise UsageError(session_usage)


def check_export_usage(args):
    """Stops a bad `price <export.md>` command line, before any read."""
    if len(args.target) < 2 or any(args.since) or any(args.until):
        raise UsageError("price <export.md> <first>-<last>")


def run_price_verb(args):
    if args.session:
        check_session_usage(args)
        windows = parse_windows(args.since, args.until)
        selection = live_selection(args.session, windows)
    else:
        check_export_usage(args)
        selection = export_selection(args.target[0], args.target[1:])
    price = price_calls(selection.calls, selection.label, selection.span_seconds)
    print(format_json(price) if args.json else format_line(price))


def run_check_verb(args):
    if len(args.target) != 1 or args.session or any(args.since) or any(args.until) or args.json:
        raise UsageError("check <export.md>")
    calls = parse_export(args.target[0])
    print(f"ok: {len(calls)} blocks")


def build_moment_parser():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("verb", choices=["price", "check"])
    parser.add_argument("target", nargs="*")
    parser.add_argument("--session")
    parser.add_argument("--since", action="append", default=[])
    parser.add_argument("--until", action="append", default=[])
    parser.add_argument("--json", action="store_true")
    return parser


def main(argv):
    parser = build_moment_parser()
    args = parser.parse_args(argv)
    run = run_price_verb if args.verb == "price" else run_check_verb
    try:
        run(args)
    except UsageError as usage:
        parser.error(str(usage))
    except StopError as stop:
        print(f"moment_price {args.verb}: {stop}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
