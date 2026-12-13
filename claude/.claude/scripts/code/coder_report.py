"""Reading a coder hand-back report: whether it holds a plan-impact record, the open questions, the eng-spec marker,
the why and behavior notes, and the finding skips and the findings that cover them."""

import pathlib
import re
import sys

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parent.parent / "lib")]
import plan_impact
import script_utils

OPEN_QUESTIONS_LINE = re.compile(r"^[ \t>*`_-]*OPEN QUESTIONS[*`_]*:[*`_]*[ \t]*(.*)$", re.M)
ALREADY_APPLIED_MARKER = "ALREADY APPLIED"
SKIPPED_MARKER = "SKIPPED"
UNREADABLE_QUOTE_LIMIT = 120
COVERING_FINDING = re.compile(
    r"\b(?:(?:fixed|done|covered|applied|handled|addressed)\s+(?:with|by|in|under)\s+(?:(?:issue|finding)\s+|#)"
    r"|(?:same as|duplicate of)\s+(?:(?:issue|finding)\s+|#)?)(\d+)\b",
    re.IGNORECASE,
)


def open_questions(report):
    # The strings of the report's `OPEN QUESTIONS: <JSON list of strings>` line. `none` or no such line means none. Any
    # other value that is not a JSON list of strings comes back as one flagged item. Only the first such line is read.
    found = OPEN_QUESTIONS_LINE.search(report)
    if not found:
        return []
    value = found.group(1).strip()
    if value.lower() == "none":
        return []
    questions = script_utils.json_string_list(value)
    if questions is not None:
        return questions
    quoted = script_utils.one_line(value, UNREADABLE_QUOTE_LIMIT)
    return [f"the OPEN QUESTIONS line could not be read as a JSON list of strings: {quoted}"]


def has_plan_impact_block(report):
    # True when the report holds at least one PLAN-IMPACT record; a report the reader refuses holds none.
    try:
        records = plan_impact.read(report)
    except plan_impact.PlanImpactFormatError:
        return False
    return bool(records)


ENG_SPEC_MARKER_LINE = re.compile(r"^[ \t>*`_-]*RECOMMEND[*`_]*:[ \t]*/?eng-spec[*`_.]*[ \t]*$", re.M | re.I)


def recommends_eng_spec(report):
    # Only the marker line the coder packet names escalates; a mention of /eng-spec in free text does not.
    return bool(ENG_SPEC_MARKER_LINE.search(report))


def why_by_file(report):
    grouped = {}
    for match in re.finditer(r"^WHY:\s*`?(\S+?)`?(?::|\s+)(\d+-\d+)\s*[—-]+\s*(.+)$", report, re.M):
        grouped.setdefault(match.group(1), []).append({"lines": match.group(2), "note": match.group(3).strip()})
    return grouped


def covered_finding(reason, number, finding_count):
    """The other listed finding a skip reason names as the one that covers it (`fixed with issue <m>`, `same as #<m>`,
    `duplicate of <m>`), or None. A bare mention of a finding is no cover."""
    for match in COVERING_FINDING.finditer(reason):
        covering = int(match.group(1))
        if covering != number and 1 <= covering <= finding_count:
            return covering
    return None


def finding_marker_lines(report, word, finding_count):
    """Finding number -> the first `<word> <n>: ...` line of the report that names it, for numbers that name a listed
    finding. `word` is the marker's words (`SKIPPED`, `ALREADY APPLIED`); a `SKIPPED small <n>` line is no match."""
    pattern = re.compile(rf"\s*[-*]?\s*(?:\*\*|`)?{re.escape(word)} (\d+)(?:\*\*|`)?:")
    lines = {}
    for line in report.splitlines():
        match = pattern.match(line)
        if not match:
            continue
        number = int(match.group(1))
        if 1 <= number <= finding_count:
            lines.setdefault(number, line.strip())
    return lines


def already_applied_findings(report, finding_count):
    """Finding number -> the coder's `ALREADY APPLIED <n>: <where>` line, for the findings the coder reported as already
    in the tree, for numbers that name a listed finding."""
    return finding_marker_lines(report, ALREADY_APPLIED_MARKER, finding_count)


def skipped_findings(report, finding_count):
    """Finding number -> the coder's `SKIPPED <n>: <reason>` line, for numbers that name a listed finding. A `SKIPPED
    small <n>` line is a small item's, never a finding's. A finding whose reason names another listed finding as the one
    that covers it is fixed, so it is no skip, when its chain of covering findings ends at a finding the coder did not
    skip (see cover_chain_ends_fixed)."""
    skips = finding_marker_lines(report, SKIPPED_MARKER, finding_count)
    coverings = {
        number: covered_finding(line.split(":", 1)[1], number, finding_count) for number, line in skips.items()
    }
    fixed = [
        number
        for number, covering in coverings.items()
        if covering is not None and cover_chain_ends_fixed(covering, skips, coverings)
    ]
    for number in fixed:
        del skips[number]
    return skips


def cover_chain_ends_fixed(covering, skips, coverings):
    """Whether following covering findings from `covering` ends at a finding the coder did not skip. A chain that ends
    at a skip with no cover, or loops, is not fixed."""
    seen = set()
    current = covering
    while current not in seen:
        seen.add(current)
        if current not in skips:
            return True

        next_cover = coverings[current]
        if next_cover is None:
            return False

        current = next_cover
    return False


def behavior_lines(report):
    found = [m.group(1).strip() for m in re.finditer(r"^BEHAVIOR:\s*(.+)$", report, re.M)]
    return [line for line in found if line.lower() != "none"]
