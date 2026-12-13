"""transcript_lines.py: find and parse the lines of a transcript file by bytes. Knows nothing of tools or results.
Standard library only."""

import contextlib
import json
import mmap
import os
from collections import namedtuple

# `end` is the offset of the line's end (its newline, or the file's end); `record` is the line's JSON object.
FoundRecord = namedtuple("FoundRecord", ["end", "record"])


@contextlib.contextmanager
def mapped_file(file_name):
    """The read-only mmap of the file, or b"" for an empty file. An OSError passes through."""
    with open(file_name, "rb") as handle:
        if os.fstat(handle.fileno()).st_size == 0:
            yield b""
            return
        with mmap.mmap(handle.fileno(), 0, access=mmap.ACCESS_READ) as mapped:
            yield mapped


def field_needle(key, value):
    """The UTF-8 bytes of `"<key>":<json value>` as a compact transcript line spells a field."""
    value_text = json.dumps(value, ensure_ascii=False)
    return f'"{key}":{value_text}'.encode()


def line_start(mapped, hit):
    """The offset where the transcript line that holds offset `hit` starts."""
    return mapped.rfind(b"\n", 0, hit) + 1


def line_around(mapped, hit):
    """The bytes of the transcript line that holds offset `hit`."""
    start = line_start(mapped, hit)
    end = mapped.find(b"\n", hit)
    if end == -1:
        end = len(mapped)
    return mapped[start:end]


def parse_object(line):
    """The JSON object in `line`, or None when the line is torn, not UTF-8 or not an object."""
    try:
        record = json.loads(line)
    except ValueError:
        return None
    return record if isinstance(record, dict) else None


class TranscriptReadError(ValueError):
    """A transcript file that cannot be read or has a bad line; the message names the file and line."""


def strict_rows(file):
    """The (line number, row) pairs of one transcript. Rows split on "\\n" only: a row can hold U+2028. A last line
    with no newline that does not parse is a torn write and is left out; any other bad line raises
    TranscriptReadError."""
    try:
        data = file.read_bytes()
    except OSError as error:
        raise TranscriptReadError(f"{file}: cannot read ({error})") from None
    lines = data.split(b"\n")
    rows = []
    for number, line in enumerate(lines, start=1):
        if not line.strip():
            continue
        try:
            row = json.loads(line.decode("utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError) as error:
            if number == len(lines):
                continue
            raise TranscriptReadError(
                f"{file}:{number}: not JSON ({error}); expected one JSON object per line"
            ) from None
        if not isinstance(row, dict):
            raise TranscriptReadError(f"{file}:{number}: expected one JSON object per line")
        rows.append((number, row))
    return rows


def records_backward(mapped, needle, start=0, also=b""):
    """A FoundRecord for each line at or after offset `start` that holds `needle` and `also`, last line first and
    once per line. A line that is not a JSON object is skipped; `also` is tested before the parse."""
    position = len(mapped)
    while True:
        hit = mapped.rfind(needle, start, position)
        if hit == -1:
            return
        position = line_start(mapped, hit)
        line = line_around(mapped, hit)
        if also not in line:
            continue
        record = parse_object(line)
        if record is None:
            continue
        yield FoundRecord(position + len(line), record)


def records_forward(mapped, needle, start=0):
    """A FoundRecord for each line at or after offset `start` that holds `needle`, first line first and once per
    line. A line that is not a JSON object is skipped."""
    position = start
    while True:
        hit = mapped.find(needle, position)
        if hit == -1:
            return
        start_of_line = line_start(mapped, hit)
        line = line_around(mapped, hit)
        position = start_of_line + len(line)
        record = parse_object(line)
        if record is None:
            continue
        yield FoundRecord(position, record)
