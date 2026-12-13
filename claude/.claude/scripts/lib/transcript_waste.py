"""transcript_waste.py: the mechanical waste moments of one transcript: a call repeated with the same result, a failed
call and its retry, a poll, an oversized result, a file read again after a compaction, a report delivered more than
once, and the rows the harness writes on its own; and the first call that names each collapse file. Knows no run. A
transcript is streamed line by line; a result's text is kept as a hash and a length. Row numbers and times are the
ones the pages print (`transcript_pages`). Needs
`bash_opened_paths`, `code_context`, `hook_input`, `loop_transcript`, `reader_compaction`, `run_transcripts`,
`script_utils`, `launched_command`, `stored_result`, `transcript_lines` and `transcript_pages`."""

import collections
import dataclasses
import itertools
from typing import NamedTuple

import agy_transcripts
import bash_opened_paths
import code_context
import hook_input
import launched_command
import loop_transcript
import reader_compaction
import run_transcripts
import script_utils
import stored_result
import transcript_lines
import transcript_pages

REPEAT = "repeat"
FAILED = "failed"
POLL = "poll"
OVERSIZED = "oversized"
REREAD = "re-read"
DELIVERY = "delivery"
COMPACT_FILE_REFERENCE = "compact file reference"
COLLAPSE = "collapse"
COLLAPSE_ROOTS = ("/.claude/", "/agent-evals/")
COLLAPSE_CALL_CHARS = 160
COLLAPSE_TOOLS = ("Bash", "Read", "Grep", "Glob", *loop_transcript.WRITE_TOOL_NAMES)
NOT_STARTED = "not started"
NO_VERDICT = "no verdict"
INTERRUPTED = "interrupted"
HARNESS_RESULT_KINDS = (NOT_STARTED, NO_VERDICT, INTERRUPTED)
OVERSIZED_CHARS = 20000
POLL_MIN_CALLS = 3
POLL_GAP_SECONDS = 120
REREAD_REQUESTS = 20
IGNORED_INPUT_KEYS = ("description", "timeout")
CLASSIFIER_DENIALS = (
    "Permission for this action was denied by the Claude Code auto mode classifier.",
    "Permission for this action has been denied.",
)
NOT_STARTED_LINE = "so the command was not started."
TOOL_CALL_INTERRUPTED = "[Tool call interrupted:"
NO_VERDICT_START = "The server-side auto mode classifier gave no verdict for "
NO_VERDICT_LINE = "so auto mode cannot determine the safety of "


class Moment(NamedTuple):
    """One mechanical waste moment. `rows` are 1-based line numbers, in order; `request_usage` maps `USAGE_KEYS` to
    int, or is None when no request usage was read."""

    kind: str
    harness: bool
    rows: tuple
    first_time: str | None
    last_time: str | None
    tool: str
    target: str
    detail: str
    item_chars: int
    request_usage: dict | None


class Scan(NamedTuple):
    """The moments of one transcript, whether the file was opened (False: last written before the window), the
    count of lines that did not parse (a torn last line is not counted), and the count of Bash steps that were not
    read in full: steps the shell reader could not read, and reader steps whose raw words could not be read."""

    moments: list
    opened: bool
    unread_lines: int
    unread_steps: int = 0


class ErrorKind(NamedTuple):
    """`opened_nothing` is True for an error whose call opened no file: it did not run, or it returned no content.
    `harness` is True for a kind the harness caused."""

    kind: str
    label: str
    opened_nothing: bool = False

    @property
    def harness(self):
        return self.kind in HARNESS_RESULT_KINDS


def classify_error(text):
    """The ErrorKind of an error result text. The "starts with" rows come first; the two "holds" rows read the first
    line of a text no "starts with" row matched."""
    starts = (
        ("PreToolUse:", FAILED, "hook denial", True),
        (CLASSIFIER_DENIALS, FAILED, "classifier denial", True),
        ("Permission to use ", FAILED, "rule denial", True),
        ("<tool_use_error>", FAILED, "tool error", True),
        ("File content (", FAILED, "file too large", True),
        ("The command was not started", NOT_STARTED, NOT_STARTED, True),
        (loop_transcript.INTERRUPT_PREFIX, INTERRUPTED, INTERRUPTED, False),
        (TOOL_CALL_INTERRUPTED, INTERRUPTED, INTERRUPTED, False),
        (NO_VERDICT_START, NO_VERDICT, NO_VERDICT, True),
    )
    exit_code = hook_input.exit_code_in_error_text(text)
    if exit_code is not None:
        return ErrorKind(FAILED, f"exit {exit_code}")
    for prefix, kind, label, opened_nothing in starts:
        if text.startswith(prefix):
            return ErrorKind(kind, label, opened_nothing)
    first_line = text.split("\n", 1)[0]
    if NOT_STARTED_LINE in first_line:
        return ErrorKind(NOT_STARTED, NOT_STARTED, True)
    if NO_VERDICT_LINE in first_line:
        return ErrorKind(NO_VERDICT, NO_VERDICT, True)
    return ErrorKind(FAILED, "other")


def call_key(name, tool_input):
    """The tool and the canonical JSON of its input without `description` and `timeout`."""
    kept = {key: value for key, value in tool_input.items() if key not in IGNORED_INPUT_KEYS}
    return f"{name} {script_utils.canonical_json(kept)}"


def call_target(tool_input):
    """The command, path or first text value that names what a call works on."""
    for key in ("command", "CommandLine"):
        command = tool_input.get(key)
        if isinstance(command, str):
            return command
    paths = loop_transcript.input_paths(tool_input)
    if paths:
        return paths[0]
    texts = [value for value in tool_input.values() if isinstance(value, str)]
    return texts[0] if texts else script_utils.canonical_json(tool_input)


def acted_on_texts(name, tool_input):
    """The texts of a call that say what it runs on, opens or edits: a Bash command, or the paths of another tool.
    File content and search patterns are left out."""
    if name == "Bash":
        values = [tool_input.get("command")]
    else:
        values = [*loop_transcript.input_paths(tool_input), tool_input.get("path")]
    return tuple(value for value in values if isinstance(value, str))


@dataclasses.dataclass
class _Row:
    number: int
    time: str | None
    live: bool


@dataclasses.dataclass
class _Call:
    index: int
    tool: str
    key: str
    target: str
    is_write: bool
    is_sleep: bool
    paths: list
    row: _Row
    epoch: float | None
    input_chars: int
    request_key: str | None
    writes_before: int
    result_row: _Row | None = None
    result_hash: str | None = None
    result_chars: int = 0
    error: ErrorKind | None = None
    reread: tuple | None = None  # (compaction row, requests after it, re-opened paths)
    # Where the call stood when it was made: the request count after the last compaction, the compactions so far, and
    # that compaction's row.
    requests_after: int = 0
    compactions_at: int = 0
    compaction_row_at: int | None = None
    acted_on: tuple = ()

    @property
    def left_out_of_polls(self):
        return self.error is not None and (self.error.harness or self.error.opened_nothing)

    def parts(self):
        parts = [(self.row, self.input_chars)]
        if self.result_row is not None:
            parts.append((self.result_row, self.result_chars))
        return parts


class _Notification(NamedTuple):
    row: _Row
    chars: int


class _Message(NamedTuple):
    row: _Row
    chars: int
    digest: str


def poll_runs(calls):
    """The runs of one key, three or more calls, each within `POLL_GAP_SECONDS` of the last with no Edit or Write
    between, whose result changed at least once."""
    by_key = collections.defaultdict(list)
    for call in calls:
        if call.is_write or call.result_hash is None:
            continue
        if call.left_out_of_polls:
            continue
        by_key[call.key].append(call)
    runs = []
    for same in by_key.values():
        current = [same[0]]
        for call in same[1:]:
            if _continues_poll(current[-1], call):
                current.append(call)
                continue
            runs.append(current)
            current = [call]
        runs.append(current)
    return [run for run in runs if len(run) >= POLL_MIN_CALLS and len({call.result_hash for call in run}) > 1]


def _continues_poll(earlier, later):
    if earlier.epoch is None or later.epoch is None:
        return False
    if not 0 <= later.epoch - earlier.epoch <= POLL_GAP_SECONDS:
        return False
    return later.writes_before == earlier.writes_before


def repeat_runs(calls, polled):
    """The unbroken runs of two or more calls with one key, no error and one result. An Edit or Write does not break
    a run of another call; a poll call, a sleep call, or a call of another key does. Write calls make their own runs,
    which any other call breaks."""
    without_writes = [call for call in calls if not call.is_write]
    write_runs = [run for run in _equal_runs(calls, polled) if run[0].is_write]
    return _equal_runs(without_writes, polled) + write_runs


def _equal_runs(calls, polled):
    """The runs of two or more neighbouring calls with one key and one result; a call that cannot repeat is alone."""

    def run_key(call):
        repeatable = (
            call.result_hash is not None and call.error is None and not call.is_sleep and call.index not in polled
        )
        return (call.key, call.result_hash) if repeatable else call.index

    runs = [list(run) for _key, run in itertools.groupby(calls, run_key)]
    return [run for run in runs if len(run) >= 2]


def failed_chains(calls):
    """(chain, retry) for each chain of same-key failed calls: `retry` is the next later call of that key, or None."""
    next_of_key = {}
    last_by_key = {}
    for call in reversed(calls):
        next_of_key[call.index] = last_by_key.get(call.key)
        last_by_key[call.key] = call
    chains = []
    chained = set()
    for call in calls:
        if call.error is None or call.error.harness or call.index in chained:
            continue
        chain = [call]
        retry = next_of_key[call.index]
        while retry is not None and retry.error is not None and not retry.error.harness:
            chain.append(retry)
            retry = next_of_key[retry.index]
        chained.update(found.index for found in chain)
        chains.append((chain, retry))
    return chains


def _retry_text(retry):
    if retry is None:
        return "no retry"
    where = f"retry at #{retry.row.number}"
    if retry.result_hash is None:
        return f"{where} has no result"
    return f"{where} {'failed' if retry.error else 'succeeded'}"


class _Reader:
    """Takes the parsed rows of one transcript in order and keeps what the rules need."""

    def __init__(self, window, head_time):
        self.window = window
        self.clock = transcript_pages.RowClock(head_time)
        self.calls = []
        self.by_id = {}
        self.pending_agy_calls = []
        self.writes = 0
        self.usage = {}
        self.requests = set()
        self.request_index = 0
        self.opened = set()
        self.compactions = 0
        self.compaction_row = None
        self.compaction_base = 0
        self.unread_after = set()
        self.reread_calls = []
        self.file_references = []
        self.messages = collections.defaultdict(list)
        self.notifications = collections.defaultdict(list)
        self.queue_rows = collections.defaultdict(list)
        self.interrupts = []
        self.oversized = []
        self.unread_steps = 0

    def count_unread_step(self, _step):
        self.unread_steps += 1

    def row_of(self, number, record):
        time_text, epoch = self.clock.time_of(record)
        return _Row(number, time_text, self.window.holds(epoch)), epoch

    def take(self, number, record):
        row, epoch = self.row_of(number, record)
        kind = record.get("type")
        if reader_compaction.is_compaction_row(record):
            self._compaction(row)
        if script_utils.makes_own_calls(record):
            self._calls(row, epoch, record)
            self._results(row, record)
        if kind == "user":
            self._user_texts(row, record)
        elif kind == "attachment":
            self._attachment(row, record)
        elif kind == "queue-operation":
            self._queue(row, record)
        elif agy_transcripts.is_agy_record(record):
            self._agy_row(row, epoch, record)

    def _agy_row(self, row, epoch, record):
        kind = record.get("type")
        if kind == "CHECKPOINT":
            self._compaction(row)
        elif kind == "PLANNER_RESPONSE":
            self._agy_planner(row, epoch, record)
        elif kind == "GENERIC":
            self._agy_generic(row, record)

    def _agy_planner(self, row, epoch, record):
        key = f"agy-step-{record.get('step_index', row.number)}"
        if key not in self.requests:
            self.requests.add(key)
            self.request_index += 1
        self._agy_record_usage(key, record)
        for tool_call in record.get("tool_calls") or []:
            if not isinstance(tool_call, dict):
                continue
            name = str(tool_call.get("name", ""))
            tool_input = agy_transcripts.decode_tool_args(tool_call.get("args"))
            is_write = name in ("edit_file", "write_file")
            input_chars = len(script_utils.canonical_json(tool_input))
            call = _Call(
                len(self.calls),
                name,
                call_key(name, tool_input),
                call_target(tool_input),
                is_write,
                False,
                [],
                row,
                epoch,
                input_chars,
                key,
                self.writes,
            )
            self.writes += is_write
            call.requests_after = self.request_index - self.compaction_base
            call.compactions_at = self.compactions
            call.compaction_row_at = self.compaction_row
            self.calls.append(call)
            self.pending_agy_calls.append(call)

    def _agy_record_usage(self, key, record):
        input_tokens = record.get("input_tokens")
        cache_read = record.get("cache_read_tokens")
        output_tokens = record.get("output_tokens")
        if not any(isinstance(val, int) for val in (input_tokens, cache_read, output_tokens)):
            return
        self.usage[key] = {
            "input_tokens": input_tokens if isinstance(input_tokens, int) else 0,
            "cache_creation_input_tokens": 0,
            "cache_read_input_tokens": cache_read if isinstance(cache_read, int) else 0,
            "output_tokens": output_tokens if isinstance(output_tokens, int) else 0,
        }

    def _agy_generic(self, row, record):
        if not self.pending_agy_calls:
            return
        call = self.pending_agy_calls.pop(0)
        content = record.get("content")
        text = content if isinstance(content, str) else ""
        error_text = agy_transcripts.generic_error_text(record)
        call.result_row = row
        call.result_hash = transcript_pages.text_hash(text)
        call.result_chars = len(text)
        if error_text:
            call.error = classify_error(error_text)
        if len(text) >= OVERSIZED_CHARS:
            self.oversized.append(call)

    def _compaction(self, row):
        if self.compactions and self.request_index == self.compaction_base:
            return
        self.compactions += 1
        self.compaction_row = row.number
        self.compaction_base = self.request_index
        self.unread_after = set(self.opened)

    def _request(self, row, record):
        message = record.get("message") if isinstance(record.get("message"), dict) else {}
        key = record.get("requestId") or message.get("id") or record.get("uuid") or f"row {row.number}"
        if message.get("model") == code_context.SYNTHETIC_MODEL:
            return key
        if key not in self.requests:
            self.requests.add(key)
            self.request_index += 1
        usage = message.get("usage")
        if not isinstance(usage, dict):
            return key
        held = self.usage.setdefault(key, {})
        for name in code_context.USAGE_KEYS:
            if isinstance(usage.get(name), int):
                held[name] = max(held.get(name, 0), usage[name])
        return key

    def _calls(self, row, epoch, record):
        request_key = self._request(row, record) if record.get("type") == "assistant" else None
        blocks = script_utils.record_blocks(record, "tool_use")
        for block in blocks:
            name = str(block.get("name"))
            tool_input = script_utils.block_input(block)
            command = tool_input.get("command") if name == "Bash" else None
            paths = loop_transcript.input_paths(tool_input) if name == "Read" else []
            if isinstance(command, str):
                paths = bash_opened_paths.bash_opened_paths(command, record.get("cwd"), self.count_unread_step)
            is_write = name in loop_transcript.WRITE_TOOL_NAMES
            has_sleep = False
            if isinstance(command, str):
                sleep_calls = launched_command.command_call_arguments(command, "sleep")
                has_sleep = bool(sleep_calls)
            input_chars = len(script_utils.canonical_json(tool_input))
            call = _Call(
                len(self.calls),
                name,
                call_key(name, tool_input),
                call_target(tool_input),
                is_write,
                has_sleep,
                paths,
                row,
                epoch,
                input_chars,
                request_key,
                self.writes,
            )
            call.acted_on = acted_on_texts(name, tool_input)
            self.writes += is_write
            call.requests_after = self.request_index - self.compaction_base
            call.compactions_at = self.compactions
            call.compaction_row_at = self.compaction_row
            self.calls.append(call)
            if isinstance(block.get("id"), str):
                self.by_id[block["id"]] = call

    def _note_reread(self, call):
        """Record the files a call opened, when its result is taken. A call made before the latest compaction opens
        its files without a re-read check."""
        in_bound = 1 <= call.requests_after <= REREAD_REQUESTS
        checked = call.compactions_at == self.compactions and call.compactions_at > 0 and in_bound
        reopened = []
        for path in call.paths:
            if checked and path in self.unread_after:
                self.unread_after.discard(path)
                reopened.append(path)
            self.opened.add(path)
        if reopened:
            call.reread = (call.compaction_row_at, call.requests_after, reopened)
            self.reread_calls.append(call)

    def _results(self, row, record):
        for block in script_utils.record_blocks(record, "tool_result"):
            call = self.by_id.get(block.get("tool_use_id"))
            if call is None:
                continue
            text = _result_text(block)
            call.result_row = row
            call.result_hash = transcript_pages.text_hash(_result_hash_source(block, text))
            call.result_chars = len(text)
            if block.get("is_error"):
                call.error = classify_error(text)
            if call.error is None or not call.error.opened_nothing:
                self._note_reread(call)
            if len(text) >= OVERSIZED_CHARS and not stored_result.is_stored_result(record, text):
                self.oversized.append(call)

    def _user_texts(self, row, record):
        for text in loop_transcript.record_texts(record):
            if text.startswith(loop_transcript.INTERRUPT_PREFIX):
                self.interrupts.append((row, len(text)))
            self._delivery_texts(row, text)

    def _attachment(self, row, record):
        attachment = record.get("attachment")
        if not isinstance(attachment, dict):
            return
        if attachment.get("type") == "queued_command" and isinstance(attachment.get("prompt"), str):
            self._delivery_texts(row, attachment["prompt"])
        if attachment.get("type") != "compact_file_reference":
            return
        filename = str(attachment.get("filename"))
        display_path = str(attachment.get("displayPath"))
        chars = len(filename) + len(display_path)
        group_key = self.compactions
        if self.file_references and self.file_references[-1][0] == group_key:
            self.file_references[-1][1].append((row, chars))
            return
        self.file_references.append((group_key, [(row, chars)]))

    def _delivery_texts(self, row, text):
        for found in loop_transcript.AGENT_MESSAGE.finditer(text):
            message = found.group(2).strip()
            delivery = _Message(row, len(message), transcript_pages.text_hash(message))
            self.messages[found.group(1)].append(delivery)
        for found in loop_transcript.NOTIFIED_TASK.finditer(text):
            notification = _Notification(row, len(text))
            self.notifications[found.group(1)].append(notification)

    def _queue(self, row, record):
        content = record.get("content")
        if not isinstance(content, str):
            return
        for found in loop_transcript.AGENT_MESSAGE.finditer(content):
            self.queue_rows[found.group(1)].append(row.number)
        for found in loop_transcript.NOTIFIED_TASK.finditer(content):
            self.queue_rows[found.group(1)].append(row.number)

    # ---- moments ----------------------------------------------------------------------------------------------

    def moments(self):
        found = []
        found.extend(self._call_rules())
        found.extend(self._delivery_moments())
        found.extend(self._file_reference_moments())
        found.extend(self._interrupt_moments(found))
        found = [moment for moment in found if moment is not None]
        return sorted(found, key=_moment_order)

    def collapse_moments(self, collapse_files):
        """One COLLAPSE moment for each collapse file at the first call of a COLLAPSE_TOOLS tool in the window whose
        command or path names it."""
        found = []
        for live_path in collapse_files:
            key = collapse_key(live_path)
            named = (
                call
                for call in self.calls
                if call.row.live and call.tool in COLLAPSE_TOOLS and any(key in text for text in call.acted_on)
            )
            call = next(named, None)
            if call is None:
                continue
            detail = f"first call that names it: {script_utils.one_line(call.target, COLLAPSE_CALL_CHARS)}"
            found.append(self._moment(COLLAPSE, False, call.parts(), call.tool, live_path, detail, [call.request_key]))
        return [moment for moment in found if moment is not None]

    def _call_rules(self):
        polls = poll_runs(self.calls)
        polled = {call.index for run in polls for call in run}
        found = []
        for run in polls:
            found.append(self._call_moment(POLL, run, f"{len(run)} calls, the result changed"))
        for call in self.calls:
            if call.is_sleep and call.index not in polled and not call.left_out_of_polls:
                found.append(self._call_moment(POLL, [call], "a sleep step"))
        for run in repeat_runs(self.calls, polled):
            edit_between = not run[0].is_write and run[-1].writes_before > run[0].writes_before
            between = "; an edit stands between" if edit_between else ""
            found.append(self._call_moment(REPEAT, run, f"{len(run)} calls, one result{between}"))
        for chain, retry in failed_chains(self.calls):
            count = f"{len(chain)} failures, " if len(chain) > 1 else ""
            retry_text = _retry_text(retry)
            found.append(self._call_moment(FAILED, chain, f"{count}{chain[0].error.label}; {retry_text}"))
        for call in self.calls:
            if call.error is not None and call.error.harness:
                found.append(self._call_moment(call.error.kind, [call], call.error.label, harness=True))
        for call in self.oversized:
            found.append(self._call_moment(OVERSIZED, [call], f"{call.result_chars} characters, not stored"))
        for call in self.reread_calls:
            row, requests, paths = call.reread
            reopened = ", ".join(paths)
            detail = f"opened before the compaction at #{row}, {requests} requests after it: {reopened}"
            found.append(self._call_moment(REREAD, [call], detail))
        return found

    def _call_moment(self, kind, calls, detail, harness=False):
        parts = [part for call in calls for part in call.parts()]
        requests = [call.request_key for call in calls if call.row.live]
        first = calls[0]
        return self._moment(kind, harness, parts, first.tool, first.target, detail, requests)

    def _moment(self, kind, harness, parts, tool, target, detail, request_keys=()):
        live = [(row, chars) for row, chars in parts if row.live]
        if not live:
            return None
        rows = sorted({row.number: row.time for row, _chars in live}.items())
        return Moment(
            kind,
            harness,
            tuple(number for number, _time in rows),
            rows[0][1],
            rows[-1][1],
            tool,
            target,
            detail,
            sum(chars for _row, chars in live),
            self._request_usage(request_keys),
        )

    def _request_usage(self, request_keys):
        held = [self.usage[key] for key in dict.fromkeys(request_keys) if key in self.usage]
        if not held:
            return None
        return {name: sum(usage.get(name, 0) for usage in held) for name in code_context.USAGE_KEYS}

    def _delivery_moments(self):
        found = []
        for agent, messages in self.messages.items():
            notes = self.notifications.get(agent, [])
            by_text = collections.defaultdict(list)
            for message in messages:
                by_text[message.digest].append(message)
            for same in by_text.values():
                if len(same) > 1:
                    found.append(self._equal_messages(agent, same, messages, notes))
                else:
                    found.append(self._paired(agent, same[0], messages, notes))
        return found

    def _equal_messages(self, agent, same, messages, notes):
        named = _notes_before_next_message(notes, messages, same[0].row.number, same[-1].row.number)
        last_row = max([note.row.number for note in named] + [same[-1].row.number])
        copies = self._copies(agent, _previous_delivery_row(messages + notes, same[0].row.number), last_row)
        detail = f"the same report {len(same)} times"
        if named:
            detail += f"; notification at {_rows_text(note.row.number for note in named)}"
        parts = [(message.row, message.chars) for message in same]
        return self._moment(DELIVERY, False, parts, "", agent, detail + copies)

    def _paired(self, agent, message, messages, notes):
        row_number = message.row.number
        notified = _notes_before_next_message(notes, messages, row_number, row_number)
        if not notified:
            return None
        note = notified[0]
        previous_row = _previous_delivery_row(messages + notes, row_number)
        copies = self._copies(agent, previous_row, note.row.number)
        parts = [(message.row, message.chars), (note.row, note.chars)]
        return self._moment(DELIVERY, True, parts, "", agent, "a report and its notification" + copies)

    def _copies(self, agent, previous_row, last_row):
        """The queue rows of the agent after its previous delivery (row `previous_row`, 0 for none) up to `last_row`,
        a copy that stands before the report's own row included."""
        rows = [row for row in self.queue_rows.get(agent, []) if previous_row < row <= last_row]
        return f"; queue copies at {_rows_text(rows)}" if rows else ""

    def _file_reference_moments(self):
        found = []
        for _key, references in self.file_references:
            detail = f"{len(references)} files listed again after a compaction"
            found.append(self._moment(COMPACT_FILE_REFERENCE, True, references, "", f"{len(references)} files", detail))
        return found

    def _interrupt_moments(self, found):
        """A text row that carries the interrupt notice joins the INTERRUPTED result of a call in its own row or an
        adjacent one; any other makes a moment of its own."""
        merged = set()
        interrupted = [moment for moment in found if moment is not None and moment.kind == INTERRUPTED]
        for moment in interrupted:
            merged.update(
                row.number for row, _chars in self.interrupts if any(abs(row.number - n) <= 1 for n in moment.rows)
            )
        return [
            self._moment(INTERRUPTED, True, [(row, chars)], "", "", "interrupted with no call result")
            for row, chars in self.interrupts
            if row.number not in merged
        ]


def _moment_order(moment):
    """Sort by rows; moments that tie on rows fall back to kind, tool, target, detail and size, so the order never
    depends on the order the rules found them in."""
    return (moment.rows, moment.kind, moment.tool, moment.target, moment.detail, moment.item_chars)


def _notes_before_next_message(notes, messages, first_row, report_row):
    """The notes after row `first_row` and before the first message that stands after row `report_row`."""
    later = [message.row.number for message in messages if message.row.number > report_row]
    bound = min(later) if later else float("inf")
    return [note for note in notes if first_row < note.row.number < bound]


def _previous_delivery_row(events, first_row):
    """The row of the last delivery before `first_row`; 0 when there is none."""
    earlier = [event.row.number for event in events if event.row.number < first_row]
    return max(earlier, default=0)


def _rows_text(rows):
    return ", ".join(f"#{row}" for row in rows)


def _result_text(block):
    content = block.get("content")
    texts = stored_result.block_result_texts(content)
    return "\n".join(texts)


def _result_hash_source(block, text):
    """The text a result is hashed from: canonical JSON of a list content, so an image part counts; else the text."""
    content = block.get("content")
    if isinstance(content, list):
        return script_utils.canonical_json(content)
    return text


def _head_time(transcript_path):
    with open(transcript_path, "rb") as handle:
        return transcript_pages.first_timestamp(handle)


def transcript_moments(transcript_path, window, collapse_files=()):
    """The Scan of a transcript file. `collapse_files` are the live paths of toolkit files; the first call that names
    each is a COLLAPSE moment. An OSError for a file that cannot be read passes through."""
    if run_transcripts.written_before(transcript_path, window.since):
        return Scan([], False, 0)
    reader = _Reader(window, _head_time(transcript_path))
    unread = 0
    with open(transcript_path, "rb") as handle:
        for number, line in enumerate(handle, 1):
            if not line.endswith(b"\n"):
                continue
            record = transcript_lines.parse_object(line)
            if record is None:
                unread += 1
                continue
            reader.take(number, record)
    moments = reader.moments() + reader.collapse_moments(collapse_files)
    return Scan(moments, True, unread, reader.unread_steps)


def collapse_key(live_path):
    """The text a call must hold to name a collapse file: its path below its `.claude/` or `agent-evals/` folder, so
    any home, repo or worktree copy matches; the whole path for any other."""
    for root in COLLAPSE_ROOTS:
        if root in live_path:
            return live_path.split(root, 1)[1]
    return live_path
