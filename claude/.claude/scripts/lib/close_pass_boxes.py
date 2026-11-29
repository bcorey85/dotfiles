"""close_pass_boxes.py: a plan's close-pass phases and their open criteria boxes.
Owner of which boxes a close pass counts. Import it; never read those boxes another way."""
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import plan_format
import script_utils

CLOSE_PASS_SKILL = plan_format.CLOSE_PASS_SKILL

ROW_PHASE_START = re.compile(rf"^[\s*`_]*(?:Plan\s+)?Phase\s+({plan_format.PHASE_ID})(?![A-Za-z0-9])", re.IGNORECASE)
ROW_CLOSE_PASS = re.compile(r"close pass", re.IGNORECASE)


def close_pass_phases(plan_lines, name="plan"):
    """The Phase Status entries (done and open, not moved) whose closing skill is `/close-branch`, each as the entry
    dict plus a "section" key. A plan that does not parse raises PlanFormatError with the parser's `name:line:` text."""
    parsed = plan_format.parse_plan_with_closing_phases(plan_lines)
    if parsed["failures"]:
        first = parsed["failures"][0]
        raise plan_format.PlanFormatError(f"{name}:{first['line']}: {first['detail']}")
    phases = []
    for entry in parsed["entries"]:
        if entry["moved"] or entry["closing"] != CLOSE_PASS_SKILL:
            continue
        phases.append({**entry, "section": parsed["sections"][entry["number"]]})
    return phases


def open_criteria_boxes(plan_lines, entry):
    """(1-based file line, text) of each top-level unticked box in the entry's section that is not N/A or none, not
    deferred (CI-verified, human-only, Agent-run) and not under a Manual Verification heading. Text inside a code
    fence is not read."""
    section = entry["section"]
    fenced = script_utils.fenced_line_indexes(plan_lines)
    manual_level = None
    boxes = []
    for index in range(section["start"], section["end"]):
        if index in fenced:
            continue
        line = plan_lines[index]
        heading = script_utils.MARKDOWN_HEADING.match(line)
        if heading:
            heading_marks = heading.group(1)
            manual_level = plan_format.manual_level_after(manual_level, line, len(heading_marks))
            continue
        if line.strip() == "---":
            manual_level = None
            continue
        if manual_level is not None:
            continue
        box = plan_format.LIST_ENTRY.match(line)
        if not box or box.group(1) != " ":
            continue
        text = box.group(2).strip()
        if plan_format.runs_no_command(f"- [ ] {text}"):
            continue
        boxes.append((index + 1, text))
    return boxes


def close_pass_row_number(item):
    """The phase number of a row item with the shape of a close-pass row: `Phase N` or `Plan Phase N` at its start (bold
    or backtick marks allowed) and `close pass` later in the item. A criterion row with that shape matches too. Else
    None."""
    start = ROW_PHASE_START.match(item)
    if not start:
        return None
    if not ROW_CLOSE_PASS.search(item, start.end()):
        return None
    return start.group(1)
