"""The change-note fields and sections shared by landing checks and the weekly toolkit brief."""

import json
import re
from typing import NamedTuple

RESULT_SECTION_PATTERN = re.compile(r"^## Result\s*\n(.*?)(?=^## |\Z)", re.MULTILINE | re.DOTALL)
CHANGE_SECTION_PATTERN = re.compile(r"^## Change\s*\n(.*?)(?=^## |\Z)", re.MULTILINE | re.DOTALL)


class ChangeNote(NamedTuple):
    meta: dict
    result: str
    change: str


EMPTY_NOTE = ChangeNote({}, "", "")


def parse_change_note(text):
    """Return a change note's frontmatter and the text of its Result and Change sections."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return EMPTY_NOTE
    meta = {}
    body_start = None
    for index in range(1, len(lines)):
        if lines[index].strip() == "---":
            body_start = index + 1
            break
        if ":" not in lines[index]:
            continue
        key, raw_value = lines[index].split(":", 1)
        try:
            meta[key.strip()] = json.loads(raw_value.strip())
        except ValueError:
            continue
    if body_start is None:
        return EMPTY_NOTE
    body = "\n".join(lines[body_start:])
    result_match = RESULT_SECTION_PATTERN.search(body)
    change_match = CHANGE_SECTION_PATTERN.search(body)
    return ChangeNote(
        meta,
        result_match.group(1).strip() if result_match else "",
        change_match.group(1).strip() if change_match else "",
    )
