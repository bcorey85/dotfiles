"""standing_rulings.py: the one form and the one reader for a standing ruling, an order that covers a whole class of
changes (`covers: rewords`, by the user or the orchestrating session for a criterion whose owner is `session` or
`plan`; `covers: owner-lines`, by the user or the orchestrating session), and the test for a plan-impact record that
only rewords a criterion.

A standing ruling is one line in the plan's `## Plan Deviations` section or in `03-decisions.md` beside the plan:

    Standing ruling by <who> at <YYYY-MM-DD>: <a short paraphrase> covers: rewords|owner-lines

The reader does not check who wrote it or who owns the criterion. `covers` is `rewords` or `owner-lines`. A cut or a
narrowing is never covered. The paraphrase holds no quote mark: a standing ruling never stores the user's words."""
import re
from typing import NamedTuple

import plan_format
import plan_impact
import script_utils

COVERS_REWORDS = "rewords"
COVERS_OWNER_LINES = "owner-lines"
STANDING_RULING_FORM = ("Standing ruling by <who> at <YYYY-MM-DD>: <a short paraphrase, no quote marks> "
                        "covers: rewords|owner-lines")
STANDING_RULING_START = re.compile(r"^\s*(?:[-*]\s+)?Standing ruling\b")
STANDING_RULING_LINE = re.compile(
    r'^\s*(?:[-*]\s+)?Standing ruling by (?P<who>\S.*?) at (?P<at>\d{4}-\d\d-\d\d): (?P<summary>[^"\u201c\u201d]+?) '
    rf"covers: (?P<covers>{COVERS_REWORDS}|{COVERS_OWNER_LINES})\s*\.?\s*$")


def lines_starting(lines, start, indexes=None):
    """(1-based number, line) of each of the 0-based `indexes` of `lines` (all of them by default) that the compiled
    regex `start` matches."""
    found = []
    for index in range(len(lines)) if indexes is None else indexes:
        if start.match(lines[index]):
            found.append((index + 1, lines[index]))
    return found


def standing_rulings_in(lines, name, indexes=None):
    """The standing rulings among the 0-based `indexes` of `lines` (all of them by default) of the file `name`, as
    [{who, at, summary, covers}]. A line that starts `Standing ruling` and does not match the form raises
    PlanFormatError (`name:line:`)."""
    rulings = []
    for number, line in lines_starting(lines, STANDING_RULING_START, indexes):
        match = STANDING_RULING_LINE.match(line)
        if match is None:
            raise plan_format.PlanFormatError(
                f"{name}:{number}: a standing ruling line reads {line.strip()[:100]!r}; expected "
                f"`{STANDING_RULING_FORM}`")
        rulings.append(match.groupdict())
    return rulings


class RulingSource(NamedTuple):
    """One file a ruling is read from: its `name`, its `lines`, and the 0-based `indexes` that hold rulings (None: all
    of the lines)."""
    name: str
    lines: list
    indexes: list | None


def ruling_sources(plan_path):
    """The places a plan holds rulings, as RulingSource: the `## Plan Deviations` section of the plan at `plan_path`,
    then `03-decisions.md` beside it. A file that is missing is left out."""
    sources = []
    if plan_path.is_file():
        lines = plan_path.read_text().splitlines()
        section = script_utils.heading_section_indexes(lines, plan_format.DEVIATIONS_HEADING)
        sources.append(RulingSource(str(plan_path), lines, section))
    decisions_path = plan_path.with_name(plan_format.DECISION_LOG_NAME)
    if decisions_path.is_file():
        sources.append(RulingSource(str(decisions_path), decisions_path.read_text().splitlines(), None))
    return sources


def standing_rulings(plan_path):
    """The standing rulings of the plan at `plan_path`: those in its `## Plan Deviations` section, then those in
    `03-decisions.md` beside it. A file that is missing has none."""
    rulings = []
    for source in ruling_sources(plan_path):
        rulings += standing_rulings_in(source.lines, source.name, source.indexes)
    return rulings


def first_ruling_covering(plan_path, covers):
    """The first standing ruling of the plan whose `covers` equals `covers`, or None."""
    for ruling in standing_rulings(plan_path):
        if ruling["covers"] == covers:
            return ruling
    return None


def reword_ruling(plan_path):
    """The first standing ruling of the plan that covers rewords, or None."""
    return first_ruling_covering(plan_path, COVERS_REWORDS)


def impact_rewords_criterion(records):
    """True when `records` (PlanImpact) is not empty and every one has `kind` reword and names a criterion id in its
    `acceptance_criteria`: each keeps its criterion and changes only its words."""
    if not records:
        return False
    for record in records:
        if record.kind != plan_impact.REWORD_KIND:
            return False
        if not plan_format.criterion_ids_in(record.acceptance_criteria):
            return False
    return True


def ruling_label(ruling):
    """Who and when of a standing ruling, for display text that holds no second time."""
    return f"{ruling['who']} at {ruling['at']}"
