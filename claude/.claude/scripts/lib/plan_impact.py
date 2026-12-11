#!/usr/bin/env python3
"""plan_impact.py: the one reader of a PLAN-IMPACT block. Standard library only.
Owner of the keys, the fixed form and the record. Import it; never read a block with another regex.

    python3 plan_impact.py check <file>

Exit 0 prints the PLAN-IMPACT-RECORDS line of the file's text, exit 1 prints why the text is not the fixed form,
exit 2 is a usage error or an unreadable file.
"""

import json
import re
import sys
from typing import NamedTuple

HEADER = "PLAN-IMPACT:"
YES_LINE = "PLAN-IMPACT: yes"
NONE_LINE = "PLAN-IMPACT: none"
RECORDS_LABEL = "PLAN-IMPACT-RECORDS:"
REQUIRED_KEYS = ("assumed", "found", "changes", "acceptance_criteria", "cause")
OPTIONAL_KEYS = ("kind",)
KEYS = REQUIRED_KEYS + OPTIONAL_KEYS
PLAN_CAUSE = "plan"
TOOLKIT_CAUSE = "toolkit"
CAUSES = (PLAN_CAUSE, TOOLKIT_CAUSE)
REWORD_KIND = "reword"
CUT_KIND = "cut"
NARROW_KIND = "narrow"
KINDS = (REWORD_KIND, CUT_KIND, NARROW_KIND)
NO_CRITERIA = "none"

FIXED_FORM = """PLAN-IMPACT:
  assumed: <what the plan or design says>
  found: <what the code does, with file:line>
  changes: <what in the plan this invalidates, and the options>
  acceptance_criteria: <none, or the criteria this changes>
  cause: <plan or toolkit>
  kind: <reword, cut or narrow; leave the line out when none fits>"""
FIXED_FORM_RULE = ("The header alone on its line with no bold, backticks, list dash or heading mark; each key on one "
                   "line, indented two spaces; one block per impact. With no plan impact, write the line "
                   "`PLAN-IMPACT: none`.")

MARKED_LINE = re.compile(r"^[ \t>#*`_-]*PLAN[-_ ]IMPACT(?![-_][A-Z])\b")
BODY_LINE = re.compile(r"^  (?! )([a-z_]+): (\S.*?)\s*$")
TEXT_KEYS = ("assumed", "found", "changes", "acceptance_criteria")
LINE_SNIPPET_CHARS = 100


class PlanImpactFormatError(ValueError):
    """Text or an object that is not the fixed form."""


class PlanImpact(NamedTuple):
    assumed: str
    found: str
    changes: str
    acceptance_criteria: str
    cause: str
    kind: str | None

    def changes_criteria(self):
        return self.acceptance_criteria != NO_CRITERIA


JSON_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": list(REQUIRED_KEYS),
    "description": (f"A plan impact: {', '.join(TEXT_KEYS)} each one non-blank line; cause {' or '.join(CAUSES)}; "
                    f"optional kind {', '.join(KINDS)}; acceptance_criteria is `{NO_CRITERIA}` when none changes."),
    "properties": {
        **{key: {"type": "string", "pattern": "^\\S[^\\n]*$"} for key in TEXT_KEYS},
        "cause": {"enum": list(CAUSES)},
        "kind": {"enum": list(KINDS)},
    },
}


def _line_error(number, line, problem):
    return PlanImpactFormatError(f"line {number}: `{line[:LINE_SNIPPET_CHARS]}`: {problem}")


def _check_text_value(key, value):
    if not isinstance(value, str):
        raise PlanImpactFormatError(f"{key}: must be a string")
    if "\n" in value or "\r" in value:
        raise PlanImpactFormatError(f"{key}: must be one line")
    if not value.strip() or value[0].isspace():
        raise PlanImpactFormatError(f"{key}: must start with text")
    return value


def _check_criteria(value):
    spelled_none = value.strip().rstrip(".").lower() == NO_CRITERIA
    if spelled_none and value != NO_CRITERIA:
        raise PlanImpactFormatError(f"acceptance_criteria: write exactly `{NO_CRITERIA}` when no criterion changes")


def record_from_fields(fields):
    """The PlanImpact of a dict of the fixed form's keys. A `kind` of None counts as absent."""
    if not isinstance(fields, dict):
        raise PlanImpactFormatError(f"plan_impact: expected an object with the fixed form's keys, got {fields!r}")
    unknown = [key for key in fields if key not in KEYS]
    if unknown:
        raise PlanImpactFormatError(f"{unknown[0]}: not a key of the fixed form")
    for key in REQUIRED_KEYS:
        if key not in fields:
            raise PlanImpactFormatError(f"{key}: missing")

    for key in TEXT_KEYS:
        _check_text_value(key, fields[key])
    _check_criteria(fields["acceptance_criteria"])
    cause = fields["cause"]
    if cause not in CAUSES:
        raise PlanImpactFormatError(f"cause: must be {' or '.join(CAUSES)}")
    kind = fields.get("kind")
    if kind is not None and kind not in KINDS:
        raise PlanImpactFormatError(f"kind: must be {' or '.join(KINDS)}, or left out")
    return PlanImpact(fields["assumed"], fields["found"], fields["changes"], fields["acceptance_criteria"], cause, kind)


def record_fields(record):
    """The dict of a record, in KEYS order, `kind` None kept."""
    return {key: getattr(record, key) for key in KEYS}


def records_line(records):
    """The one line that carries records to the next step."""
    return RECORDS_LABEL + " " + json.dumps([record_fields(record) for record in records], ensure_ascii=False)


def _body_end(lines, start):
    """The index of the first line after the block body that begins at `start`."""
    end = start
    while end < len(lines):
        line = lines[end]
        if not line.strip() or not line[0].isspace():
            break
        end += 1
    return end


def _block_record(lines, header_index):
    """(the PlanImpact of the block whose header is at `header_index`, the index after its body)."""
    body_start = header_index + 1
    body_end = _body_end(lines, body_start)
    if body_end == body_start:
        raise _line_error(header_index + 1, lines[header_index], "the header has no key lines under it")

    fields = {}
    for index in range(body_start, body_end):
        line = lines[index]
        match = BODY_LINE.match(line)
        if not match:
            raise _line_error(index + 1, line, "not a key line: two spaces, the key, a colon, a space, then the text")
        key, value = match.groups()
        if key not in KEYS:
            raise _line_error(index + 1, line, f"`{key}` is not a key of the fixed form")
        if key in fields:
            raise _line_error(index + 1, line, f"`{key}` is repeated")
        fields[key] = value
    return record_from_fields(fields), body_end


def read(text):
    """The PlanImpact records of a report's text, in text order. Raises PlanImpactFormatError for any other shape."""
    lines = text.splitlines()
    records = []
    has_yes = False
    has_none = False
    index = 0
    while index < len(lines):
        line = lines[index]
        if line == HEADER:
            record, index = _block_record(lines, index)
            records.append(record)
            continue
        if line == YES_LINE:
            has_yes = True
        elif line == NONE_LINE:
            has_none = True
        elif MARKED_LINE.match(line):
            raise _line_error(index + 1, line, "not the fixed form")
        index += 1

    if has_yes and has_none:
        raise PlanImpactFormatError(f"the text holds both `{YES_LINE}` and `{NONE_LINE}`")
    if has_yes and not records:
        raise PlanImpactFormatError(f"`{YES_LINE}` with no `{HEADER}` block")
    if has_none and records:
        raise PlanImpactFormatError(f"`{NONE_LINE}` with a `{HEADER}` block")
    return records


def main(argv):
    if len(argv) != 3 or argv[1] != "check":
        print(f"usage: {argv[0]} check <file>", file=sys.stderr)
        return 2
    try:
        with open(argv[2], encoding="utf-8") as report_file:
            text = report_file.read()
    except (OSError, UnicodeDecodeError) as error:
        print(f"plan_impact: cannot read {argv[2]}: {error}", file=sys.stderr)
        return 2
    try:
        records = read(text)
    except PlanImpactFormatError as error:
        print(error)
        print(FIXED_FORM)
        print(FIXED_FORM_RULE)
        return 1
    print(records_line(records))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
