"""Acceptance criteria parsing, ticket comments, and AC drift checks for lib/plan_format.py."""

import dataclasses
import functools
import json
import pathlib
import re

import script_utils
from plan_sections import (
    DEVIATIONS_HEADING,
    SPEC_FILE_NAME,
    NoCriteriaHeadingError,
    PlanFormatError,
    phase_spans,
)

CRITERION_LINE = re.compile(r"^\s*[-*]\s+\**(AC\d+[a-z]?)\**\s*[:.—–-]*\s*(.*)$")

CONTENT_WORD = re.compile(r"[a-z]{4,}")

AC_STOP_WORDS = frozenset({"that", "this", "with", "from", "when", "then", "than", "into", "must", "shall", "will",
                           "have", "does", "each", "every", "criterion", "criteria", "ticket", "spec", "plan"})


PLAN_OWNER_RULE_CONDITION = "the ticket's own words, or with no ticket the user's own request, stay met"

AC_REFERENCE = re.compile(r"(?<![A-Za-z0-9_])(?P<ticket>(?i:ticket)\s+)?AC(?P<number>\d+[a-z]?)(?![A-Za-z0-9_])")

AC_TOKEN = re.compile(r"(?<![A-Za-z0-9_])AC\d+[A-Za-z0-9_]*")

MIN_SHARED_WORDS = 2

CRITERIA_FILE_NAME = "acceptance-criteria.md"

PLAN_ONLY_PLAN_NAME = "plan.md"

def criteria_by_id(criteria_text, name=CRITERIA_FILE_NAME):
    """{"AC<n>": criterion text} for each `- **AC<n>** — text` line of the criteria file. A duplicate id raises
    PlanFormatError (`name:line:`)."""
    criteria = {}
    for number, line in enumerate(criteria_text.splitlines(), start=1):
        match = CRITERION_LINE.match(line)
        if not match:
            continue
        criterion_id = match.group(1)
        if criterion_id in criteria:
            raise PlanFormatError(f"{name}:{number}: {criterion_id} is defined twice; give each criterion its own id")
        criteria[criterion_id] = match.group(2)
    return criteria

def content_words(text):
    words = CONTENT_WORD.findall(text.lower())
    return set(words) - AC_STOP_WORDS

def criterion_ids_in(text):
    """Every criterion id the text names, in order of appearance: a bare upper-case `AC<n>`, with an optional
    lower-case letter (`AC12a`), that stands alone, as AC_REFERENCE reads it. A `ticket AC<n>` and a name such as
    `ac3-evidence.md` name none."""
    ids = []
    for reference in AC_REFERENCE.finditer(text):
        if not reference.group("ticket"):
            ids.append(f"AC{reference.group('number')}")
    return ids



def criterion_id_order(criterion_id):
    """Sort key for `AC<n>` and `AC<n><letter>` ids: by number, then by suffix (AC12 before AC12a)."""
    number = criterion_id[2:].rstrip("abcdefghijklmnopqrstuvwxyz")
    return int(number), criterion_id[2 + len(number):]


def unread_criterion_tokens(text):
    """The `AC<n>...` tokens in the text that AC_REFERENCE does not read, such as `AC3ab` or `AC3A`. A `ticket AC<n>` is
    read, so it is not listed. `criterion_ids_in` skips these tokens without a word."""
    read_starts = {reference.start("number") - len("AC") for reference in AC_REFERENCE.finditer(text)}
    return [token.group() for token in AC_TOKEN.finditer(text) if token.start() not in read_starts]


def _ac_reference_failure(criterion_id, where, criteria, criteria_name, nearby):
    """The failure row for one bare `AC<n>` reference, or None when it names its criterion."""
    if criterion_id not in criteria:
        return (f"{where} {criterion_id} is not an id in {criteria_name}; write "
                f"`ticket {criterion_id}` for the ticket's number, or cite the criteria file's id")
    criterion_words = content_words(criteria[criterion_id])
    if len(nearby & criterion_words) >= MIN_SHARED_WORDS:
        return None
    return (f"{where} {criterion_id} shares no wording with {criterion_id} in {criteria_name} "
            f"({criteria[criterion_id][:60]!r}); it may be the ticket's number. Write "
            f"`ticket {criterion_id}`, or name the criterion's behavior beside it")


# The ticket's acceptance criteria. The plan check and lib/verifier_rows.py read them through ticket_criteria.
# `Done when` is the heading a queue item writes its criteria under, as bullets or as prose paragraphs.
DONE_WHEN = r"done\s+when"
# The criteria headings as the errors name them; keep in step with AC_HEADING.
CRITERIA_HEADING_NAMES = "`Acceptance`, `Acceptance` + `criteria`, `Requirements`, `Done when`"
AC_HEADING = re.compile(rf"^(#{{2,3}})\s+(?:acceptance(?:\s+criteria)?|requirements|{DONE_WHEN})\s*:?\s*$", re.I)
DONE_WHEN_HEADING = re.compile(rf"^#{{2,3}}\s+{DONE_WHEN}\s*:?\s*$", re.I)
AC_HEADING_LOOSE = re.compile(rf"^(#{{2,3}})\s+(?:acceptance|requirements|{DONE_WHEN})\b", re.I)
LISTITEM = re.compile(r"^(\s*)(?:[-*]|\d+[.)])\s+(?:\[[ xX]\]\s+)?(.*)$")
DONE_WHEN_LINE = re.compile(rf"^(?:-\s+)?(?:\*\*{DONE_WHEN}:\*\*|{DONE_WHEN}:)\s*(.*)$", re.I)
LIFTED_HEADING = "## Done when"


def lift_done_when(body_text):
    """The body with each line that starts `Done when:` or `**Done when:**` (after an optional `- `) turned into a
    `## Done when` heading. The text after the colon becomes the first `- ` item and the `- ` items that directly
    follow stay under it; the block ends at the first other non-blank line, and each block moves after the rest of the
    body so later prose stays in the context. A body that already has a criteria heading comes back unchanged."""
    lines = body_text.splitlines()
    if any(AC_HEADING.match(line) for line in lines):
        return body_text

    rest = []
    blocks = []
    position = 0
    while position < len(lines):
        line = lines[position]
        position += 1
        match = DONE_WHEN_LINE.match(line)
        if not match:
            rest.append(line)
            continue
        block = [LIFTED_HEADING]
        first_item = match.group(1).strip()
        if first_item:
            block.append(f"- {first_item}")
        while position < len(lines) and lines[position].startswith("- "):
            block.append(lines[position])
            position += 1
        blocks.append(block)

    lifted = list(rest)
    for block in blocks:
        lifted.extend(["", *block])
    return "\n".join(lifted)


# The plan-wide test rules. The review loop hands this section to the test reviewer beside the phase.
TEST_STRATEGY_HEADING = re.compile(r"^#{2,3}\s+test(?:ing)?\s+strategy\b", re.I)


def heading_level(line):
    match = re.match(r"^(#+)\s", line)
    return len(match.group(1)) if match else 0


# Accepted id spans: a plain id, an id followed by a parenthetical, an id with a qualifier inside the bold,
# or several comma-separated ids inside one bold span.
ID_LINE = re.compile(r"^\s*[-*]\s+\*\*(AC\d+[a-z]?[^*]*)\*\*\s*(?:\([^)]*\))?\s*[—–-]+\s*(.*)$")
# A line opens an id span at its start (after indent and an optional list marker). A bold `**ACn` later in a line
# that never closes (a status note saying `**AC4's part is OPEN**`) is prose.
ID_START = re.compile(r"^\s*(?:(?:[-*+]|\d+[.)])\s+)?(?:\[[ xX]\]\s+)?\*\*AC\d+[a-z]?")
# A closed bold id span anywhere in a line (a table cell, a quote, a prefix, a strikethrough) also marks a criterion
# line, so one that is written wrong fails instead of dropping out. Prose such as `**AC4's ...**` does not close.
ID_SPAN = re.compile(r"\*\*AC\d+[a-z]?(?:\s*\([^)]*\))?(?:,\s*AC\d+[a-z]?(?:\s*\([^)]*\))?)*\*\*")


def parse_criteria_file(text, name=CRITERIA_FILE_NAME):
    """(entries, manual_entries) from acceptance-criteria.md, one {id, text} per id.

    Lines are `- **ACn** — text`; the id span may carry a parenthetical or several ids. Any line that starts
    with a `**ACn` bold span (after indent and an optional list marker), or holds a closed bold id span anywhere,
    but does not match raises PlanFormatError; an unclosed `**ACn's ...` later in a line is prose and is skipped."""
    entries = []
    manual_entries = []
    in_manual = False
    for number, line in enumerate(text.splitlines(), 1):
        if heading_level(line):
            in_manual = bool(re.match(r"^#+\s+manual only", line, re.I))
            continue
        match = ID_LINE.match(line)
        if not match and not (ID_START.search(line) or ID_SPAN.search(line)):
            continue
        if not match:
            raise PlanFormatError(f"{name}:{number}: line names an acceptance id but does not match "
                                  f"`- **ACn** — text`: {line.strip()[:80]}")
        target = manual_entries if in_manual else entries
        ac_ids = criterion_ids_in(match.group(1))
        unread = unread_criterion_tokens(match.group(1))
        if unread:
            raise PlanFormatError(f"{name}:{number}: id span holds {', '.join(unread)}, which is not a readable "
                              f"criterion id (expected `**ACn**`): {line.strip()[:80]}")
        if not ac_ids:
            raise PlanFormatError(f"{name}:{number}: id span names no readable criterion id "
                              f"(expected `**ACn**`): {line.strip()[:80]}")
        for ac_id in ac_ids:
            target.append({"id": ac_id, "text": match.group(2).strip()})
    return entries, manual_entries


def no_criteria_message(name):
    return f"{name} exists but holds no `- **ACn** — text` lines"


def criteria_file_failure(text, name=CRITERIA_FILE_NAME):
    """Why acceptance-criteria.md text does not parse, or None when parse_criteria_file reads at least one id from
    it. The check the plan check and lib/verifier_rows.py both stand on: a numbered or unbolded list holds no id."""
    try:
        entries, manual_entries = parse_criteria_file(text, name)
    except PlanFormatError as error:
        return str(error)
    if entries or manual_entries:
        return None
    return no_criteria_message(name)


def section_body(lines, start_index):
    """Lines under lines[start_index] up to a heading of the same or higher level, or a `---` rule."""
    level = heading_level(lines[start_index])
    body = []
    for line in lines[start_index + 1:]:
        if line.strip() == "---":
            break
        next_level = heading_level(line)
        if next_level and next_level <= level:
            break
        body.append(line)
    return body


def test_strategy_range(plan_lines):
    """(start, end) of the test strategy section as 0-based start and exclusive end indexes, heading included,
    or None when the plan has none. A heading inside a fenced block, or before the first phase, does not count."""
    fenced = script_utils.fenced_line_indexes(plan_lines)
    spans, _ = phase_spans(plan_lines)
    first_phase = min((span["start"] for _, span in spans), default=0)
    start = next(
        (
            index for index, line in enumerate(plan_lines)
            if index >= first_phase and index not in fenced and TEST_STRATEGY_HEADING.match(line)
        ),
        None,
    )
    if start is None:
        return None

    return start, start + 1 + len(section_body(plan_lines, start))


def test_strategy_section(plan_lines):
    """The plan's test strategy section, heading included, or "" when the plan has none."""
    section_range = test_strategy_range(plan_lines)
    if section_range is None:
        return ""

    start, end = section_range
    return "\n".join(plan_lines[start:end]).strip()


def top_level_items(body, name="section", first_line=1):
    """Top-level list items of a section; wrapped and nested lines are folded into the item above.

    A line at column 0 that is not a list item but holds a word is prose the parse would drop: it raises
    PlanFormatError with `name:line`. So does a line that holds a word and stands before the first top-level item, which
    the item parse would also drop. `first_line` is the file line number of body[0]."""
    items = []
    for offset, line in enumerate(body):
        match = LISTITEM.match(line)
        is_prose = (not match and line.strip() and not line.startswith((" ", "\t")) and re.search(r"\w", line))
        if is_prose:
            raise PlanFormatError(f"{name}:{first_line + offset}: prose in the criteria section is not a list item, "
                                  f"so it would be skipped: {line.strip()[:80]} "
                                  "(make it a list item, or move it under another heading)")
        _fold_item_line(items, match, line)
        if not items and re.search(r"\w", line):
            raise PlanFormatError(f"{name}:{first_line + offset}: text stands before the first "
                                  f"top-level criterion and would be dropped: {line.strip()[:80]}")
    return items


PROSE_CRITERIA_FIX = "write each criterion as a paragraph of plain lines or as a list item"


def paragraph_items(body, name="section", first_line=1):
    """Criteria of a section written as prose: each blank-line-separated paragraph is one item, its lines joined with
    single spaces. A fenced block, a sub-heading or a blockquote line raises PlanFormatError (`name:line`): each
    would be folded into a criterion's text or split it."""
    items = []
    paragraph = []
    for offset, line in enumerate(body):
        where = f"{name}:{first_line + offset}:"
        if script_utils.FENCE_OPEN.match(line):
            raise PlanFormatError(f"{where} fenced block in a prose criteria section; {PROSE_CRITERIA_FIX}")
        if heading_level(line):
            raise PlanFormatError(f"{where} sub-heading in a prose criteria section; {PROSE_CRITERIA_FIX}")
        if line.lstrip().startswith(">"):
            raise PlanFormatError(f"{where} blockquote line in a prose criteria section; {PROSE_CRITERIA_FIX}")
        if line.strip():
            paragraph.append(line.strip())
            continue
        if paragraph:
            items.append(" ".join(paragraph))
            paragraph = []
    if paragraph:
        items.append(" ".join(paragraph))
    return items


def criteria_section_items(lines, heading_index, name="ticket"):
    """The criteria under the heading at lines[heading_index]. Under a `Done when` heading, a section with prose and no
    list item at all is read as paragraphs (queue items write it that way). Any other section, and a `Done when`
    section that holds a list item, is read by top_level_items, so prose beside bullets, or text before the
    first item, stops loudly (PlanFormatError, `name:line`)."""
    body = section_body(lines, heading_index)
    first_line = heading_index + 2
    is_done_when = DONE_WHEN_HEADING.match(lines[heading_index]) is not None
    has_list_item = any(LISTITEM.match(line) for line in body)
    if is_done_when and not has_list_item:
        return paragraph_items(body, name, first_line)
    return top_level_items(body, name, first_line)


def _fold_item_line(items, match, line):
    """Add the line to `items`: a new item for a top-level list line, else folded into the item above."""
    if match and len(match.group(1)) < 2:
        items.append(match.group(2).strip())
        return
    if match and items:
        items[-1] += " " + match.group(2).strip()
        return
    if line.strip() and line.startswith((" ", "\t")) and items:
        items[-1] += " " + line.strip()


def criteria_sections(lines, name):
    """[(heading index, items)] of the sections a ticket's criteria are read from, in document order: each criteria
    heading that holds items, at the highest heading level where any does. A lower-level section is not read. Raises
    NoCriteriaHeadingError when there is no criteria heading and PlanFormatError when none holds items."""
    candidates = [i for i, line in enumerate(lines) if AC_HEADING.match(line)]
    if not candidates:
        raise NoCriteriaHeadingError(f"{name}: no criteria heading ({CRITERIA_HEADING_NAMES}) in "
                                     "the ticket; refusing to treat zero criteria as a pass")

    candidates.sort(key=lambda i: (heading_level(lines[i]), i))
    for level in sorted({heading_level(lines[i]) for i in candidates}):
        at_level = [i for i in candidates if heading_level(lines[i]) == level]
        sections = [(i, criteria_section_items(lines, i, name)) for i in at_level]
        filled = [(index, items) for index, items in sections if items]
        if filled:
            return filled
    raise PlanFormatError(
        f"{name}: heading `{lines[candidates[0]].strip()}` has no criteria "
        "(no list item, and no paragraph under `Done when`); "
        "refusing to treat zero criteria as a pass"
    )


def ticket_criteria(ticket_text, name="ticket"):
    """Criteria from a ticket (or legacy flat plan), numbered in order and labelled by source
    (`Ticket #2`): the ticket's own numbering, never an id from the criteria file. Every section at the highest
    heading level that holds items is read, in document order; lower-level sections are not. Raises PlanFormatError
    when none are found or when a heading starts like a criteria heading but is not one."""
    lines = ticket_text.splitlines()
    for number, line in enumerate(lines, 1):
        if AC_HEADING_LOOSE.match(line) and not AC_HEADING.match(line):
            raise PlanFormatError(
                f"{name}:{number}: heading `{line.strip()}` is not a recognized criteria heading "
                f"({CRITERIA_HEADING_NAMES}); rename it or what it holds is not read"
            )
    sections = criteria_sections(lines, name)
    items = [item for _index, section_items in sections for item in section_items]
    return [{"number": n, "label": f"Ticket #{n}", "text": text} for n, text in enumerate(items, 1)]


# The ticket's comments. A comment can add or change a criterion, so the verifier's dispatch lists each one as a label.
COMMENTS_HEADING = re.compile(r"^(#{2,3})\s+comments\s*:?\s*$", re.I)
COMMENTS_FIELD = re.compile(r"^[*_]*comments:?[*_]*:?\s*(.*)$", re.I)
COMMENT_LABEL = "Comment #"
NO_COMMENTS = re.compile(r"^[*_]*(?:none|no comments)\.?[*_]*$", re.I)


def comment_entries(texts):
    return [{"number": n, "label": f"{COMMENT_LABEL}{n}", "text": text} for n, text in enumerate(texts, 1)]


def field_comment_texts(lines):
    """The values of `Comments: <text>` field lines, leaving out `none`."""
    texts = []
    for line in lines:
        field = COMMENTS_FIELD.match(line.strip())
        if not field:
            continue
        value = field.group(1).strip()
        if value and not NO_COMMENTS.match(value):
            texts.append(value)
    return texts


def ticket_comments(ticket_text, name="ticket"):
    """Comments from a persisted ticket, numbered in order and labelled `Comment #n`. The ticket holds them under a
    `## Comments` heading, one `###` heading per comment (author and date) with its body below; a section with no
    sub-heading is one comment. `none` there, or a `Comments: none` field line, means no comments. Text before the
    first sub-heading raises PlanFormatError: it belongs to no comment."""
    lines = ticket_text.splitlines()
    start = next((index for index, line in enumerate(lines) if COMMENTS_HEADING.match(line)), None)
    if start is None:
        return comment_entries(field_comment_texts(lines))

    body = section_body(lines, start)
    words = [line.strip() for line in body if line.strip()]
    if not words or (len(words) == 1 and NO_COMMENTS.match(words[0])):
        return []

    sub_level = heading_level(lines[start]) + 1
    has_sub_headings = any(heading_level(line) == sub_level for line in body)
    if not has_sub_headings:
        return comment_entries([" ".join(words)])

    comments = []
    for offset, line in enumerate(body):
        if heading_level(line) == sub_level:
            comments.append([line.lstrip("#").strip()])
            continue
        if not line.strip():
            continue
        if not comments:
            raise PlanFormatError(f"{name}:{start + 2 + offset}: text under `{lines[start].strip()}` before the "
                                  f"first `{'#' * sub_level}` comment heading belongs to no comment: "
                                  f"{line.strip()[:80]}")
        comments[-1].append(line.strip())
    return comment_entries([" ".join(parts) for parts in comments])


# Who owns a ticket's criteria, and so who may cut or reword one. A ticket that is itself a queue item carries its own
# `generated.by`. A ticket copied from a queue item names the item in a `Source:` line, or as a queue path in its
# free text, and takes that item's `generated.by`. Either way it says whether a person or a session wrote the criteria.
CRITERIA_OWNER_USER = "user"
CRITERIA_OWNER_PLAN = "plan"
CRITERIA_OWNER_SESSION = "session"
CRITERIA_OWNER_RULES = {
    CRITERIA_OWNER_USER: "only the user's recorded sign-off (who and when) cuts, narrows or rewords a criterion",
    CRITERIA_OWNER_PLAN: "the plan author wrote the criteria (the ticket has no criteria heading, or there is no "
                         f"ticket): the session may cut or reword one while {PLAN_OWNER_RULE_CONDITION}, "
                         "records the ruling in the plan's decision log "
                         "(`03-decisions.md` or `## Plan Deviations`), and asks the user otherwise",
    CRITERIA_OWNER_SESSION: "a session wrote this ticket's criteria: the session may rule on a change to one and "
                            "records the ruling; no user sign-off is needed",
}
QUEUE_SOURCE_PREFIX = "~/agent-evals/queue/"
QUEUE_SLUG_FORM = r"[a-z0-9-]+\.md"
QUEUE_SOURCE_FORM = re.compile(rf"^{re.escape(QUEUE_SOURCE_PREFIX)}{QUEUE_SLUG_FORM}(?: .*)?$")
ISSUE_URL_PREFIX = "https://github.com/"
ISSUE_URL_PATTERN = rf"{re.escape(ISSUE_URL_PREFIX)}(?P<owner>[\w.-]+)/(?P<repo>[\w.-]+)/issues/(?P<number>\d+)"
ISSUE_URL_REF = re.compile(rf"^{ISSUE_URL_PATTERN}$")
ISSUE_SOURCE_FORM = re.compile(rf"^{ISSUE_URL_PATTERN}(?: labels: (?P<labels>.+))?$")
ISSUE_HITL_LABEL = "hitl"


def issue_url(repo, number):
    """The url of issue `number` in `repo` (`owner/name`)."""
    return f"{ISSUE_URL_PREFIX}{repo}/issues/{number}"


def issue_source_text(url, label_names):
    """The text after `Source: ` for an issue: its url, then `labels: a, b` when it has labels."""
    if not label_names:
        return url
    return f"{url} labels: {', '.join(label_names)}"
SOURCE_LINE = re.compile(r"^(?:-\s+)?source:\s*(.*)$", re.I)
GENERATED_FORM = 'generated: {"by": "<author>", ...}'
HUMAN_AUTHOR_PREFIX = "human:"
QUEUE_ITEM_TYPE = "QueueItem"


def home_queue_prefix():
    """The queue folder spelled with the home folder, which a lane's brief may carry in place of `~`."""
    return str(pathlib.Path.home()) + QUEUE_SOURCE_PREFIX[1:]


def tilde_queue_path(value):
    """The value with a leading home-folder queue spelling turned into `~`; any other value unchanged."""
    home_prefix = home_queue_prefix()
    if value.startswith(home_prefix):
        return QUEUE_SOURCE_PREFIX + value[len(home_prefix):]
    return value


def queue_source_lines(ticket_lines):
    """(line number, value) of each of the ticket's `Source:` lines whose value starts with the queue folder (spelled
    `~/agent-evals/queue/` or with the home folder), in ticket order, with markdown marks stripped from its ends and
    the home spelling turned into `~`; empty when no line does. Marks are stripped only from the ends of the path
    word, never inside it: a path may hold an underscore."""
    queue_sources = []
    for number, line in enumerate(ticket_lines, 1):
        if not SOURCE_LINE.match(MARKDOWN_MARKS.sub("", line).strip()):
            continue
        after_label = line.split(":", 1)[1].strip().lstrip("*_`").strip()
        path_word, _, trailing_text = after_label.partition(" ")
        path = path_word.strip("*_`")
        value = tilde_queue_path(f"{path} {trailing_text}".strip())
        if value.startswith(QUEUE_SOURCE_PREFIX):
            queue_sources.append((number, value))
    return queue_sources


def issue_source_lines(ticket_lines):
    """(line number, issue url, label names) of each of the ticket's `Source:` lines that holds a GitHub issue url in
    the ISSUE_SOURCE_FORM, in ticket order; the labels come from the trailing `labels: a, b`, and are empty without
    it."""
    issue_sources = []
    for number, line in enumerate(ticket_lines, 1):
        source = SOURCE_LINE.match(line.strip())
        if not source:
            continue
        form = ISSUE_SOURCE_FORM.match(source.group(1).strip())
        if not form:
            continue
        url = issue_url(f"{form['owner']}/{form['repo']}", form["number"])
        label_text = form["labels"] or ""
        labels = tuple(name.strip() for name in label_text.split(",") if name.strip())
        issue_sources.append((number, url, labels))
    return issue_sources


def queue_path_mentions(ticket_lines):
    """(line number, value) of each existing queue item path named anywhere in the ticket's text, in ticket order,
    spelled `~/agent-evals/queue/<slug>.md` or with the home folder (turned into `~`). A path whose file does not
    exist is left out: free text may name an item that was never queued here."""
    prefix_forms = f"(?:{re.escape(QUEUE_SOURCE_PREFIX)}|{re.escape(home_queue_prefix())})"
    mention_form = re.compile(rf"(?<![\w/~.-]){prefix_forms}{QUEUE_SLUG_FORM}(?![\w-]|\.\w)")
    mentions = []
    for number, line in enumerate(ticket_lines, 1):
        for found in mention_form.finditer(line):
            value = tilde_queue_path(found.group(0))
            if pathlib.Path(value).expanduser().is_file():
                mentions.append((number, value))
    return mentions


def queue_source_path(source_value):
    """The path word of a queue `Source:` value: the text before the first space."""
    return source_value.split(" ")[0]


def named_queue_items(ticket_lines):
    """(line number, value) of every queue item the ticket names, in order: its queue `Source:` lines, then each
    existing queue path named in free text that no `Source:` line names."""
    queue_sources = queue_source_lines(ticket_lines)
    source_paths = {queue_source_path(value) for _number, value in queue_sources}
    new_mentions = [(number, value) for number, value in queue_path_mentions(ticket_lines)
                    if value not in source_paths]
    return queue_sources + new_mentions


def queue_item_author(ticket_name, number, source_value):
    """The `generated.by` author of the queue item a `Source:` line or a free-text queue path names. Raises
    PlanFormatError (`ticket_name:line:`) naming the queue file and the expected form when the line, the file or its
    frontmatter breaks the form."""
    where = f"{ticket_name}:{number}:"
    if not QUEUE_SOURCE_FORM.match(source_value):
        raise PlanFormatError(f"{where} Source line `{source_value}` is not the queue form; expected "
                              f"`Source: {QUEUE_SOURCE_PREFIX}<slug>.md`, optionally followed by a space and text")

    queue_file = pathlib.Path(queue_source_path(source_value)).expanduser()
    if not queue_file.is_file():
        raise PlanFormatError(f"{where} queue file {queue_file} does not exist; the Source line must name an "
                              "existing queue item (pull ~/agent-evals if the item was queued on another machine)")

    return queue_text_author(where, f"queue file {queue_file}", queue_file.read_text())


def queue_text_author(where, subject, queue_text):
    """The `generated.by` author in a queue item's frontmatter text. Raises PlanFormatError (`where subject ...`)
    when the key is missing, is not a JSON object, or has no non-empty `by`."""
    generated_value = script_utils.frontmatter_value(queue_text, "generated")
    if generated_value is None:
        raise PlanFormatError(f"{where} {subject} has no `generated:` frontmatter key; expected "
                              f"`{GENERATED_FORM}`")

    try:
        generated_object = json.loads(generated_value)
    except json.JSONDecodeError as error:
        raise PlanFormatError(f"{where} {subject} `generated:` is not a JSON object ({error}); "
                              f"expected `{GENERATED_FORM}`") from error
    author = generated_object.get("by") if isinstance(generated_object, dict) else None
    if not isinstance(author, str) or not author.strip():
        raise PlanFormatError(f"{where} {subject} `generated:` has no non-empty `by`; expected "
                              f"`{GENERATED_FORM}`")
    return author.strip()


def is_queue_item_text(text):
    """True when the text's frontmatter says `type: "QueueItem"`, quoted or not."""
    type_value = script_utils.frontmatter_value(text, "type")
    if type_value is None:
        return False
    return type_value.strip().strip('"') == QUEUE_ITEM_TYPE


def author_owner(author):
    """`user` for a `human:` author; `session` for any other (a model, or a `process:` script: not the user)."""
    if author.startswith(HUMAN_AUTHOR_PREFIX):
        return CRITERIA_OWNER_USER
    return CRITERIA_OWNER_SESSION


def owner_record(ticket_path, owner, source):
    return {"owner": owner, "ticket": str(ticket_path) if ticket_path is not None else None, "source": source,
            "rule": CRITERIA_OWNER_RULES[owner]}


def queue_sources_owner(ticket_path, ticket_name, queue_sources):
    """The owner record for (line number, queue path) pairs from `Source:` lines or free-text mentions. Every pair
    is checked first, so a broken later line raises even when an earlier one names a human item:
    the user owns the criteria when any named item has a `human:` author."""
    owners = []
    for number, source_value in queue_sources:
        author = queue_item_author(ticket_name, number, source_value)
        owners.append((author_owner(author), source_value))

    for owner, source_value in owners:
        if owner == CRITERIA_OWNER_USER:
            return owner_record(ticket_path, owner, source_value)

    first_owner, first_source = owners[0]
    return owner_record(ticket_path, first_owner, first_source)


def issue_sources_owner(ticket_path, ticket_text, issue_sources):
    """The owner record for a ticket with GitHub issue `Source:` lines: `plan` when the ticket holds no criteria
    heading, else `user` (with `source` the first issue that carries the `hitl` label) when any issue carries it,
    else `session` (with `source` the first issue)."""
    try:
        ticket_criteria(ticket_text, str(ticket_path))
    except NoCriteriaHeadingError:
        return owner_record(ticket_path, CRITERIA_OWNER_PLAN, None)

    for _number, url, labels in issue_sources:
        if ISSUE_HITL_LABEL in labels:
            return owner_record(ticket_path, CRITERIA_OWNER_USER, url)

    first_url = issue_sources[0][1]
    return owner_record(ticket_path, CRITERIA_OWNER_SESSION, first_url)


def criteria_owner(ticket_path, ticket_text=None):
    """{"owner", "ticket", "source", "rule"} for the ticket's criteria. A ticket that is itself a queue item
    (frontmatter `type: "QueueItem"`) takes its own `generated.by` the same way, with `source` None. A ticket with
    queue `Source:` lines, or an existing queue item path named anywhere in the text that no `Source:` line names,
    checks every one, `Source:` lines first: it is `user`, with `source` the first one a `human:` author wrote, when
    any named item has a `human:` `generated.by`, else `session` with `source` the first one. A ticket with GitHub
    issue `Source:` lines is read by issue_sources_owner; when both kinds appear, `user` wins. Without either, a
    ticket with no criteria heading is `plan`, and any other ticket is `user`.
    A `Source:` line that is neither a queue path nor an ISSUE_SOURCE_FORM url never changes the owner.
    Raises PlanFormatError on a queue line the item cannot back, a queue item with no readable `generated.by`, and on
    a ticket the criteria reader cannot parse.
    `ticket_text` is the ticket's text when the caller already holds it; None reads the file."""
    ticket_name = str(ticket_path)
    if ticket_text is None:
        ticket_text = read_utf8(pathlib.Path(ticket_path))
    if is_queue_item_text(ticket_text):
        generated_line = script_utils.frontmatter_line_number(ticket_text, "generated")
        where = f"{ticket_name}:{generated_line}:"
        author = queue_text_author(where, "queue item", ticket_text)
        return owner_record(ticket_path, author_owner(author), None)

    ticket_lines = ticket_text.splitlines()
    queue_record = None
    named_items = named_queue_items(ticket_lines)
    if named_items:
        queue_record = queue_sources_owner(ticket_path, ticket_name, named_items)
    if queue_record is not None and queue_record["owner"] == CRITERIA_OWNER_USER:
        return queue_record

    issue_sources = issue_source_lines(ticket_lines)
    if issue_sources:
        issue_record = issue_sources_owner(ticket_path, ticket_text, issue_sources)
        if queue_record is None or issue_record["owner"] == CRITERIA_OWNER_USER:
            return issue_record
    if queue_record is not None:
        return queue_record

    try:
        ticket_criteria(ticket_text, ticket_name)
    except NoCriteriaHeadingError:
        return owner_record(ticket_path, CRITERIA_OWNER_PLAN, None)
    return owner_record(ticket_path, CRITERIA_OWNER_USER, None)


DECISION_LOG_NAME = "03-decisions.md"
TICKET_FILE_NAME = "00-ticket.md"


PLAN_FILE_NAMES = (SPEC_FILE_NAME, PLAN_ONLY_PLAN_NAME)
PLAN_GLOB = "*-05-plan.md"
PLAN_NAMES_TEXT = ", ".join(PLAN_FILE_NAMES) + f" or {PLAN_GLOB}"


def find_plan_in_dir(task_dir):
    """The first task-dir file named in `PLAN_FILE_NAMES`, else the single `PLAN_GLOB` match (legacy
    `<KEY>-05-plan.md` name); None when there is none. Raises PlanFormatError when several `PLAN_GLOB` files match."""
    for fixed_name in PLAN_FILE_NAMES:
        fixed = task_dir / fixed_name
        if fixed.is_file():
            return fixed
    matches = sorted(task_dir.glob(PLAN_GLOB))
    if len(matches) > 1:
        raise PlanFormatError(f"{task_dir} holds several {PLAN_GLOB}: {', '.join(m.name for m in matches)}")
    return matches[0] if matches else None


def plan_file_of(plan_path):
    """`plan_path` itself when it is not a folder; else the plan file inside the folder. Raises PlanFormatError naming
    the expected plan-file names when the folder holds none."""
    folder = pathlib.Path(plan_path)
    if not folder.is_dir():
        return folder
    plan_file = find_plan_in_dir(folder)
    if plan_file is None:
        raise PlanFormatError(f"{folder}: no plan file; expected {PLAN_NAMES_TEXT}")
    return plan_file


def ticket_beside(plan_path):
    """The plan folder's `00-ticket.md`, else its single `*-00-ticket.md`; None when there is none. Raises
    PlanFormatError naming the folder and the files when there are several `*-00-ticket.md` and no exact one, because
    no one of them can be picked."""
    folder = pathlib.Path(plan_path).parent
    exact_ticket = folder / TICKET_FILE_NAME
    if exact_ticket.is_file():
        return exact_ticket
    ticket_paths = sorted(folder.glob(f"*-{TICKET_FILE_NAME}"))
    if not ticket_paths:
        return None
    if len(ticket_paths) > 1:
        names = ", ".join(ticket.name for ticket in ticket_paths)
        raise PlanFormatError(f"{folder}: several tickets ({names}); keep one `*-00-ticket.md` in the plan folder")
    return ticket_paths[0]


def plan_author_criteria_missing(plan_path):
    """The names still missing for the plan author to own the criteria: `a plan.md` when the plan is not an existing
    file named `plan.md`, and `acceptance-criteria.md` when its folder lacks that file."""
    plan = pathlib.Path(plan_path)
    missing = []
    if plan.name != PLAN_ONLY_PLAN_NAME or not plan.is_file():
        missing.append(f"a {PLAN_ONLY_PLAN_NAME}")
    if not (plan.parent / CRITERIA_FILE_NAME).is_file():
        missing.append(CRITERIA_FILE_NAME)
    return missing


def criteria_entries_as_labelled(criteria_entries):
    """The criteria-file entries as ticket-shaped entries, each labelled by its id."""
    return [{"number": number, "label": entry["id"], "text": entry["text"]}
            for number, entry in enumerate(criteria_entries, 1)]


def labelled_ticket_criteria(ticket_text, ticket_name="ticket", criteria_entries=None):
    """The ticket's criteria, labelled `Ticket #n`. A ticket with no Acceptance, Requirements or Done when heading
    (criteria under topical headings) takes `criteria_entries` instead (the non-manual entries parsed from
    acceptance-criteria.md), each labelled by its id; with no entries it raises the missing-heading error."""
    try:
        return ticket_criteria(ticket_text, ticket_name)
    except NoCriteriaHeadingError:
        if not criteria_entries:
            raise
        return criteria_entries_as_labelled(criteria_entries)


def run_criteria_entries(ticket_text, ticket_name, criteria_entries, criteria_name):
    """The labelled criteria of a run. `ticket_text` None (no ticket) takes the criteria file's non-manual entries,
    each labelled by its id, and raises when there are none; otherwise labelled_ticket_criteria."""
    if ticket_text is None:
        if not criteria_entries:
            raise PlanFormatError(f"{criteria_name} holds no criterion outside its manual-only section")
        return criteria_entries_as_labelled(criteria_entries)
    return labelled_ticket_criteria(ticket_text, ticket_name, criteria_entries)


def read_utf8(path):
    """The text of the file. A file that is not UTF-8 raises a PlanFormatError whose message starts with its full
    path; an OSError propagates naming its file."""
    try:
        return path.read_text()
    except UnicodeDecodeError as error:
        raise PlanFormatError(f"{path}: not UTF-8 ({error.reason} at byte {error.start})") from error


@dataclasses.dataclass
class PlanFolder:
    """A plan folder's files, each resolved on first use and kept: `plan` is the plan file (it may not exist yet; a
    folder with none anchors on `spec.md`), `ticket` the ticket beside it or None, `criteria` the
    acceptance-criteria.md file or None. `criteria_text`, `criteria_entries` and `ticket_text` read the files once."""

    folder: pathlib.Path
    with_criteria: bool = True
    plan_named: bool = False

    @classmethod
    def of(cls, path):
        """The folder of a plan file or of a plan folder."""
        path = pathlib.Path(path)
        if path.is_dir():
            return cls(path)
        plan_folder = cls(path.parent, plan_named=True)
        plan_folder.plan = path
        return plan_folder

    @classmethod
    def for_run(cls, ticket, plan, with_criteria=True):
        """The folder of a run's ticket (its plan when it has no ticket), which has the given ticket and plan."""
        plan_folder = cls((ticket or plan).parent, with_criteria, plan_named=True)
        plan_folder.ticket = ticket
        plan_folder.plan = plan
        return plan_folder

    @functools.cached_property
    def plan(self):
        """Raises PlanFormatError on several `PLAN_GLOB` files."""
        return find_plan_in_dir(self.folder) or self.folder / SPEC_FILE_NAME

    @functools.cached_property
    def ticket(self):
        """Raises PlanFormatError on several `*-00-ticket.md` files."""
        return ticket_beside(self.folder / SPEC_FILE_NAME)

    @property
    def criteria_path(self):
        return self.folder / CRITERIA_FILE_NAME

    @functools.cached_property
    def criteria(self):
        if not self.with_criteria or not self.criteria_path.is_file():
            return None
        return self.criteria_path

    @functools.cached_property
    def criteria_text(self):
        """The criteria file's text, None with no file."""
        if self.criteria is None:
            return None
        return read_utf8(self.criteria)

    @functools.cached_property
    def criteria_entries(self):
        """(entries, manual) parsed from the criteria file; ([], []) with no file."""
        if self.criteria is None:
            return [], []
        return parse_criteria_file(self.criteria_text, str(self.criteria))

    @functools.cached_property
    def ticket_text(self):
        """The ticket's text, None with no ticket."""
        if self.ticket is None:
            return None
        return read_utf8(self.ticket)

    def labelled_criteria(self):
        """`run_criteria_entries` of the ticket and the criteria file's non-manual entries."""
        entries, _manual = self.criteria_entries
        return run_criteria_entries(self.ticket_text, str(self.ticket), entries, str(self.criteria_path))

    def owner(self):
        """`criteria_owner` of the ticket. With no ticket, `ticket: None` and the owner is `plan` when the plan is an
        existing file named `plan.md` and its folder holds `acceptance-criteria.md` (the plan author wrote the
        criteria), else `user`."""
        if self.ticket is not None:
            return criteria_owner(self.ticket, self.ticket_text)
        if not self.plan_named and not self.plan.is_file():
            raise PlanFormatError(f"{self.folder}: no plan file; expected {PLAN_NAMES_TEXT}")
        author_wrote = not plan_author_criteria_missing(self.plan)
        owner = CRITERIA_OWNER_PLAN if author_wrote else CRITERIA_OWNER_USER
        return owner_record(None, owner, None)


def plan_criteria_owner(plan_path):
    """`PlanFolder.owner` of the plan file or folder. A plan folder's ticket is read even when no plan file exists
    yet; a folder with no ticket and no plan file raises PlanFormatError."""
    return PlanFolder.of(plan_path).owner()


# Ticket-criteria drift. A plan or criteria file never cuts, narrows, splits or rewords a ticket criterion without the
# user's sign-off (or, for a ticket whose criteria a session owns, the session's ruling), so each ticket criterion's
# text must be the text of some AC in acceptance-criteria.md.
SIGN_OFF = re.compile(r"sign-?off", re.I)
SESSION_RULING_MARK = re.compile(rf"{SIGN_OFF.pattern}|\bruled\b|\bruling\b", re.I)
MARKDOWN_MARKS = re.compile(r"[*_`]")


def normalized_words(text):
    """The text without markdown marks (`*`, `_`, backticks) and with each run of whitespace made one space."""
    return " ".join(MARKDOWN_MARKS.sub("", text).split())


def sign_off_names(lines, entry, mark=SIGN_OFF):
    """True when a line holds the `mark` (a sign-off by default) and names the ticket criterion: it quotes the
    criterion's text or says `Ticket #<n>`."""
    label = ticket_label_pattern(entry)
    for line in lines:
        if mark.search(line) and (normalized_words(entry["text"]) in normalized_words(line) or label.search(line)):
            return True
    return False


def ticket_label_pattern(entry):
    """The regex for the label `Ticket #<n>` of the ticket criterion `entry`."""
    return re.compile(rf"ticket\s*#{entry['number']}(?!\d)", re.I)


def names_ticket_criterion(lines, entry):
    """True when a line says `Ticket #<n>` for the ticket criterion `entry`."""
    label = ticket_label_pattern(entry)
    return any(label.search(line) for line in lines)


def ac_drift_failures(ticket_text, criteria_text, spec_text, ticket_name=TICKET_FILE_NAME,
                      criteria_name=CRITERIA_FILE_NAME, owner=CRITERIA_OWNER_USER, rewords_ruled=False):
    """One message for each ticket criterion whose text (compared after markdown marks and whitespace are normalised)
    is the text of no AC in the criteria file, unless a line of the criteria file or of the spec's `## Plan Deviations`
    section holds a sign-off that names it. For a `session` owner, a line holding a ruling (`ruled`, `ruling`) counts
    too. With `rewords_ruled` (a standing ruling covers rewords), a criterion that an AC names as `Ticket #<n>` passes
    too: the change is a reword, not a cut. A criterion no AC names still fails. A ticket with no criteria heading
    has nothing to drift from and gives []; any other ticket the reader cannot parse raises
    PlanFormatError (`ticket_name:line:`)."""
    try:
        ticket_entries = ticket_criteria(ticket_text, ticket_name)
    except NoCriteriaHeadingError:
        return []
    ac_texts = list(criteria_by_id(criteria_text, criteria_name).values())
    criteria_texts = {normalized_words(text) for text in ac_texts}
    spec_lines = spec_text.splitlines()
    deviation_lines = [spec_lines[index]
                       for index in script_utils.heading_section_indexes(spec_lines, DEVIATIONS_HEADING)]
    sign_off_lines = criteria_text.splitlines() + deviation_lines
    session_owned = owner == CRITERIA_OWNER_SESSION
    mark = SESSION_RULING_MARK if session_owned else SIGN_OFF
    failures = []
    for entry in ticket_entries:
        if normalized_words(entry["text"]) in criteria_texts or sign_off_names(sign_off_lines, entry, mark):
            continue
        if rewords_ruled and names_ticket_criterion(ac_texts, entry):
            continue
        if session_owned:
            failures.append(f"{criteria_name}: ticket criterion {entry['number']} reads {entry['text'][:100]!r}: no AC "
                            "in the criteria file carries this wording and no sign-off or ruling names it. Copy it "
                            "verbatim into one AC, or add a line under `## Plan Deviations` that holds `ruling` and "
                            f"names `Ticket #{entry['number']}`, with who and when (in `decide`, put "
                            f"`Ticket #{entry['number']}` in `--ruling`)")
            continue
        failures.append(f"{criteria_name}: ticket criterion {entry['number']} reads {entry['text'][:100]!r}: no AC in "
                        f"the criteria file carries this wording and no sign-off names it. Copy it verbatim into one "
                        f"AC, or record the user's sign-off (who and when) naming it")
    return failures
