"""transcript_pages.py: a transcript as text, and that text as pages. Pure: it reads no file and keeps no state.

`render_transcript` turns the bytes of a transcript into one text stream and its pages (`Rendering`). Apart from image
data, which prints as its media type and size, and the rows of `LEFT_OUT_TRANSPORT_KINDS` and `LEFT_OUT_ATTACHMENTS`,
which print a header line only and are counted in `left_out` (the system prompt and tool schemas included), nothing a
model saw or wrote is cut: a repeat of a block of 400 characters or more prints as a pointer that `Rendering.blocks`
can print whole. `check_quote` is the one test of a reader's quote against a page body. Standard library,
`api_error_stop`, `script_utils`, `steering_files`, `stored_result` and `transcript_lines`. It owns `escape_text`,
`text_hash` and `utf8_size`."""
import bisect
import dataclasses
import hashlib
import json
import re

import agy_transcripts
import api_error_stop
import script_utils
import steering_files
import stored_result
import transcript_lines

UNSAFE_CHARACTER = re.compile("[\x00-\x08\x0b-\x1f\x7f-\x9f\ud800-\udfff]")
PAGE_CHARS = 24000
PAGE_BYTES = 27000
REPEAT_MIN_CHARS = 400
SHARED_MIN_TRANSCRIPTS = 5
TRANSPORT_STRING_MIN = 60
FULL_LENGTH_FIELDS = ("wireToolInputs", "planContent")
QUOTE_MIN_CHARS = 30
QUOTE_TAIL_CHARS = 2000
PAGE_SLOT_WIDTH = 5
FIRST_LINE_CAP = 200
REF_LENGTH = 12
SHARED_ITEM_PREFIX = "shared"

TEXT_FIELD_KINDS = ("system", "queue-operation")
PRINTING_TRANSPORT_KINDS = ("api-request", "last-prompt", "ai-title", "custom-title", "file-history-snapshot",
                            "file-history-delta")
LEFT_OUT_TRANSPORT_KINDS = ("data-flow-records", "data-flow-incomplete", "session-owner", "atis-latch", "mode",
                            "permission-mode", "agent-name", "agent-setting", "cost-state", "derived-from",
                            "tools-used", "api-request-blob", "api-request-shape")
LEFT_OUT_ATTACHMENTS = ("prompt_snapshot", "deferred_tools_record")
HEADER_META_KEYS = ("type", "timestamp", "isSidechain", "isMeta", "isCompactSummary")
UNSHOWN_META_KEYS = ("cwd", "version", "gitBranch", "userType", "entrypoint", "slug")
ROW_META_KEYS = (*HEADER_META_KEYS, *UNSHOWN_META_KEYS)
METADATA_KIND = "row metadata"
RENDERED_KEYS = ("rendered", "renderedInHumanTurn")
IDS_KIND = "ids"
NON_TEXT_KIND = "non-text fields"
DIGEST_PATH = re.compile(r"(?:hash|digest)(?:\[\d+\])*$", re.IGNORECASE)
HEX_STRING = re.compile(r"[0-9a-fA-F]{32,}")
BASE64_MIN_CHARS = 512
BASE64_MIN_DISTINCT = 16
DATA_URI_BASE64 = re.compile(r"data:([A-Za-z0-9.+/-]+);base64,([A-Za-z0-9+/_-]{512,}={0,2})")
BASE64_BLOB = re.compile(r"(?<![A-Za-z0-9+/=_-])([A-Za-z0-9+/]{512,}={0,2})(?![A-Za-z0-9+/=_-])")
CHUNK_JOIN_CHARS = 200000
CHUNK_SEPARATOR = "\x00"
ID_KEY = re.compile(r"id|uuid|signature|.*_id|.*_uuid|.*(Id|ID|Uuid|UUID)")


def escape_text(text, undecodable=False):
    """`text` with each control character other than newline and tab and each lone surrogate as `\\xNN` or `\\uNNNN`.
    With `undecodable` (text decoded with surrogateescape), a surrogate from `\\udc80` to `\\udcff` is an undecodable
    byte and prints as `\\xNN`. Nothing else changes."""
    return UNSAFE_CHARACTER.sub(lambda match: _escaped_character(match, undecodable), text)


def _escaped_character(match, undecodable):
    code = ord(match.group())
    if undecodable and 0xDC80 <= code <= 0xDCFF:
        return f"\\x{code - 0xDC00:02x}"
    if code >= 0xD800:
        return f"\\u{code:04x}"
    return f"\\x{code:02x}"


def text_hash(text):
    """The hex SHA-256 of the text, lone surrogates kept."""
    return hashlib.sha256(text.encode("utf-8", errors="surrogatepass")).hexdigest()


def utf8_size(text):
    """The number of UTF-8 bytes of the text, lone surrogates kept."""
    return len(text.encode("utf-8", errors="surrogatepass"))


def ref_of(digest):
    """The short name of a block or a row: the first characters of its hash."""
    return digest[:REF_LENGTH]


def shared_item_id(digest):
    """The item id of the shared block with this hash."""
    return f"{SHARED_ITEM_PREFIX}:{ref_of(digest)}"


def page_spans(text):
    """The (start, end) character offsets of each page of `text`. A page is at most PAGE_CHARS characters and PAGE_BYTES
    UTF-8 bytes, cut after the last newline that fits, else at the limit. The spans join to the whole text."""
    spans = []
    start = 0
    while start < len(text):
        end = min(start + PAGE_CHARS, len(text))
        encoded = text[start:end].encode("utf-8")
        if len(encoded) > PAGE_BYTES:
            end = start + len(encoded[:PAGE_BYTES].decode("utf-8", errors="ignore"))
        if end < len(text):
            newline = text.rfind("\n", start, end)
            if newline >= start:
                end = newline + 1
        spans.append((start, end))
        start = end
    return spans


def check_quote(body, quote):
    """None when `quote` is an exact substring of the last QUOTE_TAIL_CHARS characters of the page `body`, of at least
    QUOTE_MIN_CHARS characters (the whole body, less its final newline, when the body is shorter), else the reason it
    is refused."""
    if quote is None:
        return "no quote given"
    if len(body) < QUOTE_MIN_CHARS:
        if quote in (body, body.removesuffix("\n")):
            return None
        return f"the page body is {len(body)} characters, so the quote must be the whole body"
    if not quote:
        return "no quote given"
    if len(quote) < QUOTE_MIN_CHARS:
        return f"the quote is {len(quote)} characters; at least {QUOTE_MIN_CHARS} are needed"
    if quote not in body:
        return "the quote is not an exact substring of the page body (headers and footers are not body)"
    if quote not in body[-QUOTE_TAIL_CHARS:]:
        return f"the quote must come from the last {QUOTE_TAIL_CHARS:,} characters of the page"
    return None


def _base64_note(media_type, data):
    """How unprinted base64 data is described: its media type and decoded size."""
    return f"{media_type or 'unknown media type'}, {len(data) * 3 // 4} bytes, not printed"


def _looks_like_base64_blob(payload):
    """Whether a long contiguous base64-alphabet string has the character mix of binary base64 rather than filler."""
    if len(set(payload)) < BASE64_MIN_DISTINCT:
        return False
    has_upper = any("A" <= ch <= "Z" for ch in payload)
    has_lower = any("a" <= ch <= "z" for ch in payload)
    has_digit = any("0" <= ch <= "9" for ch in payload)
    return has_upper and has_lower and has_digit


def _replace_data_uri(match):
    return f"[{_base64_note('base64 ' + match.group(1), match.group(2))}]"


def _replace_base64_blob(match):
    payload = match.group(1)
    if not _looks_like_base64_blob(payload):
        return payload
    return f"[{_base64_note('base64 payload', payload)}]"


def scrub_base64_text(text):
    """Replace large base64 data URIs and bare base64 binary payloads in text with a short quotable placeholder."""
    if len(text) < BASE64_MIN_CHARS:
        return text
    text = DATA_URI_BASE64.sub(_replace_data_uri, text)
    return BASE64_BLOB.sub(_replace_base64_blob, text)


def _scrub_images(value, inside_image=False):
    """The JSON value with each base64 payload inside an image (a dict whose `type` is `image`) replaced by its media
    type and size. A base64 key outside an image is text and stays."""
    if isinstance(value, list):
        return [_scrub_images(item, inside_image) for item in value]
    if not isinstance(value, dict):
        return value
    in_image = inside_image or value.get("type") == "image"
    scrubbed = {}
    for key, item in value.items():
        is_payload = isinstance(item, str) and (key == "base64" or (key == "data" and value.get("type") == "base64"))
        if in_image and is_payload:
            media = value.get("media_type") or (value.get("type") if key == "base64" else None)
            scrubbed[key] = f"[{_base64_note(media, item)}]"
        else:
            scrubbed[key] = _scrub_images(item, in_image)
    return scrubbed


def _json(value, scrub_images=True):
    """The value as one JSON text. A tool_use input is printed with `scrub_images=False`: it is never an image."""
    if scrub_images:
        value = _scrub_images(value)
    return json.dumps(value, ensure_ascii=False)


def _strings(value, path="", ids=None, others=None):
    """Each (path, string) of a JSON value. A string under an id key is left out and, when `ids` is a list, added to
    it; a value that is no string, list or object is left out and, when `others` is a list, added to it."""
    if isinstance(value, str):
        yield path, value
    elif isinstance(value, dict):
        for key, item in value.items():
            if ID_KEY.fullmatch(key) and isinstance(item, str):
                if ids is not None:
                    ids.append(item)
                continue
            yield from _strings(item, f"{path}.{key}" if path else str(key), ids, others)
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from _strings(item, f"{path}[{index}]", ids, others)
    elif others is not None:
        others.append(value)


def _first_line(text):
    line = text.split("\n", 1)[0]
    if len(line) > FIRST_LINE_CAP:
        return line[:FIRST_LINE_CAP] + "…"
    return line


@dataclasses.dataclass(frozen=True)
class Window:
    """The `--since` and `--until` epoch seconds of a run; None is open."""
    since: float | None = None
    until: float | None = None

    def holds(self, epoch):
        """Whether a row at `epoch` (None: no time known) is inside. With no time, a row is inside only when the
        window is open."""
        if epoch is None:
            return self.since is None and self.until is None
        if self.since is not None and epoch < self.since:
            return False
        return not self.is_after(epoch)

    def is_after(self, epoch):
        """Whether `epoch` is known, the window has an end, and `epoch` is past it."""
        return self.until is not None and epoch is not None and epoch > self.until


OPEN_WINDOW = Window()


@dataclasses.dataclass
class Rendering:
    """One transcript as text. `row_starts` is (stream offset, line number) per row in the window; `left_out` maps a
    kind to [rows, bytes]; `blocks` maps a ref to the whole text a pointer names (a row's text has its own pointers
    written out); `block_hashes` holds every block of REPEAT_MIN_CHARS or more; `shared_texts` holds the text of each
    block named in `shared_hashes`; `named_stored` holds the stored files its rows name, in the window or out of it;
    `steering_named` holds the steering file names its rows load, rows after the window's `until` left out."""
    text: str
    spans: list
    row_starts: list
    left_out: dict
    blocks: dict
    block_hashes: set
    shared_texts: dict
    named_stored: set
    steering_named: set
    first_time: str | None
    last_time: str | None
    turn_pages: tuple = ()
    body_cache: list | None = None

    def bodies(self):
        """The page bodies, built once."""
        if self.body_cache is None:
            self.body_cache = [self.text[start:end] for start, end in self.spans]
        return self.body_cache

    def row_span(self, page_index):
        """The first and last line number of the rows on page `page_index` (0-based), the row that holds the page's
        first character included; None when no row is on it."""
        start, end = self.spans[page_index]
        first = max(bisect.bisect_right(self.row_starts, start, key=lambda row: row[0]) - 1, 0)
        last = bisect.bisect_left(self.row_starts, end, key=lambda row: row[0]) - 1
        if last < first:
            return None
        return self.row_starts[first][1], self.row_starts[last][1]


def plain_rendering(text, undecodable=False):
    """A Rendering of text that has no rows: a stored file, a shared block, a repeat printed in parts. `undecodable`
    is escape_text's."""
    text = escape_text(text, undecodable)
    return Rendering(text, page_spans(text), [], {}, {}, set(), {}, set(), set(), None, None)


def no_stored_files(name):
    """A stored-file reader that finds nothing."""
    return None


def render_transcript(raw, window=OPEN_WINDOW, shared_hashes=frozenset(), stored_text=no_stored_files):
    """The Rendering of transcript bytes. `stored_text(name)` gives a stored result's text by file name, or None."""
    renderer = _Renderer(window, shared_hashes, stored_text)
    renderer.read(raw)
    draft_text = renderer.joined(lambda offset: "0" * PAGE_SLOT_WIDTH)
    starts = [start for start, _end in page_spans(draft_text)]

    def page_number(offset):
        return f"{bisect.bisect_right(starts, offset):0{PAGE_SLOT_WIDTH}d}"

    text = renderer.joined(page_number)
    spans = page_spans(text)
    blocks = {ref: text[start:end] for ref, (start, end) in renderer.spans.items()}
    blocks.update(renderer.row_texts)
    turns = _turn_pages(spans, renderer.human_turn_offsets, renderer.turn_offsets)
    return Rendering(text, spans, renderer.row_starts, renderer.left_out, blocks, renderer.block_hashes,
                     renderer.shared_texts, renderer.named_stored, renderer.steering_named, renderer.first_time,
                     renderer.last_time, turns)


def _has_human_text(record):
    """Whether a `user` row carries human text rather than only `tool_result` blocks."""
    message = record.get("message")
    if not isinstance(message, dict):
        return False
    content = message.get("content")
    if isinstance(content, str):
        return bool(content.strip())
    if isinstance(content, list):
        return any(not (isinstance(part, dict) and part.get("type") == "tool_result") for part in content)
    return False


def _offsets_to_pages(starts, offsets):
    """Sorted distinct 1-based page numbers > 1 where any offset in `offsets` lands."""
    pages = set()
    for offset in offsets:
        if offset <= 0:
            continue
        page = bisect.bisect_right(starts, offset)
        if page > 1:
            pages.add(page)
    return tuple(sorted(pages))


def _turn_pages(spans, human_offsets, all_offsets):
    """1-based page numbers where a turn starts: human turns when present, else any user/assistant turn."""
    starts = [start for start, _end in spans]
    human = _offsets_to_pages(starts, human_offsets)
    return human if human else _offsets_to_pages(starts, all_offsets)


class _PageSlot:
    """The place in the stream where a pointer names the page that first printed its block: a fixed width, so the
    pages are the same before and after the number is known."""

    def __init__(self, offset):
        self.offset = offset


class _Renderer:
    def __init__(self, window, shared_hashes, stored_text):
        self.window = window
        self.shared_hashes = shared_hashes
        self.stored_text = stored_text
        self.parts = []
        self.length = 0
        self.expanded = []
        self.row_starts = []
        self.human_turn_offsets = []
        self.turn_offsets = []
        self.left_out = {}
        self.counted = set()
        self.spans = {}
        self.row_texts = {}
        self.first_offsets = {}
        self.block_hashes = set()
        self.shared_texts = {}
        self.named_stored = set()
        self.steering_named = set()
        self.seen_texts = set()
        self.segments = []
        self.pending = []
        self.pending_chars = 0
        self.held_hits = set()
        self.seen_rows = {}
        self.row_number = 0
        self.clock = RowClock(None)
        self.first_time = None
        self.last_time = None

    def joined(self, page_number):
        """The stream with each page slot written by `page_number(offset)`."""
        return "".join(page_number(part.offset) if isinstance(part, _PageSlot) else part for part in self.parts)

    def read(self, raw):
        lines = raw.split(b"\n")
        unfinished = lines[-1] != b""
        if not unfinished:
            lines.pop()
        self.clock = RowClock(first_timestamp(lines))
        for number, line in enumerate(lines, 1):
            self._row(number, line, unfinished and number == len(lines))

    def _emit(self, text, expanded=None):
        """Print `text` escaped. `expanded` is what stands for it in the whole text of the row (a pointer stands for
        its block); it is `text` when not given."""
        text = escape_text(text)
        self.parts.append(text)
        self.length += len(text)
        self.expanded.append(text if expanded is None else expanded)

    def _emit_page_slot(self, offset):
        self.parts.append(_PageSlot(offset))
        self.length += PAGE_SLOT_WIDTH

    def _count_left_out(self, kind, size):
        entry = self.left_out.setdefault(kind, [0, 0])
        if (self.row_number, kind) not in self.counted:
            self.counted.add((self.row_number, kind))
            entry[0] += 1
        entry[1] += size

    def _row(self, number, line, unfinished):
        self.row_number = number
        record = None if unfinished else transcript_lines.parse_object(line)
        if record is not None:
            self.named_stored.update(stored_result.stored_names(record))
        time_text, row_epoch = self.clock.time_of(record)
        if not self.window.is_after(row_epoch):
            self.steering_named.update(steering_files.names_in_row(record))
        if not self.window.holds(row_epoch):
            self._count_left_out("outside window", len(line))
            return
        self.first_time = self.first_time or time_text
        self.last_time = time_text or self.last_time
        self.row_starts.append((self.length, number))
        if record is not None and not record.get("isMeta"):
            row_kind = record.get("type")
            if (row_kind == "user" and _has_human_text(record)) or row_kind == "USER_INPUT":
                self.human_turn_offsets.append(self.length)
                self.turn_offsets.append(self.length)
            elif row_kind in ("assistant", "PLANNER_RESPONSE"):
                self.turn_offsets.append(self.length)
        self._rendered_row(number, line, record, time_text, unfinished)

    def _rendered_row(self, number, line, record, time_text, unfinished):
        kind = str(record.get("type", "unknown")) if record is not None else "malformed"
        if unfinished:
            kind = "unfinished"
        self._emit(f"#{number} {time_text or '-'} {kind}{_flags(record)}\n")
        if kind in LEFT_OUT_TRANSPORT_KINDS:
            self._count_left_out(kind, len(line))
            return
        left_out_attachment = _left_out_attachment_type(record)
        if left_out_attachment:
            self._count_left_out(left_out_attachment, len(line))
            return
        row_hash = hashlib.sha256(line).hexdigest()
        if row_hash in self.seen_rows:
            self._row_pointer(row_hash)
            return
        body_start = self.length
        self.expanded = []
        if record is None:
            self._emit_block("raw", line.decode("utf-8", errors="surrogateescape"), undecodable=True)
        else:
            self._body(kind, line, record)
        if self.length == body_start:
            return
        row_text = "".join(self.expanded)
        self.seen_rows[row_hash] = (number, kind, _first_line(row_text), len(row_text), body_start)
        self.row_texts[ref_of(row_hash)] = row_text

    def _row_pointer(self, row_hash):
        first_number, first_kind, first_line, size, body_start = self.seen_rows[row_hash]
        self._emit(f"[repeat row: same bytes as #{first_number} · {first_kind} · first line: {first_line!r} · "
                   f"{size} characters · ref {ref_of(row_hash)} · first printed on page ")
        self._emit_page_slot(body_start)
        self._emit("]\n")

    def _body(self, kind, line, record):
        if kind in script_utils.CONVERSATION_RECORD_TYPES:
            self._conversation(record)
        elif agy_transcripts.is_agy_record(record):
            self._agy_row(kind, record)
        elif kind == "attachment":
            self._attachment(record)
        elif kind in TEXT_FIELD_KINDS:
            self._printed_strings(kind, line, record, 0)
        elif kind in PRINTING_TRANSPORT_KINDS:
            self._printed_strings(kind, line, record, TRANSPORT_STRING_MIN)
        else:
            self._emit_block("json", _json(record))

    def _agy_row(self, kind, record):
        usage_fields = {k: record[k] for k in ("input_tokens", "cache_read_tokens", "output_tokens") if k in record}
        if usage_fields:
            usage_size = utf8_size(_json(usage_fields))
            self._count_left_out("usage", usage_size)
        if kind == "PLANNER_RESPONSE":
            self._agy_planner(record)
        elif kind == "GENERIC":
            self._agy_generic(record)
        else:
            content = record.get("content")
            if isinstance(content, str) and content:
                self._emit_block("text", content)
            elif content is not None:
                self._emit_block("json", _json(content))

    def _agy_planner(self, record):
        thinking = record.get("thinking")
        if isinstance(thinking, str) and thinking:
            self._emit("[thinking]\n")
            self._emit_block("thinking", thinking)
        content = record.get("content")
        if isinstance(content, str) and content:
            self._emit_block("text", content)
        for tool_call in record.get("tool_calls") or []:
            if not isinstance(tool_call, dict):
                self._emit_block("json", _json(tool_call))
                continue
            name = tool_call.get("name", "")
            args = agy_transcripts.decode_tool_args(tool_call.get("args"))
            self._tool_use({"name": name, "input": args})

    def _agy_generic(self, record):
        error = record.get("error")
        self._emit("[tool_result is_error]\n" if error else "[tool_result]\n")
        content = record.get("content")
        if isinstance(content, str) and content:
            self._emit_block("tool_result", content)
        elif content is not None:
            self._emit_block("tool_result", _json(content))
        if error:
            self._emit_block("tool_result", error if isinstance(error, str) else _json(error))

    def _printed_strings(self, kind, line, record, minimum):
        """Print each string of the row that is at least `minimum` characters and, for a transport row, equals no
        printed text; the ids and, for a transport row, the rest are counted as left out."""
        fields = {key: value for key, value in record.items() if key not in ROW_META_KEYS}
        ids = []
        others = []
        printed_bytes = 0
        for path, text in _strings(fields, ids=ids, others=others):
            escaped = escape_text(text)
            held_elsewhere = bool(minimum) and self._is_printed(escaped)
            if len(text) < minimum or not text or held_elsewhere or (minimum and _is_digest(path, text)):
                continue
            self._emit(f"{path}: ")
            self._emit_block(kind, text)
            printed_bytes += utf8_size(text)
        self._count_dropped(ids, [] if minimum else others)
        if minimum:
            line_size = len(line)
            left_out_bytes = max(line_size - printed_bytes, 0)
            self._count_left_out(kind, left_out_bytes)
        else:
            self._count_row_metadata(record)

    def _count_row_metadata(self, record):
        """Count the string values of the row keys that the row header does not show as left out."""
        metadata_bytes = 0
        for key in UNSHOWN_META_KEYS:
            value = record.get(key)
            if isinstance(value, str):
                metadata_bytes += utf8_size(value)
        if metadata_bytes:
            self._count_left_out(METADATA_KIND, metadata_bytes)

    def _count_dropped(self, ids, others):
        """Count the ids and the values that are no text of a row as left out."""
        if ids:
            ids_size = sum(utf8_size(text) for text in ids)
            self._count_left_out(IDS_KIND, ids_size)
        if others:
            other_texts = [json.dumps(value) for value in others]
            others_size = sum(utf8_size(text) for text in other_texts)
            self._count_left_out(NON_TEXT_KIND, others_size)

    def _conversation(self, record):
        message = record.get("message")
        if not isinstance(message, dict):
            self._emit_block("json", _json(record))
            self._print_stored_files(record)
            return
        if "usage" in message:
            usage_size = utf8_size(_json(message["usage"]))
            self._count_left_out("usage", usage_size)
        self._unprinted_fields(message, ("content", "usage"))
        content = message.get("content")
        if isinstance(content, str):
            self._emit_block("text", content)
        elif isinstance(content, list):
            for item in content:
                self._content_item(item)
        elif content is not None:
            self._emit_block("json", _json(content))
        self._tool_use_result(record)
        self._unprinted_fields(record, (*ROW_META_KEYS, "message", "toolUseResult"))
        self._count_row_metadata(record)

    def _unprinted_fields(self, item, handled_keys):
        """Print or count the fields of a row, message or content block other than `handled_keys`, which its
        caller prints, counts or drops. Print each string that no printed text holds, when it has 60 characters or
        more or sits under a key of FULL_LENGTH_FIELDS (any length). Count the copies of printed text as "row field
        copy", the other short strings as "short row field", then the ids and the values that are no text. A short
        string is a copy only when it equals a printed text."""
        fields = {key: value for key, value in item.items() if key not in handled_keys}
        ids = []
        others = []
        copy_bytes = 0
        short_bytes = 0
        for path, text in _strings(fields, ids=ids, others=others):
            must_print = len(text) >= TRANSPORT_STRING_MIN or _prints_at_any_length(path)
            if must_print and self._held_elsewhere(text):
                copy_bytes += utf8_size(text)
            elif must_print:
                self._emit(f"{path}: ")
                self._emit_block("row field", text)
            elif self._is_printed(escape_text(text)):
                copy_bytes += utf8_size(text)
            else:
                short_bytes += utf8_size(text)
        if copy_bytes:
            self._count_left_out("row field copy", copy_bytes)
        if short_bytes:
            self._count_left_out("short row field", short_bytes)
        self._count_dropped(ids, others)

    def _content_item(self, item):
        kind = item.get("type") if isinstance(item, dict) else None
        if kind == "text" and isinstance(item.get("text"), str):
            self._emit_block("text", item["text"])
            self._unprinted_fields(item, ("type", "text"))
        elif kind == "thinking" and isinstance(item.get("thinking"), str):
            self._emit("[thinking]\n")
            self._emit_block("thinking", item["thinking"])
            signature = str(item.get("signature", ""))
            signature_size = utf8_size(signature)
            self._count_left_out("signature", signature_size)
            self._unprinted_fields(item, ("type", "thinking", "signature"))
        elif kind == "tool_use":
            self._tool_use(item)
            self._unprinted_fields(item, ("type", "name", "input"))
        elif kind == "tool_result":
            self._tool_result(item)
            self._unprinted_fields(item, ("type", "content", "is_error"))
        elif kind == "image":
            self._emit(f"[image {_image_note(item)}]\n")
            self._unprinted_fields(item, ("type", "source"))
        else:
            self._emit_block("json", _json(item))

    def _tool_use(self, item):
        self._emit(f"[tool_use {item.get('name', '')}]\n")
        tool_input = item.get("input")
        if not isinstance(tool_input, dict):
            self._emit_block("tool_use input", _json(tool_input, scrub_images=False))
            return
        for key, value in tool_input.items():
            self._emit(f"{key}: ")
            self._emit_block("tool_use input", value if isinstance(value, str) else _json(value, scrub_images=False))

    def _tool_result(self, item):
        self._emit("[tool_result is_error]\n" if item.get("is_error") else "[tool_result]\n")
        content = item.get("content")
        if isinstance(content, str):
            self._emit_block("tool_result", content)
        elif isinstance(content, list):
            for part in content:
                self._tool_result_part(part)
        elif content is not None:
            self._emit_block("tool_result", _json(content))

    def _tool_result_part(self, part):
        text = stored_result.result_part_text(part)
        if text is not None:
            self._emit_block("tool_result", text)
            if isinstance(part, dict):
                self._unprinted_fields(part, ("type", "text"))
        elif isinstance(part, dict) and part.get("type") == "image":
            self._emit(f"[image {_image_note(part)}]\n")
            self._unprinted_fields(part, ("type", "source"))
        else:
            self._emit_block("tool_result", _json(part))

    def _print_stored_files(self, record):
        """Print the stored files the row names. Returns (names, names of the files that are missing)."""
        names = stored_result.stored_names(record)
        missing = [name for name in names if not self._stored_file(name)]
        return names, missing

    def _tool_use_result(self, record):
        """Print the stored files the row names, then its toolUseResult unless a copy of its text printed above."""
        names, missing = self._print_stored_files(record)
        if "toolUseResult" not in record:
            return
        has_plain_text = any(text.strip() and not stored_result.is_stored_text(text)
                             for text in stored_result.result_texts(record))
        if not missing and (names or has_plain_text):
            copy_size = utf8_size(_json(record["toolUseResult"]))
            self._count_left_out("toolUseResult copy", copy_size)
            return
        self._emit("[toolUseResult]\n")
        self._emit_block("toolUseResult", _json(record["toolUseResult"]))

    def _stored_file(self, name):
        text = self.stored_text(name)
        if text is None:
            self._emit(f"[stored result {name} is not in the tool-results folders of this session]\n")
            return False
        self._emit(f"[stored result {name}]\n")
        self._emit_block("stored result", text, undecodable=True)
        return True

    def _attachment(self, record):
        attachment = record.get("attachment")
        rendered = _rendered_texts(record)
        if attachment is None and not rendered:
            self._emit_block("attachment", _json(record))
            return
        if rendered:
            self._rendered_attachment(attachment, rendered)
        else:
            self._emit_block("attachment", _json(attachment))
        self._unprinted_fields(record, (*ROW_META_KEYS, "attachment", *RENDERED_KEYS))
        self._count_row_metadata(record)

    def _rendered_attachment(self, attachment, rendered):
        for text in rendered:
            self._emit_block("attachment", text)
        ids = []
        others = []
        for path, text in _strings(attachment, ids=ids, others=others):
            if self._held_elsewhere(text):
                self._count_left_out("attachment copy", utf8_size(text))
                continue
            self._emit(f"{path}: ")
            self._emit_block("attachment", text)
        self._count_dropped(ids, others)

    def _is_printed(self, escaped):
        """Whether the escaped text is empty or equals a text printed before it in this transcript."""
        return not escaped or escaped in self.seen_texts

    def _held_elsewhere(self, text):
        escaped = escape_text(text)
        if self._is_printed(escaped) or escaped in self.held_hits:
            return True
        held = any(escaped in segment for segment in self.segments) or any(escaped in chunk for chunk in self.pending)
        if held:
            self.held_hits.add(escaped)
        return held

    def _emit_block(self, kind, text, undecodable=False):
        """Print `text` and a newline, or a pointer when a block of REPEAT_MIN_CHARS or more printed before."""
        text = scrub_base64_text(escape_text(text, undecodable))
        if len(text) < REPEAT_MIN_CHARS:
            self._remember(text)
            self._emit(text + "\n")
            return
        digest = text_hash(text)
        ref = ref_of(digest)
        self.block_hashes.add(digest)
        description = f"first line: {_first_line(text)!r} · {len(text)} characters · {kind} · ref {ref}"
        if digest in self.shared_hashes:
            self.shared_texts.setdefault(digest, text)
            self._remember(text)
            self._emit(f"[shared block: {description} · printed once in the shared groups, item "
                       f"{shared_item_id(digest)}]\n", expanded=text + "\n")
        elif digest in self.first_offsets:
            self._emit(f"[repeat: {description} · first printed on page ", expanded=text + "\n")
            self._emit_page_slot(self.first_offsets[digest])
            self._emit("]\n", expanded="")
        else:
            self.first_offsets[digest] = self.length
            self.spans[ref] = (self.length, self.length + len(text))
            self._remember(text)
            self._emit(text + "\n")

    def _remember(self, text):
        self.seen_texts.add(text)
        self.pending.append(text)
        self.pending_chars += len(text)
        if self.pending_chars >= CHUNK_JOIN_CHARS:
            self.segments.append(CHUNK_SEPARATOR.join(self.pending))
            self.pending = []
            self.pending_chars = 0


def first_timestamp(lines):
    """The first timestamp that any row of the file holds; None when none does."""
    for line in lines:
        record = transcript_lines.parse_object(line)
        stamp = _usable_timestamp(record) if record is not None else None
        if stamp:
            return stamp
    return None


def _usable_timestamp(record):
    """The record's timestamp text when `api_error_stop.record_epoch` reads it; else None, and the row then takes the
    time of the row before it."""
    if api_error_stop.record_epoch(record) is None:
        return None
    return agy_transcripts.record_timestamp(record)


class RowClock:
    """The time a row prints: its own usable stamp, else the row before it, else the head of the file."""

    def __init__(self, head_time):
        self.head_time = head_time
        self.previous_time = None

    def time_of(self, record):
        """(time text, epoch) of a row; `record` is None for a row that did not parse."""
        stamp = _usable_timestamp(record) if record is not None else None
        if stamp:
            self.previous_time = stamp
        time_text = stamp or self.previous_time or self.head_time
        epoch = api_error_stop.record_epoch({"timestamp": time_text})
        return time_text, epoch


def _left_out_attachment_type(record):
    """The attachment type of a row whose type is in LEFT_OUT_ATTACHMENTS; None for any other row."""
    if record is None:
        return None
    attachment = record.get("attachment")
    if not isinstance(attachment, dict):
        return None
    attachment_type = attachment.get("type")
    if attachment_type in LEFT_OUT_ATTACHMENTS:
        return attachment_type
    return None


def _prints_at_any_length(path):
    """Whether a string path sits under a key of FULL_LENGTH_FIELDS."""
    root = re.split(r"[.\[]", path, maxsplit=1)[0]
    return root in FULL_LENGTH_FIELDS


def _is_digest(path, text):
    """Whether a transport string is a hash or digest: it sits under a hash or digest key, or is only hex digits."""
    if DIGEST_PATH.search(path):
        return True
    return HEX_STRING.fullmatch(text) is not None


def _rendered_texts(record):
    """The text the model saw for an attachment row: the `content` of each item of its `rendered` lists."""
    texts = []
    for key in RENDERED_KEYS:
        items = record.get(key)
        if not isinstance(items, list):
            continue
        for item in items:
            text = item.get("content") if isinstance(item, dict) else item
            if isinstance(text, str):
                texts.append(text)
    return texts


def _flags(record):
    if record is None:
        return ""
    flags = ""
    if record.get("isMeta"):
        flags += " [meta]"
    if record.get("isCompactSummary"):
        flags += " [compact-summary]"
    if record.get("isSidechain"):
        flags += " [sidechain]"
    message = record.get("message")
    if isinstance(message, dict) and isinstance(message.get("model"), str):
        flags += f" model={message['model']}"
    return flags


def _image_note(item):
    source = item.get("source")
    if not isinstance(source, dict):
        return "block, no source"
    if source.get("type") != "base64":
        return _json(source)
    data = source.get("data")
    return _base64_note(source.get("media_type"), data if isinstance(data, str) else "")
