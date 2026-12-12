"""escape_findings.py: the one reader of the escape findings JSON a /review findings= run hands to log_escape.py.

`load(path)` returns an EscapeFindings, or raises EscapeFindingsError naming the item index and the field. The shared
keys of each item go through review_core.validate_one_finding; this module adds user_reported (a bool) and the
optional stage, line_commit and comment_id.

usage: escape_findings.py check <file>   exits 0 when the file loads, else prints the reason and exits 2.
"""
import json
import pathlib
import re
import sys
from typing import NamedTuple

LIB_DIR = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(LIB_DIR), str(LIB_DIR.parent / "review")]
import iso_time
import review_core

BAD_INPUT_EXIT = 2
TOP_STRING_KEYS = ("stage", "line_commit", "branch", "seeded_at")
ITEM_STRING_KEYS = ("stage", "line_commit")
FIELD_IN_MESSAGE = re.compile(r"findings\[\d+\]\.(\w+)|key '(\w+)'")
UNNAMED_FIELD = "finding"


class EscapeFindingsError(Exception):
    """The findings file is not in the documented shape. `index` is None for a problem outside the items."""

    def __init__(self, index, field, reason):
        where = "file" if index is None else f"findings[{index}]"
        super().__init__(f"{where}.{field}: {reason}")
        self.index = index
        self.field = field
        self.reason = reason


class EscapeFindings(NamedTuple):
    stage: str | None
    branch: str | None
    line_commit: str | None
    seeded_at: str | None
    items: list


def field_of(message):
    """The field a validate_one_finding message names, or UNNAMED_FIELD."""
    match = FIELD_IN_MESSAGE.search(message)
    if match is None:
        return UNNAMED_FIELD

    return match.group(1) or match.group(2)


def read_payload(path):
    try:
        text = pathlib.Path(path).read_text(encoding="utf-8")
        payload = json.loads(text)
    except (OSError, ValueError) as error:
        raise EscapeFindingsError(None, "file", str(error)) from error

    if not isinstance(payload, dict) or not isinstance(payload.get("findings"), list):
        raise EscapeFindingsError(None, "findings", "expected an object with a findings list")

    return payload


def check_top_level(payload):
    for key in TOP_STRING_KEYS:
        if key in payload and not isinstance(payload[key], str):
            raise EscapeFindingsError(None, key, "must be a string")

    seeded_at = payload.get("seeded_at")
    if seeded_at is None:
        return

    try:
        iso_time.parse_zoned_iso_timestamp(seeded_at)
    except iso_time.IsoTimestampError as error:
        raise EscapeFindingsError(None, "seeded_at", str(error)) from error


def parse_item(index, raw):
    try:
        item = review_core.validate_one_finding(index, raw)
    except ValueError as error:
        raise EscapeFindingsError(index, field_of(str(error)), str(error)) from error

    if not isinstance(raw.get("user_reported"), bool):
        raise EscapeFindingsError(index, "user_reported", "must be true or false")

    item["user_reported"] = raw["user_reported"]
    for key in ITEM_STRING_KEYS:
        if key not in raw:
            continue
        if not isinstance(raw[key], str):
            raise EscapeFindingsError(index, key, "must be a string")
        item[key] = raw[key]

    for key in ("comment_id", "review_id"):
        if key in raw:
            item[key] = raw[key]
    return item


def load(path):
    """The EscapeFindings in the file at `path`; raises EscapeFindingsError."""
    payload = read_payload(path)
    check_top_level(payload)
    items = [parse_item(index, raw) for index, raw in enumerate(payload["findings"])]
    return EscapeFindings(payload.get("stage"), payload.get("branch"), payload.get("line_commit"),
                          payload.get("seeded_at"), items)


def main(argv):
    if len(argv) != 3 or argv[1] != "check":
        print("usage: escape_findings.py check <file>", file=sys.stderr)
        return BAD_INPUT_EXIT

    try:
        load(argv[2])
    except EscapeFindingsError as error:
        print(f"escape_findings: {argv[2]}: {error}", file=sys.stderr)
        return BAD_INPUT_EXIT

    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
