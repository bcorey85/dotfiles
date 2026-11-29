"""queue_ticket_text.py: the text of a lane ticket built from agent-evals queue items, and the read-back that
checks it. Owner of that layout. An item or a ticket that breaks the form raises plan_format.PlanFormatError."""
import dataclasses
import json
import pathlib
import re
import tempfile

import plan_format
import script_utils

TITLE_FORM = 'title: "<text>"'
TICKET_CRITERIA_HEADING = "## Done when"
# Line 1 is the title, line 2 is blank, so the first Source line is line 3.
FIRST_SOURCE_LINE = 3


@dataclasses.dataclass(frozen=True)
class QueueItem:
    source: str
    title: str
    context: str
    criteria: tuple


def queue_item_title(item_path, item_text):
    """The item's `title:` frontmatter value, JSON-decoded and joined to one line. Raises PlanFormatError naming the
    file and the form `title: "<text>"` when the key is missing, is not JSON, or holds no text."""
    expected = f"expected `{TITLE_FORM}`"
    raw_title = script_utils.frontmatter_value(item_text, "title")
    if raw_title is None:
        raise plan_format.PlanFormatError(f"{item_path}: no `title:` frontmatter key; {expected}")

    try:
        title = json.loads(raw_title)
    except json.JSONDecodeError as error:
        raise plan_format.PlanFormatError(f"{item_path}: `title:` is not JSON ({error}); {expected}") from error
    if not isinstance(title, str) or not title.split():
        raise plan_format.PlanFormatError(f"{item_path}: `title:` holds no text; {expected}")
    return " ".join(title.split())


def criteria_span(item_path, lines):
    """(start, end) line indexes of the criteria section `ticket_criteria` reads: the heading to the next heading of the
    same or a higher level, or a `---` rule. Raises PlanFormatError (`file:line`) on text that stands before
    the section's first top-level list item: the criteria reader drops it, and so would the cut."""
    index, _items = plan_format.criteria_heading_choice(lines, str(item_path))
    body = plan_format.section_body(lines, index)
    check_no_text_before_first_item(item_path, body, index + 2)
    return index, index + 1 + len(body)


def check_no_text_before_first_item(item_path, body, first_line):
    """Raises PlanFormatError on the first non-blank line of `body` that stands before its first top-level list
    item. `first_line` is the file line number of body[0]. A body with no list item at all is left alone."""
    if not any(plan_format.LISTITEM.match(line) for line in body):
        return

    for offset, line in enumerate(body):
        starts_item = plan_format.top_level_items([line], str(item_path), first_line + offset)
        if starts_item:
            return
        if line.strip():
            raise plan_format.PlanFormatError(f"{item_path}:{first_line + offset}: text stands before the first "
                                  f"top-level criterion and would be dropped: {line.strip()[:80]}")


def item_context(item_path, item_text):
    """The item's text after its frontmatter with the criteria section cut out. Raises PlanFormatError (`file:line`)
    when what is left holds another criteria heading or a comments heading: the ticket has one of each."""
    lines = item_text.splitlines()
    frontmatter = script_utils.FRONTMATTER.match(item_text)
    frontmatter_lines = len(frontmatter.group(0).splitlines())
    cut_start, cut_end = criteria_span(item_path, lines)

    kept = []
    for index, line in enumerate(lines):
        if index < frontmatter_lines or cut_start <= index < cut_end:
            continue
        where = f"{item_path}:{index + 1}:"
        if plan_format.AC_HEADING.match(line):
            raise plan_format.PlanFormatError(f"{where} second criteria heading `{line.strip()}`; the ticket holds one "
                                  "criteria section, so fix the item")
        if plan_format.COMMENTS_HEADING.match(line):
            raise plan_format.PlanFormatError(
                f"{where} comments heading `{line.strip()}`; the ticket holds its own comments section, "
                "so fix the item")
        kept.append(line)
    return "\n".join(kept).strip("\n")


def read_queue_item(ticket_path, line_number, slug):
    """The queue item `slug` names, for the Source line it gets at `line_number` of the ticket at `ticket_path`.
    Raises PlanFormatError naming the file when the slug, the item's author, title, criteria or context break the
    form."""
    file_name = f"{slug}.md"
    if not re.fullmatch(plan_format.QUEUE_SLUG_FORM, file_name):
        raise plan_format.PlanFormatError(f"{ticket_path}:{line_number}: slug `{slug}` is not the queue form "
                              f"`{plan_format.QUEUE_SLUG_FORM}` once `.md` is added")

    source = f"{plan_format.QUEUE_SOURCE_PREFIX}{file_name}"
    plan_format.queue_item_author(ticket_path, line_number, source)

    item_path = pathlib.Path(source).expanduser()
    item_text = item_path.read_text()
    title = queue_item_title(item_path, item_text)
    title_heading = f"## {title}"
    if plan_format.AC_HEADING_LOOSE.match(title_heading) or plan_format.COMMENTS_HEADING.match(title_heading):
        raise plan_format.PlanFormatError(
            f"{item_path}: the title `{title}` would read as a criteria or comments heading in the ticket; "
            "rename the item")
    entries = plan_format.ticket_criteria(item_text, str(item_path))
    criteria = tuple(entry["text"] for entry in entries)
    return QueueItem(source, title, item_context(item_path, item_text), criteria)


def ticket_text(items):
    """The ticket: a title line, one Source line per item, each item's text under its title, then one criteria list
    in item order and an empty comments section."""
    sections = ["# " + "; ".join(item.title for item in items),
                "\n".join(f"Source: {item.source}" for item in items)]
    for item in items:
        sections.append(f"## {item.title}\n{item.context}".rstrip("\n"))

    criteria_lines = [f"- {criterion}" for item in items for criterion in item.criteria]
    sections.append("\n".join([TICKET_CRITERIA_HEADING, *criteria_lines]))
    sections.append("## Comments\n\nnone")
    return "\n\n".join(sections) + "\n"


def check_criteria(ticket_path, text, items):
    """Raises PlanFormatError when the criteria the ticket text reads as differ from the items' own, in order."""
    read_back = [entry["text"] for entry in plan_format.ticket_criteria(text, str(ticket_path))]
    expected = [criterion for item in items for criterion in item.criteria]
    if read_back == expected:
        return

    for position, (found, wanted) in enumerate(zip(read_back, expected, strict=False), 1):
        if found != wanted:
            raise plan_format.PlanFormatError(
                f"{ticket_path}: criterion {position} reads back as `{found}`, not the item's `{wanted}`")
    raise plan_format.PlanFormatError(f"{ticket_path}: the ticket reads {len(read_back)} criteria, the items hold "
                          f"{len(expected)}")


def check_sources(ticket_path, text, items):
    """Raises PlanFormatError naming each queue path that queue_source_lines or queue_path_mentions finds in the
    ticket text and no item given owns, and each item's path that neither finds."""
    lines = text.splitlines()
    named_items = plan_format.named_queue_items(lines)
    found = {plan_format.queue_source_path(value) for _number, value in named_items}
    expected = {item.source for item in items}
    if found == expected:
        return

    problems = [f"extra source {source}" for source in sorted(found - expected)]
    problems += [f"missing source {source}" for source in sorted(expected - found)]
    raise plan_format.PlanFormatError(
        f"{ticket_path}: the sources the ticket names differ from the items given: "
        + "; ".join(problems)
        + " (an item's text may name a queue item only when that item is given too)"
    )


def checked_owner(ticket_path, text, items):
    """The read-back of the ticket text: its criteria and sources equal the items', then its owner record, read from
    the text written to a temp folder as the ticket file, with `ticket` set to the real ticket path."""
    check_criteria(ticket_path, text, items)
    check_sources(ticket_path, text, items)
    with tempfile.TemporaryDirectory() as folder:
        written = pathlib.Path(folder) / plan_format.TICKET_FILE_NAME
        written.write_text(text)
        owner = plan_format.criteria_owner(written)
    return {**owner, "ticket": str(pathlib.Path(ticket_path).resolve())}


def build_ticket(ticket_path, slugs):
    """(text, owner record) of the ticket for `slugs`, in the order given. A slug given twice raises PlanFormatError."""
    seen = set()
    for slug in slugs:
        if slug in seen:
            raise plan_format.PlanFormatError(f"{ticket_path}: slug `{slug}` is given twice")
        seen.add(slug)

    items = [read_queue_item(ticket_path, FIRST_SOURCE_LINE + index, slug) for index, slug in enumerate(slugs)]
    text = ticket_text(items)
    return text, checked_owner(ticket_path, text, items)
