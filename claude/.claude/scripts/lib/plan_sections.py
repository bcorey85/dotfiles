"""Plan section parsing, phase spans, and manual verification helpers for lib/plan_format.py."""

"""plan_format.py: the one reader of a plan's phase sections, its Phase Status list and its `#### Manual Verification`
sections.

Installed in scripts/lib beside script_utils.py. A plan file is text a person or a model wrote, so the
reader stops on any line it does not know and names the file and the line.

Section grammar, from every real plan under ~/dev/*/docs/{plans,eng-specs}:
  heading   `### Manual Verification` or `#### Manual Verification`, optionally followed by a qualifier such as
            `(human-only, Brandon):`. The same words at any other heading level are an error.
  item      a list entry at column 0: `- [ ] text`, `- [x] text` (the template form), `- text`, `* text`, `1. text`.
            Indented lines below it (sub-bullets, wrapped text, numbered steps) belong to it.
  marker    a line that opens with `N/A` (bare or as a plain bullet): the phase has no manual items.
  prose     a line at column 0 that is not a list entry (an intro such as "In a temp root:", "Expected: ...").
  end       the next heading of the section's own level or a higher one, a `---` rule, or the end of the file.
Anything else fails: a fenced block, a table, a quote, an HTML comment, an indented line with no item above it, or a
list item under a deeper sub-heading inside the section (it would be read as a manual item).
A phase stays open across its Success Criteria, Automated Verification and Manual Verification headings, whatever
their level.

Phase Status grammar: `- [ ] Phase <id>: <title>` is open, `- [x] ...` is done, and `- [-] ...` is moved to another
ticket. A moved line says `moved to <KEY>` (a ticket key such as LED-16), and the plan's `## Plan Deviations` section
holds a line that names the phase (`Phase <id>` or `P<id>`) and the ticket key. The reader checks that the line exists,
never who signed it. A moved phase is neither done nor open, and it needs no `## Phase <id>` section: a move may take
the section to the new ticket.
"""
import re

import script_utils

# A `path/to/file.ext` or a repo-root `file.ext` in backticks, with an optional :line or :start-end suffix inside the
# ticks. Prose holds many bare names that name no file (`os.path`, `row.ts`), so most readers take a bare name only from
# a `**File**:` entry or when the repo holds it (named_paths). The one reader that takes every backticked name is
# expected_red.section_paths (own-path exclusion).
PATH_IN_BACKTICKS = re.compile(
    rf"`([{script_utils.PATH_CHARS}]+(?:/[{script_utils.PATH_CHARS}\[\]()]+)*\.\w+)(?::\d+(?:-\d+)?)?`")
FILE_ENTRY = re.compile(r"^\s*(?:[-*]\s+)?\*\*Files?\*\*:?")
TOP_LEVEL_BULLET = re.compile(r"^[-*]\s+")
PHASE_ID = r"(?=[A-Za-z0-9.-]*\d)[A-Za-z0-9]+(?:[.-][A-Za-z0-9]+)*"
# "same as Phase N" in a phase's text: the phase reuses that phase's steps.
SAME_AS_PHASE = re.compile(rf"\bsame as (?:the )?Phase ({PHASE_ID})", re.IGNORECASE)
PHASE_HEADING = re.compile(rf"^(#{{2,4}})\s+Phase\s+({PHASE_ID})(?![A-Za-z0-9])")
MANUAL_HEADING = re.compile(r"^(#{1,6})\s+manual verification\b(.*)$", re.I)
SUCCESS_GROUP_HEADING = re.compile(r"^#{1,6}\s+(?:success criteria|automated verification|manual verification)\b", re.I)
LIST_ENTRY = re.compile(r"^(?:[-*]|\d+[.)])\s+(?:\[([ xX])\]\s+)?(.*)$")
NOT_APPLICABLE = re.compile(r"^(?:[-*]\s+)?N/A\b", re.I)
FOREIGN_START = ("|", ">", "<")
SECTION_LEVELS = (3, 4)
MID_EDIT_KINDS = {"duplicate-id", "missing-section", "section-without-status"}
HUMAN_ONLY_MARK = "human-only"
AGENT_VERIFIED_MARK = "agent-verified"


PHASE_STATUS_LINE = re.compile(rf"^[-*]\s+\[( |x|X|-)\]\s+Phase\s+({PHASE_ID})\s*[:.—–-]\s*(.*)$")
MOVED_MARK = "-"
TICKET_KEY = r"[A-Z][A-Z0-9]+-\d+"
MOVED_TARGET = re.compile(rf"(?i:moved to)\s+({TICKET_KEY})(?![A-Za-z0-9])")
DEVIATIONS_HEADING = "Plan Deviations"
SESSION_RULING_OWNER = "the session, not the user"
# A reviewer ask that says the fix would change the approved plan. An ask may open with its file:line and its
# bracketed tags, in either order, and the prefix itself may be wrapped in backticks or bold (`PLAN-IMPACT:`,
# `**PLAN-IMPACT:**`). `PLAN-IMPACT: none`, or a bare `no` ended by punctuation or the line, says the
# plan holds, so it is no plan change; `PLAN-IMPACT: no index on ...` still is one.
LINE_RANGE = r"\d+(?:[-\N{EN DASH}]\d+)?(?:,\d+(?:[-\N{EN DASH}]\d+)?)*"
PLAN_CHANGE_MARK = re.compile(
    rf"(?:(?:`?{script_utils.PATH_TEXT}:{LINE_RANGE}`?|\[[\w-]+\])[\s—\N{{EN DASH}}:-]*)*[`*_]*plan[-_ ]?impact"
    r"(?![*`_]*:[ \t*`_]*(?:none\b|no(?:[.;,)*`_]|[ \t]*$)))", re.I | re.M)
PLAN_IMPACT_BLOCK_HEADER = "PLAN-IMPACT:\n"
# `none` with its closing marks and separators, then except/but/beyond and the rest of the line: the answer
# says none and then names a change.
NONE_WITH_EXCEPTION = r"none\b[`*_]*[ \t,.:;\N{EM DASH}\N{EN DASH}-]*(?:except|but|beyond)\b[^\n]*"
# A bare `none`; the branch before it takes a `none` that an except/but/beyond follows.
NONE_ANSWER = r"none\b"
# Any other answer: the criteria the change would alter, stopping before a `kind:` clause, a `;` or the line end.
OTHER_ANSWER = r"(?:(?!\bkind[*`_]*:)[^;\n])*"
# A PLAN-IMPACT's `acceptance_criteria:` line.
AC_CHANGE_LINE = re.compile(
    rf"acceptance[_ ]criteria[*`_]*:[ \t*`_]*({NONE_WITH_EXCEPTION}|{NONE_ANSWER}|{OTHER_ANSWER})", re.I)
PLAN_IMPACT_OPENING = re.compile(r"plan[-_ ]?impact(?![*`_]*:[ \t*`_]*yes\b)", re.I)

# The `cause: plan` line of a PLAN-IMPACT block: the marks a line opens with, the field name, then its value.
PLAN_IMPACT_CAUSE = re.compile(r"^[ \t>*`_-]*cause[*`_]*:[ \t*`_]*(.*?)[ \t*`_]*$", re.I | re.M)
# plan: the plan and the code disagree. toolkit: a toolkit gate or script is at fault and nothing in the plan is wrong.
PLAN_CAUSE = "plan"
TOOLKIT_CAUSE = "toolkit"
PLAN_IMPACT_CAUSES = (PLAN_CAUSE, TOOLKIT_CAUSE)
# A packet's cause for a block that names none where one is required; never a cause a block can write.
NO_CAUSE_LINE = "no-cause-line"
BELOW_CRITERIA_RULING = ("No acceptance criterion changes, so the code wins: the plan follows the code. Adopted by "
                         "rule; no one was asked.")
PLAN_IMPACT_HEADER_WORD = re.compile(r"[*`_]*plan[-_ ]?impact[*`_]*[ \t]*:", re.I)
# The `acceptance_criteria:` clause, with the marks and separators before it so removing it leaves no stray dash,
# and after it the closing marks, a trailing `(...)` parenthetical, a trailing period and a `kind: <word>` clause.
AC_CHANGE_CLAUSE = re.compile(
    r"[\s;,—\N{EN DASH}-]*[*`_]*" + AC_CHANGE_LINE.pattern
    + r"[`*_]*(?:[ \t]*\([^)\n]*\))?[ \t]*\.?(?:[\s;,—\N{EN DASH}-]*[`*_]*kind[*`_]*:[ \t*`_]*\w+[`*_]*)?", re.I)
DEVIATION_RULING_PREFIX = "  The ruling: "
STATUS_ITEM_START = re.compile(r"^[-*]\s+\[")
RISK_MARK = re.compile(r"\(risk:\s*(low|high)\)", re.I)
GATE_CLAUSE = re.compile(r"—\s*gate:", re.IGNORECASE)


class PlanFormatError(Exception):
    """A line the grammar does not parse. The message starts with `name:line:`."""


class NoCriteriaHeadingError(PlanFormatError):
    """A ticket with no `## Acceptance*`, `## Requirements*` or `## Done when` heading."""


def _duplicate_phase_failure(section_id, first_line, index):
    """The `duplicate-id` failure for a second section of one phase id."""
    return {"line": index + 1, "kind": "duplicate-id", "detail": f"Phase {section_id} has two "
            f"sections, on line {first_line + 1} and line {index + 1}. Give "
            "each phase its own id."}


def _open_phase_section(lines, index, level, phase_heading):
    """A new phase section that starts at this heading and runs to the end of the plan until a later heading ends it."""
    title = lines[index][phase_heading.end():].lstrip(" :.—–-")
    return {"start": index, "level": level, "title": title, "end": len(lines)}


def _section_open_at_heading(current, level, line, index):
    """The open section after this heading: `current` with its end set at `index` and None when the heading ends it,
    else `current` unchanged."""
    if current is None or level > current["level"] or SUCCESS_GROUP_HEADING.match(line):
        return current
    current["end"] = index
    return None


def phase_spans(lines):
    """Every `Phase <id>` section of the plan in file order, as (id, {"start", "level", "title", "end"}) with 0-based
    line indexes, `end` exclusive, and the failures for ids that have two sections.

    A section runs to the next heading of its own level or a higher one, or to the next section. Its Success Criteria,
    Automated Verification and Manual Verification headings do not end it, whatever their level. A heading of an id
    that already has a section, deeper than the section it sits in (a `#### Phase <id> record` under `## Phase <id>`),
    is a note inside that section, not a second section. A second section of one id is a failure and is still
    returned."""
    fenced = script_utils.fenced_line_indexes(lines)
    spans = []
    failures = []
    first_lines = {}
    current = None

    for index, line in enumerate(lines):
        if index in fenced:
            continue
        heading = script_utils.MARKDOWN_HEADING.match(line)
        if not heading:
            continue

        level = len(heading.group(1))
        current = _section_open_at_heading(current, level, line, index)
        phase_heading = PHASE_HEADING.match(line)
        if not phase_heading:
            continue

        section_id = phase_heading.group(2)
        if current is not None and level > current["level"] and section_id in first_lines:
            continue
        if current is not None:
            current["end"] = index
        current = _open_phase_section(lines, index, level, phase_heading)
        spans.append((section_id, current))
        if section_id not in first_lines:
            first_lines[section_id] = index
            continue
        failures.append(_duplicate_phase_failure(section_id, first_lines[section_id], index))
    return spans, failures


def phase_section(lines, phase_id):
    """The first section of the phase with this exact id as {"start", "level", "title", "end"}, or None."""
    spans, _ = phase_spans(lines)
    return next((section for section_id, section in spans if section_id == phase_id), None)


def named_paths(text, repo_dir):
    """The file paths the text names in backticks, in order, once each: every path with a folder, and every bare
    `name.ext` that is a file at the root of repo_dir (a pathlib.Path)."""
    paths = []
    for match in PATH_IN_BACKTICKS.finditer(text):
        path = match.group(1)
        if path in paths:
            continue
        if "/" not in path and not (repo_dir / path).is_file():
            continue
        paths.append(path)
    return paths


def file_entry_paths(plan_lines, section):
    """The paths a section's Changes Required entries name: every backticked path on a `**File**:` or `**Files**:`
    line, and the first one of each top-level bullet in the list under a `**Files**:` line that names none. A
    repo-root `name.ext` counts: the entry names it as a file."""
    if section is None:
        return set()

    fenced = script_utils.fenced_line_indexes(plan_lines)
    paths = set()
    in_list = False
    for index in range(section["start"], section["end"]):
        line = plan_lines[index]
        if index in fenced:
            in_list = False
            continue

        in_list = _collect_entry_paths(line, in_list, paths)
    return paths


def _collect_entry_paths(line, in_list, paths):
    """Add the paths this line names to `paths`, and return whether the next line is still in a `**Files**:` list."""
    line_paths = [match.group(1) for match in PATH_IN_BACKTICKS.finditer(line)]
    if FILE_ENTRY.match(line):
        paths.update(line_paths)
        return not line_paths
    if not in_list:
        return False
    if TOP_LEVEL_BULLET.match(line):
        paths.update(line_paths[:1])
        return True
    ends_list = line.strip() and not line[:1].isspace()
    return not ends_list


def required_structure(plan_lines):
    """What the plan requires a refactor to keep: {"files": every path its phases' Changes Required entries name,
    sorted, "deviations": the non-blank lines of its `## Plan Deviations` section, in file order}."""
    spans, _ = phase_spans(plan_lines)
    files = set()
    for _, section in spans:
        files |= file_entry_paths(plan_lines, section)
    deviation_indexes = script_utils.heading_section_indexes(plan_lines, DEVIATIONS_HEADING)
    deviations = [plan_lines[index] for index in deviation_indexes if plan_lines[index].strip()]
    return {"files": sorted(files), "deviations": deviations}


def phase_status_entries(lines, closing_skill):
    """The `- [ ] Phase <id>: <title>` lines under the `Phase Status` heading, in file order, and the failures for a
    list line that does not parse or an id listed twice. `closing_skill(title)` names the skill a closing phase runs,
    or None. Each entry is {"line", "done", "number", "title", "risk", "closing", "gate"}; "gate" is True when the
    title has a `— gate:` clause. "moved" is True for a `[-]` line
    and "movedTo" is the ticket key its `moved to <KEY>` names, or None; a moved phase is not "done". "open" is True
    for a phase that is neither done nor moved: the phases a run can still start. A `[-]` line with no
    `moved to <KEY>` is a failure and still returns its entry."""
    fenced = script_utils.fenced_line_indexes(lines)
    entries = []
    failures = []
    first_lines = {}
    in_status = False

    for index, line in enumerate(lines):
        if index in fenced:
            continue
        heading = script_utils.MARKDOWN_HEADING.match(line)
        if heading:
            in_status = heading.group(2).strip() == "Phase Status"
            continue
        if not in_status or not STATUS_ITEM_START.match(line):
            continue

        match = PHASE_STATUS_LINE.match(line)
        if not match:
            failures.append({"line": index + 1, "kind": "unparsed-line", "detail": f"{line.strip()!r}. Rewrite it as "
                             "`- [ ] Phase <id>: <title>`, or move it out of the section."})
            continue

        number = match.group(2)
        if number in first_lines:
            failures.append(_duplicate_status_failure(number, first_lines[number], index))
            continue
        first_lines[number] = index
        entry = _phase_status_entry(index, match, closing_skill)
        entries.append(entry)
        if entry["moved"] and entry["movedTo"] is None:
            failures.append(_moved_without_target_failure(index, number))
    return entries, failures


def _duplicate_status_failure(number, first_line, index):
    """The `duplicate-id` failure for a phase id listed twice in Phase Status."""
    return {"line": index + 1, "kind": "duplicate-id", "detail": f"Phase {number} twice, on line "
            f"{first_line + 1} and line {index + 1}. Give each phase its own id."}


def _moved_without_target_failure(index, number):
    """The `moved-without-target` failure for a `[-]` line that names no ticket key."""
    return {"line": index + 1, "kind": "moved-without-target", "detail": f"Phase {number} is marked "
            "`[-]` (moved to another ticket) but the line does not say `moved to <KEY>`. Add the "
            "ticket key, for example `moved to LED-16`."}


def _phase_status_entry(index, match, closing_skill):
    """The entry dict for one parsed Phase Status line."""
    title = match.group(3)
    risk = RISK_MARK.search(title)
    is_moved = match.group(1) == MOVED_MARK
    target = MOVED_TARGET.search(title) if is_moved else None
    is_done = match.group(1) in ("x", "X")
    return {"line": index, "done": is_done, "moved": is_moved, "open": not is_done and not is_moved,
            "movedTo": target.group(1) if target else None, "number": match.group(2), "title": title,
            "risk": risk.group(1).lower() if risk else "high", "closing": closing_skill(title),
            "gate": bool(GATE_CLAUSE.search(title))}


def deviation_records_move(lines, number, ticket_key):
    """True when one line of the plan's `## Plan Deviations` section names the phase and names the ticket key it moved
    to. The phase is named `Phase <id>` or `P<id>`, not followed by more of an id; an id that already starts with `P` is
    also named by itself (`P4`, `Phase P4`). The key must stand alone (`LED-16`, not `LED-160`). A line that names only
    the phase, such as a tick entry, does not count. The check only finds the words; it never judges who signed."""
    deviation_lines = [lines[index] for index in script_utils.heading_section_indexes(lines, DEVIATIONS_HEADING)]
    escaped = re.escape(number)
    bare_name = escaped if number.startswith("P") else "P" + escaped
    phase_name = re.compile(rf"(?<![A-Za-z0-9])(?:Phase\s+{escaped}|{bare_name})(?![A-Za-z0-9]|[.-][A-Za-z0-9])")
    key_name = re.compile(rf"(?<![A-Za-z0-9]){re.escape(ticket_key)}(?![A-Za-z0-9])")
    return any(phase_name.search(line) and key_name.search(line) for line in deviation_lines)


def moved_deviation_failure(lines, entry):
    """The `moved-without-deviation` failure for a moved entry whose ticket key no Plan Deviations line records with
    the phase's name, or None. A moved entry with no key has its own failure and gives None here."""
    if not entry["moved"] or entry["movedTo"] is None:
        return None
    if deviation_records_move(lines, entry["number"], entry["movedTo"]):
        return None
    return {"line": entry["line"] + 1, "kind": "moved-without-deviation", "detail": f"Phase {entry['number']} is "
            f"marked moved, but '## {DEVIATIONS_HEADING}' has no line that names it and {entry['movedTo']}. Record "
            f"the sign-off for the move in {DEVIATIONS_HEADING} (who and when), and name Phase "
            f"{entry['number']} and {entry['movedTo']} in the same line."}


def parse_plan(lines, closing_skill=lambda title: None):
    """The plan's Phase Status entries and phase sections, with every failure sorted by line: {"entries", "sections"
    (id to the first section of that id), "failures"}. A Phase Status entry with no section is a failure, closing
    phases included, unless it is a moved phase; a section with no Phase Status entry is a failure when the plan lists
    any phase."""
    entries, failures = phase_status_entries(lines, closing_skill)
    spans, section_failures = phase_spans(lines)
    failures += section_failures

    sections = {}
    for section_id, section in spans:
        sections.setdefault(section_id, section)

    for entry in entries:
        deviation_failure = moved_deviation_failure(lines, entry)
        if deviation_failure:
            failures.append(deviation_failure)

        if entry["number"] not in sections and not entry["moved"]:
            failures.append({"line": entry["line"] + 1, "kind": "missing-section", "detail": f"Phase "
                             f"{entry['number']} is in Phase Status but the plan has no '## Phase {entry['number']}' "
                             "section."})

    status_ids = {entry["number"] for entry in entries}
    for number, section in sections.items():
        if entries and number not in status_ids:
            failures.append({"line": section["start"] + 1, "kind": "section-without-status", "detail": f"Phase "
                             f"{number} has a section but no Phase Status entry. Add `- [ ] Phase {number}: "
                             f"{section['title']}` to the Phase Status list."})

    failures.sort(key=lambda failure: failure["line"])
    return {"entries": entries, "sections": sections, "failures": failures}


def moved_phases(text, name="plan"):
    """The Phase Status entries marked `[-]` (moved to another ticket) in this plan text, in file order. A plan with no
    Phase Status gives []. A moved line with no `moved to <KEY>`, or with no Plan Deviations line that records the move,
    raises PlanFormatError that starts with `name:line:`, the same check parse_plan makes. Other lines the Phase Status
    grammar rejects are left to parse_plan, which names them."""
    lines = text.splitlines()
    entries, entry_failures = phase_status_entries(lines, lambda title: None)
    moved = [entry for entry in entries if entry["moved"]]
    failures = [failure for failure in entry_failures if failure["kind"] == "moved-without-target"]
    deviation_failures = [moved_deviation_failure(lines, entry) for entry in moved]
    failures += [failure for failure in deviation_failures if failure]
    if failures:
        first = min(failures, key=lambda failure: failure["line"])
        raise PlanFormatError(f"{name}:{first['line']}: {first['detail']}")
    return moved


def phase_at(spans, index):
    """The id of the phase section that holds this 0-based line index, or None."""
    return next((section_id for section_id, section in spans if section["start"] <= index < section["end"]), None)


def manual_level_after(manual_level, line, level):
    """The level of the open Manual Verification heading after this heading line, or None when none is open: a
    heading of that level or a higher one closes it, a deeper one stays inside it."""
    if MANUAL_HEADING.match(line):
        return level if manual_level is None else min(manual_level, level)
    if manual_level is not None and level > manual_level:
        return manual_level
    return None


def manual_heading_step(scan, line, level, name, number):
    """Moves the Manual Verification scan over one heading line: it opens, deepens or closes the section."""
    scan["last"] = None
    manual = MANUAL_HEADING.match(line)
    if manual and level not in SECTION_LEVELS:
        raise PlanFormatError(f"{name}:{number}: a Manual Verification heading must be level 3 or level "
                              f"4 (`### Manual Verification` or `#### Manual Verification`): "
                              f"{line.strip()[:80]}")
    open_level = scan["section_level"] if scan["in_section"] else None
    new_level = manual_level_after(open_level, line, level)
    scan["in_section"] = new_level is not None
    if new_level is not None:
        scan["section_level"] = new_level
    if manual:
        scan["qualifier"] = manual.group(2)
        scan["deeper_heading"] = None
    elif new_level is not None:
        scan["deeper_heading"] = line.strip()[:80]


def manual_line_step(scan, line, is_fenced, name, position):
    """Moves the Manual Verification scan over one non-heading line inside the section. `position` is the 1-based
    line number and the phase id of the line."""
    number, phase = position
    if is_fenced:
        raise PlanFormatError(f"{name}:{number}: a fenced block inside Manual Verification; write each step "
                              f"as a list item: {line.strip()[:80]}")
    if not line.strip():
        return

    if line[0] in " \t":
        if scan["last"] is None:
            raise PlanFormatError(f"{name}:{number}: indented line with no list item above it in Manual "
                                  f"Verification: {line.strip()[:80]}")
        scan["last"]["text"] += " " + line.strip()
        return

    entry = LIST_ENTRY.match(line)
    if entry and scan["deeper_heading"]:
        raise PlanFormatError(
            f"{name}:{number}: a list item under the sub-heading `{scan['deeper_heading']}` inside Manual "
            f"Verification; if that heading starts a new section, give it the Manual Verification "
            f"heading's level or a higher one, otherwise move the item above it: "
            f"{line.strip()[:80]}"
        )
    if entry and (entry.group(1) is not None or not NOT_APPLICABLE.match(line)):
        scan["last"] = {"phase": phase, "text": entry.group(2).strip(),
                        "checked": (entry.group(1) or "").lower() == "x", "line": number,
                        "heading": scan["qualifier"]}
        scan["items"].append(scan["last"])
        return

    scan["last"] = None
    if line.startswith(FOREIGN_START):
        raise PlanFormatError(f"{name}:{number}: line shape not allowed in Manual Verification (table, quote or "
                              f"HTML): {line.strip()[:80]}")


def manual_verification(text, name="plan"):
    """Every item of every Manual Verification section, in file order.

    Each item is {"phase": the id of the `## Phase <id>` heading above it or None, "text": the item with its indented
    lines folded in, "checked": True for `[x]`, "line": the 1-based line of the item, "heading": the qualifier text
    after the section's heading words, "humanOnly": True only when the heading qualifier or the item text says
    "human-only" (any case); an unmarked item is run by an agent, as the plan template tells the writer to mark the
    items only a person can judge, "verified": True for a checked item, or an item that is not human-only and says
    "agent-verified" (any case); any other agent-run item has not been run yet}. Items are folded in whole: "text"
    includes the wrapped lines, so the mark counts wherever it sits in the item. Raises PlanFormatError for a line the
    grammar does not parse."""
    lines = text.splitlines()
    fenced = script_utils.fenced_line_indexes(lines)
    spans, _ = phase_spans(lines)
    scan = {"items": [], "in_section": False, "section_level": 0, "deeper_heading": None, "qualifier": "",
            "last": None}

    for index, line in enumerate(lines):
        number = index + 1
        is_fenced = index in fenced
        heading = None if is_fenced else script_utils.MARKDOWN_HEADING.match(line)

        if not is_fenced and line.strip() == "---":
            scan["in_section"] = False
            scan["last"] = None
        if heading:
            heading_marks = heading.group(1)
            manual_heading_step(scan, line, len(heading_marks), name, number)
            continue
        if scan["in_section"]:
            phase_id = phase_at(spans, index)
            manual_line_step(scan, line, is_fenced, name, (number, phase_id))

    items = scan["items"]
    for item in items:
        item["humanOnly"] = HUMAN_ONLY_MARK in item["heading"].lower() or HUMAN_ONLY_MARK in item["text"].lower()
        item["verified"] = item["checked"] or (not item["humanOnly"] and AGENT_VERIFIED_MARK in item["text"].lower())
    return items


AUTOMATED_HEADING = "#### Automated Verification"
AUTOMATED_HEADING_LINE = re.compile(r"^#{1,6}\s+Automated Verification\b")
# A level 2 or 3 heading that opens an acceptance-criteria section, in any wording that starts with "Acceptance".
ACCEPTANCE_HEADING = re.compile(r"^#{2,3}\s+acceptance\b", re.IGNORECASE)
AUTOMATED_ITEM = re.compile(r"^- \[[ x]\]")
# A top-level list item of any marker: "- x", "* x", "+ x", "1. x", "1) x".
TOP_LEVEL_LIST_ITEM = re.compile(r"^(?:[-*+]|\d+[.)])\s")
AUTOMATED_ITEM_BOX = re.compile(r"^- \[[ x]\]\s*")
SPEC_FILE_NAME = "spec.md"
QUESTIONS_FILE_NAME = "01-questions.md"
RESEARCH_FILE_NAME = "02-research.md"
PLANS_DIR = "docs/plans/"
PLAN_FILES_GLOB = f"{PLANS_DIR}*/{SPEC_FILE_NAME}"
GATE_ENV_HINT = "(Put these variables before every test, check or build command you run.)"

# An Automated Verification item that says there is nothing to run: "- [ ] N/A — docs only", "- [ ] none".
# A bold label may come first when the word after it is N/A: "- [ ] **Test-verified**: N/A on the machines."
NO_AUTOMATED_CHECK = re.compile(r"^- \[[ x]\]\s*(?:[*_`]*\s*(?:n/a|none)\b|\*\*[^*]+\*\*:?\s*n/a\b)", re.IGNORECASE)

# An Automated Verification item that the code step never runs because the plan says another place does:
# "- [ ] **CI-verified**: the pipeline runs it", "- [ ] Human-only: look at the page", "- [ ] **Agent-run**: time the
# import on the real data" (the session or the branch check runs it and records its output). A bold label may come
# first.
DEFERRED_VERIFICATION = re.compile(
    r"^- \[[ x]\]\s*(?:\*\*[^*]+\*\*:?\s*)?[*_`]*\s*(?P<tag>ci-verified|human-only|agent-run)\b", re.IGNORECASE)
AGENT_RUN_TAG = "agent-run"
DEFERRED_TAG_NAMES = {"ci-verified": "CI-verified", "human-only": "human-only", AGENT_RUN_TAG: AGENT_RUN_TAG}


def automated_verification_rows(lines, name="plan", first_line=1, strict=False, phase=None):
    """(index, line) for each item under an Automated Verification heading, in file order. A top-level list item
    that is not a checkbox (`- \\`make test\\``, `1. N/A — docs only`) is read as an open box: its line comes back as
    `- [ ] <text>`. See verification_list_items for where the list ends and what `strict` raises."""
    verification_items = []
    for index, line in verification_list_items(lines, name, first_line, strict, phase):
        if not AUTOMATED_ITEM.match(line):
            line = TOP_LEVEL_LIST_ITEM.sub("- [ ] ", line, count=1)
        verification_items.append((index, line))
    return verification_items


def plain_verification_item_warnings(lines, name="plan", first_line=1):
    """One `name:line: warning:` row for each top-level list item under Automated Verification that is not a checkbox,
    which automated_verification_rows reads as an open box."""
    return [
        f"{name}:{first_line + index}: warning: list item `{line.strip()[:80]}` under the Automated Verification "
        f"heading is not a checkbox; it is read as an open `- [ ]` check. Write it as `- [ ] <check>` "
        f"(or `- [ ] N/A — <reason>`), or move it out of the section"
        for index, line in verification_list_items(lines, name, first_line)
        if not AUTOMATED_ITEM.match(line)
    ]


def _refuse_misworded_heading(line, location):
    """Raise PlanFormatError when a heading of any level names automated verification in words other than the
    Automated Verification heading."""
    lowered = line.lower()
    misworded = ("automated" in lowered and "verif" in lowered and not MANUAL_HEADING.match(line)
                 and not PHASE_HEADING.match(line))
    if not misworded:
        return
    raise PlanFormatError(
        f"{location}: heading `{line.strip()}` is not a verification heading; "
        f"rename it to `{AUTOMATED_HEADING}` for commands, or `#### Manual Verification:` for human "
        f"checks, or its items are not read"
    )


def verification_list_items(lines, name="plan", first_line=1, strict=False, phase=None):
    """(index, line) for each top-level list item under an Automated Verification heading of any level, checkbox or
    not, in file order. The list ends at the next heading of level 4 or higher up (or of its own level, when that is
    deeper than 4), the next Success Criteria, Automated Verification or Manual Verification heading of any level, or a
    `---` rule. A heading that names automated
    verification in other words raises PlanFormatError when `strict` is set (`name:line:`, then `Phase <phase>:` when
    given; `first_line` is the file line of lines[0]), because its items would otherwise be read as absent. A Manual
    Verification heading is never misworded."""
    verification_items = []
    open_level = None
    for index, line in enumerate(lines):
        heading = script_utils.MARKDOWN_HEADING.match(line)
        if heading:
            level = len(heading.group(1))
            if AUTOMATED_HEADING_LINE.match(line):
                open_level = level
                continue
            if strict:
                location = f"{name}:{first_line + index}" + (f": Phase {phase}" if phase else "")
                _refuse_misworded_heading(line, location)
            if open_level is not None and (level <= max(open_level, 4) or SUCCESS_GROUP_HEADING.match(line)):
                open_level = None
            continue
        if line.strip() == "---":
            open_level = None
        if open_level is not None and TOP_LEVEL_LIST_ITEM.match(line):
            verification_items.append((index, line))
    return verification_items


# A `git diff` span that ends or starts at a branch name that moves: `main...HEAD`, `origin/master..HEAD`. Once the
# branch merges, that span is empty, so a box that diffs it passes after merge with nothing read.
MOVING_BASE_DIFF = re.compile(
    r"git\s+(?:-\S+\s+)*diff\b[^`\n]*?(?<![\w./-])(?:origin/|upstream/)?(?:main|master|develop|trunk)\.\.\.?[\w./^~-]+")
MOVING_BASE_DIFF_FIX = (
    "it diffs a moving branch name, which is empty once the branch merges. Diff two recorded commit ids "
    "(`<base-sha>..<head-sha>`) or the merge's first parent (`<merge-sha>^1..<merge-sha>`), and make the box fail "
    "on an empty diff: `test -n \"$(git diff --name-only <base-sha>..<head-sha>)\"`")


def moving_base_diff(line):
    """True for an Automated Verification item whose command diffs a span that starts at a branch name that moves."""
    return bool(MOVING_BASE_DIFF.search(line))


def automated_item_text(line):
    """The words of an Automated Verification item, without the `- [ ]` box."""
    return AUTOMATED_ITEM_BOX.sub("", line.strip())


def deferred_verification_tag(line):
    """"CI-verified", "human-only" or "agent-run" for an Automated Verification item tagged that way, else None."""
    tag_match = DEFERRED_VERIFICATION.match(line)
    return DEFERRED_TAG_NAMES[tag_match.group("tag").lower()] if tag_match else None


def runs_no_command(line):
    """True for an Automated Verification item that gets no command run: it says N/A or none, or it is left to CI or
    a person, or it is tagged Agent-run (the session or the branch check runs it, never the plan check)."""
    return bool(NO_AUTOMATED_CHECK.match(line) or deferred_verification_tag(line))


def gate_env(plan_text):
    """The `NAME=value` words that the plan's Automated Verification commands start with, one per name, in file order.
    An item that says N/A or is left to CI, a person, or an agent (Agent-run) is not a command that gets run, so it
    gives none."""
    verification_items = automated_verification_rows(plan_text.splitlines())
    runnable_items = [line for _, line in verification_items if not runs_no_command(line)]
    spans = []
    for line in runnable_items:
        spans += script_utils.backticked_spans(line)
    return script_utils.leading_env_assignments(spans)


def gate_env_text(gate_env_assignments):
    """The two lines that tell an agent which variables to put before its gate commands, or "" when there are none."""
    if not gate_env_assignments:
        return ""
    return f"gate-env: {' '.join(gate_env_assignments)}\n{GATE_ENV_HINT}"


