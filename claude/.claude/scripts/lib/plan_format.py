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

import datetime
import os
import pathlib
import re

import message_text
import script_utils
import session_registry
import source_text
from ask_outcome_words import RELAY_USAGE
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
    GENERATED_FORM,
    HUMAN_AUTHOR_PREFIX,
    ID_LINE,
    ID_SPAN,
    ID_START,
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
    QUEUE_ITEM_TYPE,
    QUEUE_SLUG_FORM,
    QUEUE_SOURCE_FORM,
    QUEUE_SOURCE_PREFIX,
    SESSION_RULING_MARK,
    SIGN_OFF,
    SOURCE_LINE,
    TEST_STRATEGY_HEADING,
    TICKET_FILE_NAME,
    _ac_reference_failure,
    _fold_item_line,
    ac_drift_failures,
    author_owner,
    comment_entries,
    content_words,
    criteria_by_id,
    criteria_file_failure,
    criteria_owner,
    criteria_section_items,
    criteria_sections,
    criterion_id_order,
    criterion_ids_in,
    field_comment_texts,
    find_plan_in_dir,
    heading_level,
    home_queue_prefix,
    is_queue_item_text,
    named_queue_items,
    names_ticket_criterion,
    no_criteria_message,
    normalized_words,
    owner_record,
    paragraph_items,
    parse_criteria_file,
    plan_author_criteria_missing,
    plan_criteria_owner,
    plan_file_of,
    queue_item_author,
    queue_path_mentions,
    queue_source_lines,
    queue_source_path,
    queue_sources_owner,
    queue_text_author,
    section_body,
    sign_off_names,
    test_strategy_range,
    test_strategy_section,
    ticket_beside,
    ticket_comments,
    ticket_criteria,
    ticket_label_pattern,
    tilde_queue_path,
    top_level_items,
    unread_criterion_tokens,
)
from plan_sections import (
    AC_CHANGE_CLAUSE,
    AC_CHANGE_LINE,
    ACCEPTANCE_HEADING,
    AGENT_RUN_TAG,
    AGENT_VERIFIED_MARK,
    AUTOMATED_HEADING,
    AUTOMATED_ITEM,
    AUTOMATED_ITEM_BOX,
    BELOW_CRITERIA_RULING,
    DEFERRED_TAG_NAMES,
    DEFERRED_VERIFICATION,
    DEVIATION_RULING_PREFIX,
    DEVIATIONS_HEADING,
    FILE_ENTRY,
    FOREIGN_START,
    GATE_CLAUSE,
    GATE_ENV_HINT,
    HUMAN_ONLY_MARK,
    LINE_RANGE,
    LIST_ENTRY,
    MANUAL_HEADING,
    MID_EDIT_KINDS,
    MOVED_MARK,
    MOVED_TARGET,
    MOVING_BASE_DIFF,
    MOVING_BASE_DIFF_FIX,
    NO_AUTOMATED_CHECK,
    NO_CAUSE_LINE,
    NONE_ANSWER,
    NONE_WITH_EXCEPTION,
    NOT_APPLICABLE,
    OTHER_ANSWER,
    PATH_IN_BACKTICKS,
    PHASE_HEADING,
    PHASE_ID,
    PHASE_STATUS_LINE,
    PLAN_CAUSE,
    PLAN_CHANGE_MARK,
    PLAN_FILES_GLOB,
    PLAN_IMPACT_BLOCK_HEADER,
    PLAN_IMPACT_CAUSE,
    PLAN_IMPACT_CAUSES,
    PLAN_IMPACT_HEADER_WORD,
    PLAN_IMPACT_OPENING,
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
    TOOLKIT_CAUSE,
    TOP_LEVEL_BULLET,
    TOP_LEVEL_LIST_ITEM,
    NoCriteriaHeadingError,
    PlanFormatError,
    _collect_entry_paths,
    _duplicate_phase_failure,
    _duplicate_status_failure,
    _is_automated_heading,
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
            pending.append("\n".join(plan_lines[section["start"]:section["end"]]))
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


def phase_text(plan_lines, number):
    """The text of the phase's section, or None when the plan has no section for it."""
    section = phase_section(plan_lines, number)
    if section is None:
        return None
    return "\n".join(plan_lines[section["start"]:section["end"]])


def phase_line_range(plan_lines, number):
    """(first, last) line numbers from 1 of the phase's section, or None when the plan has no section for it."""
    section = phase_section(plan_lines, number)
    if section is None:
        return None
    return section["start"] + 1, section["end"]


def plan_folder(plan):
    """The repo-relative folder that holds the plan and its supporting files, ending in `/`. "" when there is no plan
    or the plan does not sit in a folder of its own under PLANS_DIR: no folder is the plan's own then."""
    if not plan:
        return ""
    folder = f"{pathlib.PurePosixPath(plan).parent}/"
    if not folder.startswith(PLANS_DIR) or folder == PLANS_DIR:
        return ""
    return folder


def outside_plan_folder(files, plan):
    """`files` (a {path: entry} mapping or a list of paths) with the paths under the plan's folder left out, in the
    same shape."""
    folder = plan_folder(plan)
    if not folder:
        return files
    in_folder = [path for path in files if script_utils.path_is_under(path, folder)]
    return script_utils.without_paths(files, in_folder)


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


def changes_acceptance_criteria(impact):
    """False only when each PLAN-IMPACT in impact says `acceptance_criteria: none`. A PLAN-IMPACT with no such line
    counts as an AC change, so the user is asked."""
    answers = [match.group(1).strip(" \t.`*_").lower() for match in AC_CHANGE_LINE.finditer(impact)]
    openings = PLAN_IMPACT_OPENING.findall(impact)
    impacts = max(1, len(openings))
    return len(answers) < impacts or any(answer != "none" for answer in answers)


def criteria_ids(text, answers_only=False):
    """The criterion ids (`AC<n>`) the text names: those on its `acceptance_criteria:` lines, else every id in it. A
    text whose only answer lines say `none` names none; another answer line that names an id still names it. With
    `answers_only`, a text with no `acceptance_criteria:` line names none."""
    answers = [match.group(1) for match in AC_CHANGE_LINE.finditer(text)]
    scanned = answers
    if not answers and not answers_only:
        scanned = [text]
    ids = set()
    for part in scanned:
        ids.update(criterion_ids_in(part))
    return frozenset(ids)


def plan_impact_cause(block, missing=PLAN_CAUSE):
    """The block's `cause:` value, lowercased; `missing` when the block has no cause key. A value outside
    PLAN_IMPACT_CAUSES comes back lowercased, for the caller to refuse."""
    match = PLAN_IMPACT_CAUSE.search(block)
    if not match:
        return missing
    return match.group(1).strip().lower()


def block_must_name_cause(block):
    """True for a readable PLAN-IMPACT block (header line, then its lines). A report that only says `PLAN-IMPACT: yes`
    has no block to read, so it has no cause to name."""
    return block.startswith(PLAN_IMPACT_BLOCK_HEADER)


def stopping_plan_impact_cause(blocks, cause_required=False):
    """The one cause for several PLAN-IMPACT blocks, each read on its own so no block borrows another's line: the
    first block whose cause is not `plan` (`toolkit`, a missing `cause:` line, or a cause that does not parse), else
    `plan`. The cause comes back lowercased (cause_stop words it). With
    `cause_required` a readable block with no cause key carries NO_CAUSE_LINE, which survives a packet field that
    reads an empty cause as `plan`."""
    for block in blocks:
        required = cause_required and block_must_name_cause(block)
        missing_cause = NO_CAUSE_LINE if required else PLAN_CAUSE
        cause = plan_impact_cause(block, missing=missing_cause)
        if cause_stop(cause):
            return cause or NO_CAUSE_LINE
    return PLAN_CAUSE


def cause_stop(cause):
    """The words for a cause that is not `plan`: `toolkit`, a missing `cause:` line, or a cause that does not parse.
    None for `plan`, which goes on to the plan rewrite."""
    if cause == TOOLKIT_CAUSE:
        return "reported a toolkit gate or script fault with nothing wrong in the plan. Fix the toolkit, not the plan"
    if not cause or cause == NO_CAUSE_LINE:
        return f"wrote a PLAN-IMPACT with no `cause:` line: the cause is {' or '.join(PLAN_IMPACT_CAUSES)}"
    if cause not in PLAN_IMPACT_CAUSES:
        return (f"wrote a PLAN-IMPACT `cause: {cause}` that does not parse: the cause is "
                f"{' or '.join(PLAN_IMPACT_CAUSES)}")
    return None


def below_criteria_summary(impact):
    """What the plan assumed and what the code does, on one line."""
    without_marks = PLAN_IMPACT_HEADER_WORD.sub(" ", impact)
    disagreement = AC_CHANGE_CLAUSE.sub(" ", without_marks)
    return script_utils.one_line(disagreement, limit=400).strip(" ;,—-")


def below_criteria_ruling(impact):
    """The ruling for a plan change that changes no acceptance criterion, with its summary."""
    return f"{BELOW_CRITERIA_RULING} {below_criteria_summary(impact)}"


USER_RULING = "user"
SESSION_RULING = "session"


def session_ruling_owner(session_id=None):
    """Who a session ruling is signed by: the live session's name with `(the session, not the user)` when the
    session registry names it, else `the session, not the user`."""
    current_id = os.environ.get("CLAUDE_CODE_SESSION_ID", "") if session_id is None else session_id
    if current_id:
        live_name = session_registry.session_display_name(current_id)
        if live_name:
            return f"session {live_name} ({SESSION_RULING_OWNER})"
    return SESSION_RULING_OWNER


def ruling_owner(repo_dir, by):
    """Who a plan-impact ruling is signed by: the git user name for `--by user`, the session otherwise."""
    if by != USER_RULING:
        return session_ruling_owner()
    return script_utils.git_output(repo_dir, "config", "user.name") or "the user"


PLAN_IMPACT_OPTIONS = ["Adopt plan change", "Keep plan as written", "Discuss"]
ADOPT_DECISION = "adopt"
KEEP_DECISION = "keep"
DISCUSS_DECISION = "discuss"
DECISION_WORDS = {ADOPT_DECISION: PLAN_IMPACT_OPTIONS[0], KEEP_DECISION: PLAN_IMPACT_OPTIONS[1],
                  DISCUSS_DECISION: PLAN_IMPACT_OPTIONS[2]}
PLAN_CHECK_OWNER_COMMAND = "python3 ~/.claude/scripts/code/plan_check.py owner <plan>"
DECIDE_BY_NOTE = ("If the user told you to make the call, pass `--by user` and state the decision in --ruling in "
                  "your own words, never the user's; "
                  "pass `--by session` only when you rule without asking and "
                  f"`{PLAN_CHECK_OWNER_COMMAND}` names `session` or `plan`, and for `plan` only while "
                  f"{PLAN_OWNER_RULE_CONDITION}. A user ruling another session relays: `--by user {RELAY_USAGE}`, "
                  "verified against that session's transcript.")
PLAN_ARG_STEM = "--plan <the plan path"
PLAN_ARG_WHEN_NAMED = "when the handoff names one"
PLAN_ARG_NOTE = f"{PLAN_ARG_STEM}, {PLAN_ARG_WHEN_NAMED}>"  # a `--by user` line
SESSION_PLAN_ARG_NOTE = f"{PLAN_ARG_STEM}>"  # a `--by session` line: the criteria owner is read from the plan
ANY_PLAN_ARG_NOTE = f"{PLAN_ARG_STEM}: required with --by session, else {PLAN_ARG_WHEN_NAMED}>"
DECIDE_USAGE = (f'decide <adopt|keep> --by <user|session> --ruling "<the decision in one line>" '
                f"{ANY_PLAN_ARG_NOTE}")


def is_ruling_by(by):
    """True when a `--by` value names who ruled: the user or the session."""
    return by in (USER_RULING, SESSION_RULING)


def ruled_at_now():
    """The current time in the "YYYY-MM-DD HH:MM" form `ruling_deviation` takes."""
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M")


def ruling_deviation(phase, decision, owner, ruled_at, ruling_words, disagreement):
    """The `## Plan Deviations` entry lines for one plan-impact ruling. `ruled_at` is "YYYY-MM-DD HH:MM"; a phase of
    None leaves the phase out of the entry's first line."""
    ruled_on = ruled_at.split()[0]
    dated = f"- {ruled_on} (Phase {phase})" if phase is not None else f"- {ruled_on}"
    ruling_line = " ".join(ruling_words.split())
    entry = [f"{dated}: {decision}. Ruled by {owner} at {ruled_at}.", "", f"{DEVIATION_RULING_PREFIX}{ruling_line}",
             "", "  The disagreement:"]
    entry += ["  " + line for line in disagreement.splitlines()]
    return entry


CARRIED_FINDINGS_KEY = "carried-findings:"
RESOLVED_BLOCK_PATTERN = r"^[ \t>*`-]*RESOLVED:"
RESOLVED_BLOCK_LINE = re.compile(RESOLVED_BLOCK_PATTERN)
# The PLAN-IMPACT label inside a line of the block a RESOLVED: line settles: bold or backticked or plain, after an
# optional location prefix such as `path:14 [docs] — `. The text after the label is the impact text.
RESOLVED_IMPACT_HEADER = re.compile(r"PLAN-IMPACT[*`_]*:[*`_]*")
RESOLVED_RULING_LINE = re.compile(
    rf"^[ \t>*`-]*(?i:plan_impact):[ \t]*RESOLVED\b|{RESOLVED_BLOCK_PATTERN}")


def ruled_impact_text(lines, index, indent):
    """The PLAN-IMPACT text under the RESOLVED: line at `index`, or None when the block holds no PLAN-IMPACT label.
    The block ends at a line indented less than the RESOLVED: line or at a carried-findings: line."""
    block = []
    for later in lines[index + 1:]:
        if not later.strip():
            continue
        if source_text.indent_of(later) < indent or later.strip().startswith(CARRIED_FINDINGS_KEY):
            break
        block.append(later.strip())
    for position, entry in enumerate(block):
        header = RESOLVED_IMPACT_HEADER.search(entry)
        if header:
            header_rest = entry[header.end():].strip()
            return " ".join(filter(None, [header_rest, *block[position + 1:]]))
    return None


def _ruled_impact_texts(lines, index, indent):
    """The PLAN-IMPACT text under the RESOLVED: line as a one-item list, or [] when the block holds none."""
    impact_text = ruled_impact_text(lines, index, indent)
    if impact_text is None:
        return []
    return [impact_text]


def resolved_plan_texts(handoff):
    """The texts a handoff with a ruling names as settled: the ruling line (the one-line `plan_impact: RESOLVED` form
    or the `RESOLVED:` line of the `plan_impact: |` block), the PLAN-IMPACT block that follows the `RESOLVED:` line,
    and each carried finding. Empty when the handoff holds no ruling."""
    lines = handoff.splitlines()
    texts = []
    ruled = False
    for index, line in enumerate(lines):
        stripped = line.strip()
        indent = source_text.indent_of(line)
        if RESOLVED_RULING_LINE.match(line):
            ruled = True
            texts.append(stripped)
        if RESOLVED_BLOCK_LINE.match(line):
            texts += _ruled_impact_texts(lines, index, indent)
        elif stripped.startswith(CARRIED_FINDINGS_KEY):
            texts += _carried_finding_texts(lines, index, indent)
    return texts if ruled else []


def _carried_finding_texts(lines, index, indent):
    """The `- ` entries under the carried-findings: line at `index`, without the dash. They end at a line indented no
    deeper than that line."""
    following = []
    for later in lines[index + 1:]:
        if later.strip() and source_text.indent_of(later) <= indent:
            break
        following.append(later.strip())
    return [entry[2:] for entry in following if entry.startswith("- ")]


def plan_failure_rows(plan, plan_name):
    return [f"{plan_name}:{f['line']}: {f['kind']}: {f['detail']}" for f in plan["failures"]]


def manual_format_message(error, resume_line=""):
    message = ("The plan's Manual Verification section does not parse. Do not mark the phase done. Report to the "
               f"user and stop:\n{error}")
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
# criterion n of the criteria file (the spec line shares at least two content words with it); a reference to the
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


def _read_utf8(file_path):
    """The text of the file. A file that is not UTF-8 raises a PlanFormatError whose message starts with its full
    path; an OSError propagates naming its file."""
    try:
        return file_path.read_text()
    except UnicodeDecodeError as error:
        raise PlanFormatError(f"{file_path}: not UTF-8 ({error.reason} at byte {error.start})") from error


def plan_ac_quotes(plan_path):
    """{span: [labels]} for the quoted spans of the criteria beside the plan: `AC<n>` for each criterion of its
    acceptance-criteria.md and `Ticket #n` for each criterion of the ticket beside it. A missing file, and a ticket
    with no criteria heading, add nothing. Any other PlanFormatError propagates, its message starting with the file's
    full path and the line (a file that is not UTF-8 has no line); an OSError propagates naming its file."""
    plan_path = pathlib.Path(plan_path)
    labelled = []
    criteria_path = plan_path.parent / CRITERIA_FILE_NAME
    if criteria_path.is_file():
        criteria = criteria_by_id(_read_utf8(criteria_path), name=str(criteria_path))
        labelled += list(criteria.items())
    ticket_path = ticket_beside(plan_path)
    if ticket_path is not None:
        labelled += _ticket_labelled_texts(ticket_path)
    quotes = {}
    for label, text in labelled:
        for span in ac_quotes(text):
            quotes.setdefault(span, [])
            if label not in quotes[span]:
                quotes[span].append(label)
    return quotes


def _ticket_labelled_texts(ticket_path):
    """[(label, text)] of the ticket's criteria, or [] for a ticket with no criteria heading."""
    try:
        items = ticket_criteria(_read_utf8(ticket_path), name=str(ticket_path))
    except NoCriteriaHeadingError:
        return []
    return [(item["label"], item["text"]) for item in items]




def missing_criteria_failure(spec_path):
    """The one row for a spec with an Acceptance Criteria section whose acceptance-criteria.md beside it is missing
    or empty, else None. Run by `plan check --final` and by `/code` start; plain `plan check` skips it because the
    criteria file is written after the spec."""
    has_criteria_section = any(ACCEPTANCE_HEADING.match(line) for line in spec_path.read_text().splitlines())
    if not has_criteria_section:
        return None

    criteria_path = spec_path.with_name(CRITERIA_FILE_NAME)
    if criteria_path.is_file() and criteria_path.read_text().strip():
        return criteria_file_failure(criteria_path.read_text(), str(criteria_path))
    return (f"{criteria_path}: missing or empty, and the spec has an Acceptance Criteria section. The spec-criteria "
            "step never ran: dispatch spec-criteria (eng-spec Phase 6, step 17), never write the file yourself.")


def spec_ac_failures(spec_path, rewords_ruled=False):
    """The finalization rows for a file named spec.md: the ac_reference_failures rows read against the
    acceptance-criteria.md beside it (a missing file is None) and the ac_drift_failures rows against the ticket beside
    it (checked only when both the ticket and the criteria file exist). Any other file name gives []. A criteria file
    with a repeated id gives its one error row. A ticket with no criteria heading is not checked for drift.
    `rewords_ruled` is passed on to ac_drift_failures."""
    if spec_path.name != SPEC_FILE_NAME:
        return []
    spec_text = spec_path.read_text()
    failures = []
    criteria_path = spec_path.with_name(CRITERIA_FILE_NAME)
    criteria_text = criteria_path.read_text() if criteria_path.is_file() else None
    try:
        ticket_path = ticket_beside(spec_path)
        failures += ac_reference_failures(spec_text, criteria_text, str(spec_path), str(criteria_path))
        if criteria_text is not None and ticket_path is not None:
            owner = criteria_owner(ticket_path)["owner"]
            failures += ac_drift_failures(ticket_path.read_text(), criteria_text, spec_text, str(ticket_path),
                                          str(criteria_path), owner, rewords_ruled)
    except PlanFormatError as error:
        failures.append(str(error))
    return failures


def ac_reference_failures(spec_text, criteria_text, spec_name=SPEC_FILE_NAME, criteria_name=CRITERIA_FILE_NAME):
    """One `name:line: message` string for each bare `AC<n>` in the spec that does not name criterion n of the
    criteria file. `criteria_text` None means the criteria file does not exist, so every bare reference fails. A
    reference written `ticket AC<n>` is never checked. Fenced blocks are skipped. The line holding the reference, and
    the line after it, must share at least MIN_SHARED_WORDS content words with the criterion."""
    criteria = criteria_by_id(criteria_text, criteria_name) if criteria_text is not None else {}
    lines = spec_text.splitlines()
    fenced = script_utils.fenced_line_indexes(lines)
    failures = []
    for index, criterion_id in _bare_references(lines, fenced):
        window = " ".join(lines[index:index + 2])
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
    "AC_CHANGE_CLAUSE",
    "AC_CHANGE_LINE",
    "AC_HEADING",
    "AC_HEADING_LOOSE",
    "AC_REFERENCE",
    "AC_STOP_WORDS",
    "AC_TOKEN",
    "AGENT_RUN_TAG",
    "AGENT_VERIFIED_MARK",
    "AUTOMATED_HEADING",
    "AUTOMATED_ITEM",
    "AUTOMATED_ITEM_BOX",
    "BELOW_CRITERIA_RULING",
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
    "GENERATED_FORM",
    "HUMAN_AUTHOR_PREFIX",
    "HUMAN_ONLY_MARK",
    "ID_LINE",
    "ID_SPAN",
    "ID_START",
    "LINE_RANGE",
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
    "NONE_ANSWER",
    "NONE_WITH_EXCEPTION",
    "NOT_APPLICABLE",
    "NO_AUTOMATED_CHECK",
    "NO_CAUSE_LINE",
    "NO_COMMENTS",
    "OTHER_ANSWER",
    "PATH_IN_BACKTICKS",
    "PHASE_HEADING",
    "PHASE_ID",
    "PHASE_STATUS_LINE",
    "PLANS_DIR",
    "PLAN_CAUSE",
    "PLAN_CHANGE_MARK",
    "PLAN_FILES_GLOB",
    "PLAN_FILE_NAMES",
    "PLAN_GLOB",
    "PLAN_IMPACT_BLOCK_HEADER",
    "PLAN_IMPACT_CAUSE",
    "PLAN_IMPACT_CAUSES",
    "PLAN_IMPACT_HEADER_WORD",
    "PLAN_IMPACT_OPENING",
    "PLAN_NAMES_TEXT",
    "PLAN_ONLY_PLAN_NAME",
    "PLAN_OWNER_RULE_CONDITION",
    "PROSE_CRITERIA_FIX",
    "QUESTIONS_FILE_NAME",
    "QUEUE_ITEM_TYPE",
    "QUEUE_SLUG_FORM",
    "QUEUE_SOURCE_FORM",
    "QUEUE_SOURCE_PREFIX",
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
    "TOOLKIT_CAUSE",
    "TOP_LEVEL_BULLET",
    "TOP_LEVEL_LIST_ITEM",
    "NoCriteriaHeadingError",
    "PlanFormatError",
    "_ac_reference_failure",
    "_collect_entry_paths",
    "_duplicate_phase_failure",
    "_duplicate_status_failure",
    "_fold_item_line",
    "_is_automated_heading",
    "_moved_without_target_failure",
    "_open_phase_section",
    "_phase_status_entry",
    "_refuse_misworded_heading",
    "_section_open_at_heading",
    "ac_drift_failures",
    "author_owner",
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
    "field_comment_texts",
    "file_entry_paths",
    "find_plan_in_dir",
    "gate_env",
    "gate_env_text",
    "heading_level",
    "home_queue_prefix",
    "is_queue_item_text",
    "manual_heading_step",
    "manual_level_after",
    "manual_line_step",
    "manual_verification",
    "moved_deviation_failure",
    "moved_phases",
    "moving_base_diff",
    "named_paths",
    "named_queue_items",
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
    "queue_item_author",
    "queue_path_mentions",
    "queue_source_lines",
    "queue_source_path",
    "queue_sources_owner",
    "queue_text_author",
    "required_structure",
    "runs_no_command",
    "section_body",
    "sign_off_names",
    "test_strategy_range",
    "test_strategy_section",
    "ticket_beside",
    "ticket_comments",
    "ticket_criteria",
    "ticket_label_pattern",
    "tilde_queue_path",
    "top_level_items",
    "unread_criterion_tokens",
    "verification_list_items",
]

import facade_module
import plan_criteria
import plan_sections

facade_module.install_facade(globals(), (plan_sections, plan_criteria))
