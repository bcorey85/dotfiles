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
the section to the new ticket."""

import pathlib
import re

import message_text
import script_utils
from plan_criteria import (
    AC_HEADING,
    AC_HEADING_LOOSE,
    AC_REFERENCE,
    AC_STOP_WORDS,
    AC_TOKEN,
    COMMENT_LABEL,
    COMMENTS_FIELD,
    COMMENTS_HEADING,
    CONTENT_WORD,
    CRITERIA_FILE_NAME,
    CRITERIA_HEADING_NAMES,
    CRITERIA_OWNER_PLAN,
    CRITERIA_OWNER_RULES,
    CRITERIA_OWNER_SESSION,
    CRITERIA_OWNER_USER,
    CRITERION_LINE,
    DECISION_LOG_NAME,
    DONE_WHEN,
    DONE_WHEN_HEADING,
    ID_LINE,
    ID_SPAN,
    ID_START,
    ISSUE_SOURCE_FORM,
    ISSUE_URL_PREFIX,
    ISSUE_URL_REF,
    LISTITEM,
    MARKDOWN_MARKS,
    MIN_SHARED_WORDS,
    NO_COMMENTS,
    PLAN_FILE_NAMES,
    PLAN_GLOB,
    PLAN_NAMES_TEXT,
    PLAN_ONLY_PLAN_NAME,
    PLAN_OWNER_RULE_CONDITION,
    PROSE_CRITERIA_FIX,
    SESSION_RULING_MARK,
    SIGN_OFF,
    SOURCE_LINE,
    TEST_STRATEGY_HEADING,
    TICKET_FILE_NAME,
    PlanFolder,
    _ac_reference_failure,
    _fold_item_line,
    ac_drift_failures,
    comment_entries,
    content_words,
    criteria_by_id,
    criteria_file_failure,
    criteria_owner,
    criteria_section_items,
    criteria_sections,
    criterion_id_order,
    criterion_ids_in,
    draft_criteria_step,
    field_comment_texts,
    find_plan_in_dir,
    heading_level,
    issue_source_lines,
    issue_source_text,
    issue_url,
    labelled_ticket_criteria,
    lift_done_when,
    names_ticket_criterion,
    no_criteria_message,
    normalized_words,
    owner_record,
    paragraph_items,
    parse_criteria_file,
    plan_author_criteria_missing,
    plan_criteria_owner,
    plan_file_of,
    read_utf8,
    run_criteria_entries,
    section_body,
    sign_off_names,
    test_strategy_range,
    test_strategy_section,
    ticket_beside,
    ticket_comments,
    ticket_criteria,
    ticket_label_pattern,
    top_level_items,
    unread_criterion_tokens,
)
from plan_sections import (
    ACCEPTANCE_HEADING,
    AGENT_RUN_TAG,
    AGENT_VERIFIED_MARK,
    AUTOMATED_HEADING,
    AUTOMATED_HEADING_LINE,
    AUTOMATED_ITEM,
    AUTOMATED_ITEM_BOX,
    DEFERRED_TAG_NAMES,
    DEFERRED_VERIFICATION,
    DEVIATION_RULING_PREFIX,
    DEVIATIONS_HEADING,
    FILE_ENTRY,
    FOREIGN_START,
    GATE_CLAUSE,
    GATE_ENV_HINT,
    HUMAN_ONLY_MARK,
    LIST_ENTRY,
    MANUAL_HEADING,
    MID_EDIT_KINDS,
    MOVED_MARK,
    MOVED_TARGET,
    MOVING_BASE_DIFF,
    MOVING_BASE_DIFF_FIX,
    NO_AUTOMATED_CHECK,
    NOT_APPLICABLE,
    PATH_IN_BACKTICKS,
    PHASE_HEADING,
    PHASE_ID,
    PHASE_STATUS_LINE,
    PLAN_FILES_GLOB,
    PLANS_DIR,
    QUESTIONS_FILE_NAME,
    RESEARCH_FILE_NAME,
    RISK_MARK,
    SAME_AS_PHASE,
    SECTION_LEVELS,
    SESSION_RULING_OWNER,
    SPEC_FILE_NAME,
    STATUS_ITEM_START,
    SUCCESS_GROUP_HEADING,
    TICKET_KEY,
    TOP_LEVEL_BULLET,
    TOP_LEVEL_LIST_ITEM,
    NoCriteriaHeadingError,
    PlanFormatError,
    _collect_entry_paths,
    _duplicate_phase_failure,
    _duplicate_status_failure,
    _moved_without_target_failure,
    _open_phase_section,
    _phase_status_entry,
    _refuse_misworded_heading,
    _section_open_at_heading,
    automated_item_text,
    automated_verification_rows,
    deferred_verification_tag,
    deviation_records_move,
    file_entry_paths,
    gate_env,
    gate_env_text,
    manual_heading_step,
    manual_level_after,
    manual_line_step,
    manual_verification,
    moved_deviation_failure,
    moved_phases,
    moving_base_diff,
    named_paths,
    parse_plan,
    phase_at,
    phase_section,
    phase_spans,
    phase_status_entries,
    plain_verification_item_warnings,
    required_structure,
    runs_no_command,
    verification_list_items,
)


def gate_env_words_in(prompt_text):
    """The `NAME=value` words of the prompt's `gate-env:` line, as written, or []."""
    match = re.search(r"^gate-env:[ \t]*(.+)$", prompt_text, re.M)
    if not match:
        return []
    return [word.group(0) for word in script_utils.ENV_ASSIGNMENT.finditer(match.group(1))]


def plan_gate_env(root, plan_rel):
    """What `gate_env` reads from the plans under docs/plans/*/spec.md. A run whose own plan `plan_rel` (a path
    under root) is readable gets only that plan's names. A run with no readable plan takes a name the other plans set
    when they all give it the same value; a name they give different values is left out, since no plan says which
    one this run needs."""
    if plan_rel:
        own_assignments = own_plan_gate_env(root, plan_rel)
        if own_assignments is not None:
            return own_assignments

    return agreed_gate_env(root, plan_rel)


def own_plan_gate_env(root, plan_rel):
    """The run's own plan's assignments, the last one per name winning, or None when the plan cannot be read."""
    try:
        own_text = (root / plan_rel).read_text()
    except OSError:
        return None

    return script_utils.last_per_name(gate_env(own_text))


def agreed_gate_env(root, plan_rel):
    """The assignments of every plan but `plan_rel` whose name all those plans give the same value."""
    seen = {}
    for plan_path in sorted(root.glob(PLAN_FILES_GLOB)):
        if plan_rel and plan_path.resolve() == (root / plan_rel).resolve():
            continue
        try:
            assignments = gate_env(plan_path.read_text())
        except OSError:
            continue
        for assignment in assignments:
            seen.setdefault(assignment.split("=", 1)[0], set()).add(assignment)

    return [next(iter(variants)) for variants in seen.values() if len(variants) == 1]


CLOSE_PASS_SKILL = "/close-branch"
CLOSING_TITLE_END = r"\b(?!\s*\w)"
CLOSING_PHASES = [
    (re.compile(r"^Refactor pass" + CLOSING_TITLE_END, re.I), "/refactor +deep"),
    (re.compile(r"^Test audit" + CLOSING_TITLE_END, re.I), "/test-audit"),
    (re.compile(r"^Verify pass" + CLOSING_TITLE_END, re.I), "/close-branch verify"),
    (re.compile(r"^Recap" + CLOSING_TITLE_END, re.I), CLOSE_PASS_SKILL),
    (re.compile(r"^Close pass" + CLOSING_TITLE_END, re.I), CLOSE_PASS_SKILL),
]


def closing_skill(title):
    """The skill a closing phase's title names (`Verify pass` is labelled `/close-branch verify`), or None otherwise."""
    return next((skill for pattern, skill in CLOSING_PHASES if pattern.search(title)), None)


def cited_phases(plan_lines, phase_id, phase_text):
    """(id, start, end) of each other phase that the phase text reuses with 'same as Phase N', directly or through
    another cited phase's own citation, start 1-based."""
    cited = []
    seen = {phase_id}
    pending = [phase_text]
    while pending:
        for cited_id, section in _unseen_cited_sections(plan_lines, pending.pop(), seen):
            cited.append((cited_id, section["start"] + 1, section["end"]))
            pending.append("\n".join(plan_lines[section["start"] : section["end"]]))
    return cited


def _unseen_cited_sections(plan_lines, text, seen):
    """(id, section) for each phase the text cites that has a section and is not in `seen`, which gains its id."""
    sections = []
    for match in SAME_AS_PHASE.finditer(text):
        cited_id = match.group(1)
        section = phase_section(plan_lines, cited_id)
        if section is None or cited_id in seen:
            continue
        seen.add(cited_id)
        sections.append((cited_id, section))
    return sections


def parse_plan_with_closing_phases(plan_lines):
    """parse_plan with the closing phases recognised by their titles."""
    return parse_plan(plan_lines, closing_skill)


def phase_is_done(plan_path, number):
    """Whether the plan's `## Phase Status` marks phase `number` done. Raises OSError or PlanFormatError when the plan
    cannot be read."""
    plan_lines = plan_file_of(plan_path).read_text().splitlines()
    entries = parse_plan_with_closing_phases(plan_lines)["entries"]
    return any(entry["number"] == number and entry["done"] for entry in entries)


def phase_text(plan_lines, number):
    """The text of the phase's section, or None when the plan has no section for it."""
    section = phase_section(plan_lines, number)
    if section is None:
        return None
    return "\n".join(plan_lines[section["start"] : section["end"]])


def phase_line_range(plan_lines, number):
    """(first, last) line numbers from 1 of the phase's section, or None when the plan has no section for it."""
    section = phase_section(plan_lines, number)
    if section is None:
        return None
    return section["start"] + 1, section["end"]


def repo_root_for_plan(plan):
    """Worktree owning a plan, including plans under its retired git-dir plan root."""
    folder = pathlib.Path(plan).parent.resolve()
    top = script_utils.repo_root(folder)
    if top is not None:
        return top.resolve()
    for legacy_root in (folder, *folder.parents):
        if legacy_root.name != "claude-plans":
            continue
        git_dir = legacy_root.parent
        gitdir_file = git_dir / "gitdir"
        if gitdir_file.is_file():
            git_file = git_dir / gitdir_file.read_text().strip()
            candidate = git_file.resolve().parent
        else:
            candidate = git_dir.parent
        if script_utils.git_output(candidate, "rev-parse", "--absolute-git-dir") == str(git_dir):
            return script_utils.repo_root(candidate)
    return None


def plan_folder(plan):
    """The repo-relative folder that holds the plan and its supporting files, ending in `/`. "" when there is no plan
    or the plan does not sit in a folder of its own under PLANS_DIR: no folder is the plan's own then."""
    if not plan:
        return ""
    folder = f"{pathlib.PurePosixPath(plan).parent}/"
    if not folder.startswith(PLANS_DIR) or folder == PLANS_DIR:
        return ""
    return folder


def plan_folder_exclude(plan):
    """The git pathspec that leaves the plan's folder out of a repo-root `git diff`, or "" with no plan folder."""
    folder = plan_folder(plan)
    if not folder:
        return ""
    return f":(exclude){folder}"


def append_deviation(plan_path, entry):
    """Add the entry lines at the end of the plan's `## Plan Deviations` section, creating the section before
    `## References` (or at the end) when the plan has none. A plan folder stands for the plan file inside it; a folder
    with no plan file raises PlanFormatError."""
    plan_path = plan_file_of(plan_path)
    lines = plan_path.read_text().split("\n")
    sections = script_utils.top_level_sections(lines)
    existing = next((i for i in sections if lines[i].strip() == "## Plan Deviations"), None)
    if existing is not None:
        end = next((i for i in sections if i > existing), len(lines))
        lines[end:end] = [*entry, ""]
    else:
        references = next((i for i in sections if lines[i].strip() == "## References"), len(lines))
        lines[references:references] = ["## Plan Deviations", "", *entry, ""]
    script_utils.write_text_atomically(plan_path, "\n".join(lines))


USER_RULING = "user"
SESSION_RULING = "session"
PLAN_CHECK_OWNER_COMMAND = "python3 ~/.claude/scripts/code/plan_check.py owner <plan>"


def is_ruling_by(by):
    """True when a `--by` value names who ruled: the user or the session."""
    return by in (USER_RULING, SESSION_RULING)


def ruling_deviation(phase, decision, owner, ruled_at, ruling_words, disagreement):
    """The `## Plan Deviations` entry lines for one plan-impact ruling. `ruled_at` is "YYYY-MM-DD HH:MM"; a phase of
    None leaves the phase out of the entry's first line."""
    ruled_on = ruled_at.split()[0]
    dated = f"- {ruled_on} (Phase {phase})" if phase is not None else f"- {ruled_on}"
    ruling_line = " ".join(ruling_words.split())
    entry = [
        f"{dated}: {decision}. Ruled by {owner} at {ruled_at}.",
        "",
        f"{DEVIATION_RULING_PREFIX}{ruling_line}",
        "",
        "  The disagreement:",
    ]
    entry += ["  " + line for line in disagreement.splitlines()]
    return entry


def plan_failure_rows(plan, plan_name):
    return [f"{plan_name}:{f['line']}: {f['kind']}: {f['detail']}" for f in plan["failures"]]


def manual_format_message(error, resume_line=""):
    message = (
        "The plan's Manual Verification section does not parse. Do not mark the phase done. Report to the "
        f"user and stop:\n{error}"
    )
    return message + ("\n" + resume_line if resume_line else "")


def manual_format_failure(plan_lines, plan_name, resume_line=""):
    """The stop message for a Manual Verification section the grammar does not parse, or None when all parse."""
    try:
        manual_verification("\n".join(plan_lines), plan_name)
    except PlanFormatError as error:
        return manual_format_message(error, resume_line)
    return None


# Acceptance-criteria cross-references. spec.md is written before acceptance-criteria.md, so a bare `AC<n>` in the spec
# can only be the ticket's numbering, while the criteria file numbers its own. A bare `AC<n>` must therefore name
# AC n of the criteria file (the spec line shares at least two content words with it); a reference to the
# ticket's number is written "ticket AC<n>". `AC` is upper case and stands alone: `ac3-evidence.md` and
# `test_ac1_x` are names, not references.


def ac_quotes(text, backticks=True):
    """The inner text of each quoted span of `text` (double quotes, curly quotes, backticks), in order and without
    repeats. A backtick span counts only when its inner text holds whitespace, and never when `backticks` is
    false; an empty or blank span is skipped."""
    spans = []
    for match in message_text.QUOTED_SPAN.finditer(text):
        span = match.group()
        inner = span[1:-1]
        if not inner.strip():
            continue
        if span.startswith("`") and not backticks:
            continue
        if span.startswith("`") and not any(char.isspace() for char in inner):
            continue
        if inner not in spans:
            spans.append(inner)
    return spans


def plan_ac_quotes(plan_path):
    """{span: [labels]} for the quoted spans of the criteria beside the plan: `AC<n>` for each AC of its
    acceptance-criteria.md and `Ticket #n` for each AC of the ticket beside it. A missing file, and a ticket
    with no criteria heading, add nothing. Any other PlanFormatError propagates, its message starting with the file's
    full path and the line (a file that is not UTF-8 has no line); an OSError propagates naming its file."""
    plan_folder = PlanFolder.of(plan_path)
    labelled = []
    if plan_folder.criteria is not None:
        criteria_text = plan_folder.criteria_text
        criteria = criteria_by_id(criteria_text, name=str(plan_folder.criteria))
        labelled += list(criteria.items())
    if plan_folder.ticket is not None:
        labelled += _ticket_labelled_texts(plan_folder)
    quotes = {}
    for label, text in labelled:
        for span in ac_quotes(text):
            quotes.setdefault(span, [])
            if label not in quotes[span]:
                quotes[span].append(label)
    return quotes


def _ticket_labelled_texts(plan_folder):
    """[(label, text)] of the ticket's criteria, or [] for a ticket with no criteria heading."""
    ticket_text = plan_folder.ticket_text
    try:
        items = ticket_criteria(ticket_text, name=str(plan_folder.ticket))
    except NoCriteriaHeadingError:
        return []
    return [(item["label"], item["text"]) for item in items]


def missing_criteria_failure(spec_path):
    """The one row for a spec with an Acceptance Criteria section whose acceptance-criteria.md beside it is missing
    or empty, else None. Run by `plan check --final` and by `/code` start; plain `plan check` skips it because the
    criteria file is written after the spec."""
    spec_lines = read_utf8(spec_path).splitlines()
    has_criteria_section = any(ACCEPTANCE_HEADING.match(line) for line in spec_lines)
    if not has_criteria_section:
        return None

    plan_folder = PlanFolder.of(spec_path)
    criteria_path = plan_folder.criteria_path
    criteria_text = plan_folder.criteria_text
    if criteria_text and criteria_text.strip():
        return criteria_file_failure(criteria_text, str(criteria_path))
    return (
        f"{criteria_path}: missing or empty, and the spec has an Acceptance Criteria section. The spec-criteria "
        "step never ran: dispatch spec-criteria (eng-spec Phase 6, step 17), never write the file yourself."
    )


def spec_ac_failures(spec_path, rewords_ruled=False):
    """The finalization rows for a file named spec.md: the ac_reference_failures rows read against the
    acceptance-criteria.md beside it (a missing file is None) and the ac_drift_failures rows against the ticket beside
    it (checked only when both the ticket and the criteria file exist). Any other file name gives []. A criteria file
    with a repeated id gives its one error row. A ticket with no criteria heading is not checked for drift.
    `rewords_ruled` is passed on to ac_drift_failures."""
    if spec_path.name != SPEC_FILE_NAME:
        return []
    spec_text = read_utf8(spec_path)
    failures = []
    plan_folder = PlanFolder.of(spec_path)
    criteria_path = plan_folder.criteria_path
    criteria_text = plan_folder.criteria_text
    try:
        ticket_path = plan_folder.ticket
        failures += ac_reference_failures(spec_text, criteria_text, str(spec_path), str(criteria_path))
        if criteria_text is not None and ticket_path is not None:
            owner = plan_folder.owner()["owner"]
            failures += ac_drift_failures(
                plan_folder.ticket_text,
                criteria_text,
                spec_text,
                str(ticket_path),
                str(criteria_path),
                owner,
                rewords_ruled,
            )
    except PlanFormatError as error:
        failures.append(str(error))
    return failures


def ac_reference_failures(spec_text, criteria_text, spec_name=SPEC_FILE_NAME, criteria_name=CRITERIA_FILE_NAME):
    """One `name:line: message` string for each bare `AC<n>` in the spec that does not name AC n of the
    criteria file. `criteria_text` None means the criteria file does not exist, so every bare reference fails. A
    reference written `ticket AC<n>` is never checked. Fenced blocks are skipped. The line holding the reference, and
    the line after it, must share at least MIN_SHARED_WORDS content words with the AC."""
    criteria = criteria_by_id(criteria_text, criteria_name) if criteria_text is not None else {}
    lines = spec_text.splitlines()
    fenced = script_utils.fenced_line_indexes(lines)
    failures = []
    for index, criterion_id in _bare_references(lines, fenced):
        window = " ".join(lines[index : index + 2])
        nearby = content_words(window)
        where = f"{spec_name}:{index + 1}:"
        failure = _ac_reference_failure(criterion_id, where, criteria, criteria_name, nearby)
        if failure:
            failures.append(failure)
    return failures


def _bare_references(lines, fenced):
    """(line index, "AC<n>") for each bare `AC<n>` outside fenced blocks, in file order; `ticket AC<n>` is left out."""
    references = []
    for index, line in enumerate(lines):
        if index in fenced:
            continue
        references += [(index, criterion_id) for criterion_id in criterion_ids_in(line)]
    return references


__all__ = [
    "ACCEPTANCE_HEADING",
    "AC_HEADING",
    "AC_HEADING_LOOSE",
    "AC_REFERENCE",
    "AC_STOP_WORDS",
    "AC_TOKEN",
    "AGENT_RUN_TAG",
    "AGENT_VERIFIED_MARK",
    "AUTOMATED_HEADING",
    "AUTOMATED_HEADING_LINE",
    "AUTOMATED_ITEM",
    "AUTOMATED_ITEM_BOX",
    "COMMENTS_FIELD",
    "COMMENTS_HEADING",
    "COMMENT_LABEL",
    "CONTENT_WORD",
    "CRITERIA_FILE_NAME",
    "CRITERIA_HEADING_NAMES",
    "CRITERIA_OWNER_PLAN",
    "CRITERIA_OWNER_RULES",
    "CRITERIA_OWNER_SESSION",
    "CRITERIA_OWNER_USER",
    "CRITERION_LINE",
    "DECISION_LOG_NAME",
    "DEFERRED_TAG_NAMES",
    "DEFERRED_VERIFICATION",
    "DEVIATIONS_HEADING",
    "DEVIATION_RULING_PREFIX",
    "DONE_WHEN",
    "DONE_WHEN_HEADING",
    "FILE_ENTRY",
    "FOREIGN_START",
    "GATE_CLAUSE",
    "GATE_ENV_HINT",
    "HUMAN_ONLY_MARK",
    "ID_LINE",
    "ID_SPAN",
    "ID_START",
    "ISSUE_SOURCE_FORM",
    "ISSUE_URL_PREFIX",
    "ISSUE_URL_REF",
    "LISTITEM",
    "LIST_ENTRY",
    "MANUAL_HEADING",
    "MARKDOWN_MARKS",
    "MID_EDIT_KINDS",
    "MIN_SHARED_WORDS",
    "MOVED_MARK",
    "MOVED_TARGET",
    "MOVING_BASE_DIFF",
    "MOVING_BASE_DIFF_FIX",
    "NOT_APPLICABLE",
    "NO_AUTOMATED_CHECK",
    "NO_COMMENTS",
    "PATH_IN_BACKTICKS",
    "PHASE_HEADING",
    "PHASE_ID",
    "PHASE_STATUS_LINE",
    "PLANS_DIR",
    "PLAN_FILES_GLOB",
    "PLAN_FILE_NAMES",
    "PLAN_GLOB",
    "PLAN_NAMES_TEXT",
    "PLAN_ONLY_PLAN_NAME",
    "PLAN_OWNER_RULE_CONDITION",
    "PROSE_CRITERIA_FIX",
    "QUESTIONS_FILE_NAME",
    "RESEARCH_FILE_NAME",
    "RISK_MARK",
    "SAME_AS_PHASE",
    "SECTION_LEVELS",
    "SESSION_RULING_MARK",
    "SESSION_RULING_OWNER",
    "SIGN_OFF",
    "SOURCE_LINE",
    "SPEC_FILE_NAME",
    "STATUS_ITEM_START",
    "SUCCESS_GROUP_HEADING",
    "TEST_STRATEGY_HEADING",
    "TICKET_FILE_NAME",
    "TICKET_KEY",
    "TOP_LEVEL_BULLET",
    "TOP_LEVEL_LIST_ITEM",
    "NoCriteriaHeadingError",
    "PlanFolder",
    "PlanFormatError",
    "_ac_reference_failure",
    "_collect_entry_paths",
    "_duplicate_phase_failure",
    "_duplicate_status_failure",
    "_fold_item_line",
    "_moved_without_target_failure",
    "_open_phase_section",
    "_phase_status_entry",
    "_refuse_misworded_heading",
    "_section_open_at_heading",
    "ac_drift_failures",
    "automated_item_text",
    "automated_verification_rows",
    "comment_entries",
    "content_words",
    "criteria_by_id",
    "criteria_file_failure",
    "criteria_owner",
    "criteria_section_items",
    "criteria_sections",
    "criterion_id_order",
    "criterion_ids_in",
    "deferred_verification_tag",
    "deviation_records_move",
    "draft_criteria_step",
    "field_comment_texts",
    "file_entry_paths",
    "find_plan_in_dir",
    "gate_env",
    "gate_env_text",
    "heading_level",
    "issue_source_lines",
    "issue_source_text",
    "issue_url",
    "labelled_ticket_criteria",
    "lift_done_when",
    "manual_heading_step",
    "manual_level_after",
    "manual_line_step",
    "manual_verification",
    "moved_deviation_failure",
    "moved_phases",
    "moving_base_diff",
    "named_paths",
    "names_ticket_criterion",
    "no_criteria_message",
    "normalized_words",
    "owner_record",
    "paragraph_items",
    "parse_criteria_file",
    "parse_plan",
    "phase_at",
    "phase_section",
    "phase_spans",
    "phase_status_entries",
    "plain_verification_item_warnings",
    "plan_author_criteria_missing",
    "plan_criteria_owner",
    "plan_file_of",
    "required_structure",
    "run_criteria_entries",
    "runs_no_command",
    "section_body",
    "sign_off_names",
    "test_strategy_range",
    "test_strategy_section",
    "ticket_beside",
    "ticket_comments",
    "ticket_criteria",
    "ticket_label_pattern",
    "top_level_items",
    "unread_criterion_tokens",
    "verification_list_items",
]
