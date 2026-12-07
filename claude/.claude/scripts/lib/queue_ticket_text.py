"""queue_ticket_text.py: the text of a lane ticket built from GitHub issues or agent-evals queue items, and the
read-back that checks it. Owner of that layout. An item, an issue or a ticket that breaks the form raises
plan_format.PlanFormatError."""
import dataclasses
import json
import os
import pathlib
import re
import tempfile

import ci_run
import plan_format
import script_utils

TITLE_FORM = 'title: "<text>"'
TICKET_CRITERIA_HEADING = "## Done when"
# Line 1 is the title, line 2 is blank, so the first Source line is line 3.
FIRST_SOURCE_LINE = 3
ISSUE_SHORT_REF = re.compile(r"^([\w.-]+)/([\w.-]+)#(\d+)$")
ISSUE_NUMBER_REF = re.compile(r"^\d+$")
REPO_FORM = re.compile(r"^[\w.-]+/[\w.-]+$")
GH_ISSUE_FIELDS = "number,title,body,labels,comments,url"
GH_LOGIN_WORDS = ("auth login", "authentication", "not logged in")
UNKNOWN_AUTHOR = "unknown"
COMMENT_HEADING_LINE = re.compile(r"^ {0,3}#{1,3}[ \t]+", re.MULTILINE)


@dataclasses.dataclass(frozen=True)
class IssueComment:
    heading: str
    body: str


@dataclasses.dataclass(frozen=True)
class QueueItem:
    source: str
    title: str
    context: str
    criteria: tuple
    comments: tuple = ()


@dataclasses.dataclass(frozen=True)
class IssueRef:
    repo: str
    number: int

    @property
    def url(self):
        return plan_format.issue_url(self.repo, self.number)

    @property
    def label(self):
        return f"{self.repo}#{self.number}"


class GhReadError(plan_format.PlanFormatError):
    """gh could not give the issue. `needs_login` is true when gh's own text says it is not signed in."""

    def __init__(self, message, needs_login):
        super().__init__(message)
        self.needs_login = needs_login


def is_issue_ref(arg):
    """True when the argument is a GitHub issue ref: all digits, an issue url, or `owner/name#n`."""
    if ISSUE_NUMBER_REF.match(arg):
        return True
    return bool(plan_format.ISSUE_URL_REF.match(arg) or ISSUE_SHORT_REF.match(arg))


def parse_issue_ref(ticket_path, line_number, arg, default_repo):
    """The IssueRef an issue argument names. A bare number takes `default_repo`; raises PlanFormatError when there is
    none, or when it is not `owner/name`."""
    url_match = plan_format.ISSUE_URL_REF.match(arg)
    if url_match:
        return IssueRef(f"{url_match['owner']}/{url_match['repo']}", int(url_match["number"]))
    short_match = ISSUE_SHORT_REF.match(arg)
    if short_match:
        return IssueRef(f"{short_match.group(1)}/{short_match.group(2)}", int(short_match.group(3)))

    where = f"{ticket_path}:{line_number}:"
    if not default_repo:
        raise plan_format.PlanFormatError(
            f"{where} issue `{arg}` names no repo; pass --repo owner/name or set GH_QUEUE_REPO")
    if not REPO_FORM.match(default_repo):
        raise plan_format.PlanFormatError(f"{where} repo `{default_repo}` is not `owner/name`")
    return IssueRef(default_repo, int(arg))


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
    """(start, end) line indexes of the first criteria section `ticket_criteria` reads: the heading to the next heading
    of the same or a higher level, or a `---` rule. `item_context` refuses any other criteria heading."""
    sections = plan_format.criteria_sections(lines, str(item_path))
    index, _items = sections[0]
    body = plan_format.section_body(lines, index)
    return index, index + 1 + len(body)


def item_context(item_path, item_text, criteria_required=True):
    """The item's text after its frontmatter (an issue body has none) with the criteria section cut out. Raises
    PlanFormatError (`file:line`) when what is left holds another criteria heading or a comments heading: the ticket
    has one of each. Text with no criteria heading raises it too, unless `criteria_required` is false."""
    lines = item_text.splitlines()
    frontmatter = script_utils.FRONTMATTER.match(item_text)
    frontmatter_lines = 0
    if frontmatter:
        frontmatter_lines = len(frontmatter.group(0).splitlines())
    cut_start, cut_end = 0, 0
    try:
        cut_start, cut_end = criteria_span(item_path, lines)
    except plan_format.NoCriteriaHeadingError:
        if criteria_required:
            raise

    kept = []
    for index, line in enumerate(lines):
        if index < frontmatter_lines or cut_start <= index < cut_end:
            continue
        where = f"{item_path}:{index + 1}:"
        if plan_format.AC_HEADING.match(line):
            raise plan_format.PlanFormatError(
                f"{where} second criteria heading `{line.strip()}`; the ticket holds one "
                "criteria section, so fix the item")
        if plan_format.COMMENTS_HEADING.match(line):
            raise plan_format.PlanFormatError(
                f"{where} comments heading `{line.strip()}`; the ticket holds its own comments section, "
                "so fix the item")
        kept.append(line)
    return "\n".join(kept).strip("\n")


def refuse_reserved_title(item_path, title):
    title_heading = f"## {title}"
    if plan_format.AC_HEADING_LOOSE.match(title_heading) or plan_format.COMMENTS_HEADING.match(title_heading):
        raise plan_format.PlanFormatError(
            f"{item_path}: the title `{title}` would read as a criteria or comments heading in the ticket; "
            "rename the item")


def read_queue_item(ticket_path, line_number, slug):
    """The queue item `slug` names, for the Source line it gets at `line_number` of the ticket at `ticket_path`.
    Raises PlanFormatError naming the file when the slug, the item's author, title, criteria or context break the
    form."""
    file_name = f"{slug}.md"
    if not re.fullmatch(plan_format.QUEUE_SLUG_FORM, file_name):
        raise plan_format.PlanFormatError(
            f"{ticket_path}:{line_number}: slug `{slug}` is not the queue form "
            f"`{plan_format.QUEUE_SLUG_FORM}` once `.md` is added")

    source = f"{plan_format.QUEUE_SOURCE_PREFIX}{file_name}"
    plan_format.queue_item_author(ticket_path, line_number, source)

    item_path = pathlib.Path(source).expanduser()
    item_text = item_path.read_text()
    title = queue_item_title(item_path, item_text)
    refuse_reserved_title(item_path, title)
    entries = plan_format.ticket_criteria(item_text, str(item_path))
    criteria = tuple(entry["text"] for entry in entries)
    return QueueItem(source, title, item_context(item_path, item_text), criteria)


def issue_shape_problem(issue):
    """Why the object `gh issue view` printed is not an issue with the fields the ticket reads, or None."""
    if not isinstance(issue, dict):
        return "is not a JSON object"
    for name in ("title", "body"):
        if not isinstance(issue.get(name), str):
            return f"has no text in `{name}`"

    labels = issue.get("labels")
    labels_are_named = isinstance(labels, list) and all(
        isinstance(label, dict) and isinstance(label.get("name"), str) for label in labels)
    if not labels_are_named:
        return "has `labels` that is not a list of named labels"

    comments = issue.get("comments")
    comments_are_text = isinstance(comments, list) and all(
        isinstance(comment, dict) and isinstance(comment.get("body"), str)
        and isinstance(comment.get("createdAt"), str) for comment in comments)
    if not comments_are_text:
        return "has `comments` that is not a list of comments with a body and a date"
    return None


def fetch_issue(ticket_path, ref):
    """The issue's JSON object as `gh issue view` prints it. Raises GhReadError when gh cannot read it and
    PlanFormatError when what it printed lacks a field the ticket reads."""
    arguments = ["issue", "view", str(ref.number), "--repo", ref.repo, "--json", GH_ISSUE_FIELDS]
    issue, why = ci_run.read_gh_json(os.getcwd(), arguments, ci_run.GH_TIMEOUT_SECONDS)
    if why:
        needs_login = any(words in why.lower() for words in GH_LOGIN_WORDS)
        raise GhReadError(f"{ticket_path}: issue {ref.label}: {why}", needs_login)

    problem = issue_shape_problem(issue)
    if problem:
        raise plan_format.PlanFormatError(f"{ticket_path}: issue {ref.label} {problem}")
    return issue


def demote_headings(body):
    """`body` with each heading of level 1 to 3 rewritten as level 4, so a comment's own headings never split or end
    the ticket's comments section."""
    return COMMENT_HEADING_LINE.sub("#### ", body)


def issue_comment(raw_comment):
    author = (raw_comment.get("author") or {}).get("login") or UNKNOWN_AUTHOR
    heading = f"{author} \N{EM DASH} {raw_comment['createdAt']}"
    return IssueComment(heading, demote_headings(raw_comment["body"].strip()))


def read_issue_item(ticket_path, line_number, issue_ref, default_repo):
    """The GitHub issue `issue_ref` names, for the Source line it gets at `line_number` of the ticket at
    `ticket_path`. A bare number is read in `default_repo`. Raises GhReadError when gh cannot read the issue and
    PlanFormatError naming the issue when its title, criteria or context break the form."""
    ref = parse_issue_ref(ticket_path, line_number, issue_ref, default_repo)
    issue = fetch_issue(ticket_path, ref)
    title = " ".join(issue["title"].split())
    if not title:
        raise plan_format.PlanFormatError(f"{ticket_path}: issue {ref.label} has an empty title")
    refuse_reserved_title(ref.label, title)

    body = plan_format.lift_done_when(issue["body"])
    criteria = tuple(read_back_criteria(ref.label, body))

    label_names = sorted(label["name"] for label in issue["labels"])
    comments = tuple(issue_comment(comment) for comment in issue["comments"])
    context = item_context(ref.label, body, criteria_required=False)
    return QueueItem(plan_format.issue_source_text(ref.url, label_names), title, context, criteria, comments)


def comments_section(items):
    blocks = []
    for item in items:
        for comment in item.comments:
            blocks.append(f"### {comment.heading}\n{comment.body}".rstrip("\n"))
    if not blocks:
        return "## Comments\n\nnone"
    return "\n\n".join(["## Comments", *blocks])


def ticket_text(items):
    """The ticket: a title line, one Source line per item, each item's text under its title, then one criteria list
    in item order (left out when no item has criteria) and the comments section."""
    sections = ["# " + "; ".join(item.title for item in items),
                "\n".join(f"Source: {item.source}" for item in items)]
    for item in items:
        sections.append(f"## {item.title}\n{item.context}".rstrip("\n"))

    criteria_lines = [f"- {criterion}" for item in items for criterion in item.criteria]
    if criteria_lines:
        sections.append("\n".join([TICKET_CRITERIA_HEADING, *criteria_lines]))
    sections.append(comments_section(items))
    return "\n\n".join(sections) + "\n"


def read_back_criteria(ticket_path, text):
    """The criteria texts the ticket text reads as; [] when it has no criteria heading."""
    try:
        entries = plan_format.ticket_criteria(text, str(ticket_path))
    except plan_format.NoCriteriaHeadingError:
        return []
    return [entry["text"] for entry in entries]


def check_criteria(ticket_path, text, items):
    """Raises PlanFormatError when the criteria the ticket text reads as differ from the items' own, in order."""
    read_back = read_back_criteria(ticket_path, text)
    expected = [criterion for item in items for criterion in item.criteria]
    if read_back == expected:
        return

    for position, (found, wanted) in enumerate(zip(read_back, expected, strict=False), 1):
        if found != wanted:
            raise plan_format.PlanFormatError(
                f"{ticket_path}: criterion {position} reads back as `{found}`, not the item's `{wanted}`")
    raise plan_format.PlanFormatError(
        f"{ticket_path}: the ticket reads {len(read_back)} criteria, the items hold "
        f"{len(expected)}")


def comment_read_back_text(comment):
    """The text the ticket reader returns for `comment`: its heading, then its non-blank lines, joined by spaces."""
    body_lines = [line.strip() for line in comment.body.splitlines() if line.strip()]
    return " ".join([comment.heading, *body_lines])


def check_comments(ticket_path, text, items):
    """Raises PlanFormatError when the ticket text reads as different comments than the items hold, in order."""
    read_back = [entry["text"] for entry in plan_format.ticket_comments(text, str(ticket_path))]
    expected = [comment_read_back_text(comment) for item in items for comment in item.comments]
    if read_back == expected:
        return
    raise plan_format.PlanFormatError(
        f"{ticket_path}: the ticket reads {len(read_back)} comments, the issues hold {len(expected)}, or a "
        "comment reads back with different text; a comment's own headings may have split or cut one")


def check_sources(ticket_path, text, items):
    """Raises PlanFormatError naming each source the ticket text names that no item given owns, and each item's
    source that it does not name. Issue items are read through plan_format.issue_source_lines (url and labels); queue
    items through plan_format.named_queue_items."""
    lines = text.splitlines()
    is_issue_ticket = all(item.source.startswith(plan_format.ISSUE_URL_PREFIX) for item in items)
    if is_issue_ticket:
        source_lines = plan_format.issue_source_lines(lines)
        found = {plan_format.issue_source_text(url, labels) for _number, url, labels in source_lines}
        advice = ""
    else:
        named_items = plan_format.named_queue_items(lines)
        found = {plan_format.queue_source_path(value) for _number, value in named_items}
        advice = " (an item's text may name a queue item only when that item is given too)"
    expected = {item.source for item in items}
    if found == expected:
        return

    problems = [f"extra source {source}" for source in sorted(found - expected)]
    problems += [f"missing source {source}" for source in sorted(expected - found)]
    raise plan_format.PlanFormatError(
        f"{ticket_path}: the sources the ticket names differ from the items given: " + "; ".join(problems) + advice)


def checked_owner(ticket_path, text, items):
    """The read-back of the ticket text: its criteria, comments and sources equal the items', then its owner record,
    read from the text written to a temp folder as the ticket file, with `ticket` set to the real ticket path."""
    check_criteria(ticket_path, text, items)
    check_comments(ticket_path, text, items)
    check_sources(ticket_path, text, items)
    with tempfile.TemporaryDirectory() as folder:
        written = pathlib.Path(folder) / plan_format.TICKET_FILE_NAME
        script_utils.write_text_atomically(written, text)
        owner = plan_format.criteria_owner(written)
    return {**owner, "ticket": str(pathlib.Path(ticket_path).resolve())}


def read_queue_items(ticket_path, slugs):
    """The queue items for `slugs`, in the order given. A slug given twice raises PlanFormatError."""
    seen = set()
    for slug in slugs:
        if slug in seen:
            raise plan_format.PlanFormatError(f"{ticket_path}: slug `{slug}` is given twice")
        seen.add(slug)

    return [read_queue_item(ticket_path, FIRST_SOURCE_LINE + index, slug) for index, slug in enumerate(slugs)]


def read_issue_items(ticket_path, issue_refs, default_repo):
    """The issues for `issue_refs`, in the order given. An issue given twice, in any spelling, raises
    PlanFormatError before gh is called."""
    seen = set()
    for index, issue_ref in enumerate(issue_refs):
        ref = parse_issue_ref(ticket_path, FIRST_SOURCE_LINE + index, issue_ref, default_repo)
        if ref.label in seen:
            raise plan_format.PlanFormatError(f"{ticket_path}: issue `{ref.label}` is given twice")
        seen.add(ref.label)

    return [read_issue_item(ticket_path, FIRST_SOURCE_LINE + index, issue_ref, default_repo)
            for index, issue_ref in enumerate(issue_refs)]


def build_ticket(ticket_path, refs, default_repo=None):
    """(text, owner record) of the ticket for `refs`, in the order given. The refs are all GitHub issues or all queue
    slugs; mixed kinds, or a ref given twice, raise PlanFormatError."""
    kinds = {is_issue_ref(ref) for ref in refs}
    if len(kinds) > 1:
        raise plan_format.PlanFormatError(
            f"{ticket_path}: the refs mix GitHub issues and queue slugs; give one kind")

    if kinds == {True}:
        items = read_issue_items(ticket_path, refs, default_repo)
    else:
        items = read_queue_items(ticket_path, refs)
    text = ticket_text(items)
    return text, checked_owner(ticket_path, text, items)
