"""review_loop_plan.py: the files a scripted review loop reviews, the lines its change adds, the lenses of its
reviewers, and the reviewer, fixer and ask-ruler prompt text."""
import json
import pathlib
from collections import Counter

import change_removal
import domain_language
import fix_churn
import harness_call
import numstat
import path_summary
import plan_format
import plan_impact
import review_row_vocab
import script_utils
import source_paths
import worktree_snapshot
from coder_report import SKIPPED_MARKER

LENS_SPLIT_MIN_LINES = 10
LENS_A = ("Own state and lifecycle: UI state while an action is pending, after close or cancel, and on re-open; "
          "stale async results arriving late; cache invalidation after writes. Trace each changed handler through "
          "every state it can be entered from.")
LENS_B = ("Own inputs and surfaces: edge inputs (empty, zero, huge, malformed, duplicate); layout, CSS and "
          "accessibility of every changed element; contracts with unchanged code the change reuses or sits next to. "
          "Read the whole enclosing function and every unchanged helper the change calls.")
BACKEND_LENS_A = ("Own callers, state and failure paths: state transitions across retries, partial writes, or "
                  "cancellation; stale async or cached results; error handling and resource cleanup. Trace each "
                  "changed handler or function through every caller and failure path it can be entered from.")
BACKEND_LENS_B = ("Own inputs, data and contracts: edge inputs (empty, zero, huge, malformed, duplicate); "
                  "data-shape, schema and boundary assumptions; contracts with unchanged code the change reuses "
                  "or sits next to. Read the whole enclosing function and every unchanged helper the change calls.")


def scope(repo):
    """{path: [added, status]} for the working tree against HEAD, untracked files included."""
    files = {}
    for path, change in worktree_snapshot.working_tree_changes(repo).items():
        status = change["code"].strip()
        files[path] = [change["added"], "??" if status == "??" else status[0]]
    return files


def base_scope(repo, base):
    """{path: [added, status]} for the working tree against the base commit, commits since it and untracked files
    included."""
    numstat_text = script_utils.git_output(repo, "diff", "--numstat", "-z", "--no-renames", base)
    status_text = script_utils.git_output(repo, "diff", "--name-status", "-z", "--no-renames", base)
    if numstat_text is None or status_text is None:
        raise RuntimeError(f"`git diff {base}` failed in {repo}")

    counts = numstat.changed_lines_by_path(numstat_text)
    fields = status_text.split("\0")
    files = {}
    for status, path in zip(fields[0::2], fields[1::2], strict=False):
        if path:
            files[path] = [counts.get(path, (0, 0))[0], status[0]]
    for path, entry in scope(repo).items():
        if entry[1] == "??":
            files[path] = entry
    return files


def changed_files_since(repo, start):
    """(files, origins, base) for the working tree against the commit `start`: the changed files, the rename origin of
    each, and the revision the lines are measured against. A HEAD still at `start`, or a `start` of None, diffs against
    HEAD with renames followed; a HEAD that moved diffs against `start` itself."""
    head = script_utils.head_commit(repo)
    if start is None or head == start:
        return scope(repo), worktree_snapshot.status_entries(repo)[1], "HEAD"
    return base_scope(repo, start), {}, start


def counted_texts(repo, paths):
    """{path: text of the file now} for each of `paths` that counts toward size; a missing file reads as empty."""
    texts = {}
    for path in paths:
        if not source_paths.counts_toward_size(path):
            continue

        target = pathlib.Path(repo) / path
        texts[path] = target.read_text(errors="replace") if target.is_file() else ""
    return texts


def lines_added_since(repo, changes):
    """{path: Counter of the source lines the working tree adds to the base of `changes`} (the result of
    `changed_files_since`), for the files that count toward size. A HEAD that moved diffs against the loop's start
    commit, so lines committed since then still count as added."""
    files, origins, base = changes

    added_by_file = {}
    for path, tree_text in counted_texts(repo, files).items():
        base_path = origins.get(path, path)
        base_text = script_utils.git_output(repo, "show", f"{base}:{base_path}") or ""
        added = change_removal.added_lines(base_text, tree_text, path)
        if added:
            added_by_file[path] = added
    return added_by_file


class ChangeUnderReview:
    """The lines the working tree adds when the loop starts, measured against the commit HEAD names then. The loop
    reads `removal` after every coder pass; a commit made while the loop runs leaves that base where it was."""

    def __init__(self, repo):
        self.repo = repo
        self.start = script_utils.head_commit(repo)
        changes = changed_files_since(repo, self.start)
        self.added = lines_added_since(repo, changes)
        self.start_texts = counted_texts(repo, changes[0])

    @classmethod
    def from_saved(cls, repo, start, added, start_texts):
        """The change as a loop measured it at its start and saved it, read back without measuring again."""
        change = cls.__new__(cls)
        change.repo = repo
        change.start = start
        change.added = added
        change.start_texts = start_texts
        return change

    def start_text(self, path):
        """The text `path` held when the loop started; a file the start commit lacks reads as empty."""
        before_text = self.start_texts.get(path)
        if before_text is not None:
            return before_text
        return script_utils.git_output(self.repo, "show", f"{self.start}:{path}") or ""

    def fix_line_changes(self, changes):
        """({path: Counter} of the source lines the tree holds now that it did not hold when the loop started,
        Counter of the source lines it held then and no longer holds, over all files)."""
        added_by_file = {}
        dropped = Counter()
        # A file a pass put back to the base drops out of the changed files, so the files of the start count too.
        files = changes[0].keys() | self.start_texts.keys()
        for path, now_text in counted_texts(self.repo, sorted(files)).items():
            before_text = self.start_text(path)
            dropped += change_removal.added_lines(now_text, before_text, path)
            added = change_removal.added_lines(before_text, now_text, path)
            if added:
                added_by_file[path] = added
        return added_by_file, dropped

    def removal(self):
        """Returns (removed, written). `removed` is {path: count} of the added lines the tree no longer adds.
        `written` is the number of those lines the fix passes wrote again as near copies, and is 0 while the raw
        removal is below the gutted threshold. A line a
        fix pass added to any file, even one that already held the same line, is kept. A line a pass moved
        unchanged, a rename included, is not a new line."""
        changes = changed_files_since(self.repo, self.start)
        now_added = lines_added_since(self.repo, changes)
        fix_added, dropped = self.fix_line_changes(changes)
        lost_by_file = change_removal.lost_lines_by_file(self.added, now_added, fix_added)
        removed = change_removal.lost_counts(lost_by_file)
        if not change_removal.is_gutted(self.added, removed):
            return removed, 0
        lost_lines = sum(lost_by_file.values(), Counter())
        all_fix_added = sum(fix_added.values(), Counter())
        written = all_fix_added - dropped
        return removed, change_removal.rewritten_count(lost_lines, written)


def lens_kind(paths):
    """`ui`, `backend` or `mixed`, read from the counted non-doc paths; with none, from every path."""
    deciding = [path for path in paths if source_paths.counts_toward_size(path) and not source_paths.is_doc_path(path)]
    deciding = deciding or paths
    kinds = {"ui" if source_paths.is_ui_path(path) else "backend" for path in deciding}
    if len(kinds) > 1:
        return "mixed"
    return kinds.pop()


def lenses_for_paths(paths):
    """The two code-reviewer lenses for `paths`, by their `lens_kind`. On a mixed diff each lens names the files of
    the smaller kind once, so every file gets its own kind's lens."""
    kind = lens_kind(paths)
    if kind == "backend":
        return BACKEND_LENS_A, BACKEND_LENS_B
    if kind == "ui":
        return LENS_A, LENS_B
    ui_paths = [path for path in paths if source_paths.is_ui_path(path)]
    other_paths = [path for path in paths if not source_paths.is_ui_path(path)]
    pairs = ((LENS_A, BACKEND_LENS_A), (LENS_B, BACKEND_LENS_B))
    if len(other_paths) < len(ui_paths):
        named, pairs = other_paths, tuple((backend, ui) for ui, backend in pairs)
    else:
        named = ui_paths
    named_list = ", ".join(named)
    return tuple(f"On {named_list}: {named_lens}\nOn every other file: {other_lens}" for named_lens, other_lens
                 in pairs)


FINDING_CHARS = 240
MAX_LISTED_FINDINGS = 50
MAX_LISTED_PATHS = 40
FIX_DIFF_LINE = (
    "Round-one fix diff (what the coder changed since the first review; read it, and review only "
    "the owned files under Review scope (this round)): "
)

FENCE = (
    'Fix only the findings listed below. Do not refactor surrounding code. Do not "improve" things you '
    "notice along the way. Do not rename, restructure, or add abstractions that aren't required by the "
    'fix itself. A focused 5-line fix is the right output, not a 50-line cleanup PR.\n'
    '\n'
    'After fixing each finding, check all callers and consumers of the changed code. If a fix changes a '
    'method signature, return type, or behavioral contract, update every caller in the same pass. Do not '
    'leave callers out of sync.\n'
    '\n'
    'If a listed finding turns out to be a false positive on inspection, skip it and report why. Do not '
    '"fix" findings that aren\'t actually broken just because the reviewer flagged them.'
)

SCOPED_TESTS = (
    "Run only the tests for the files you changed. Do not run lint suites, the full test suite or other repo-wide "
    "checks: the loop runs the full check after your pass."
)

OUT_OF_SCOPE_RULE = (
    "A change to an existing file that is outside the review's files and that no finding names may be put back "
    "after your pass."
)

RUN_NOTES_HEADING = "Run notes from the user. They bind this run; the plan stays the spec:"

TEST_STRATEGY_RULE = (
    "The plan's test strategy binds every phase. File a fix for each changed source the diff "
    "leaves without the tests it asks for:\n"
)


def review_scope_lines(repo, owned, prior_findings):
    lines = [f"Repo root: {repo}", "Review scope (this round):", "  owned files:"]
    for path in owned:
        lines.append(f"    - {path}")
    if prior_findings:
        lines.append("  prior findings:")
    for item in prior_findings:
        lines.append(f"    - finding: {json.dumps(item['finding'])}")
        lines.append(f"      status: {item['status']}")
        lines.append(f"      file: {item['file']}")
        if item.get("reason"):
            lines.append(f"      reason: {json.dumps(item['reason'])}")
    return lines


def churn_block(repo, files):
    """The churn lines of the files under review, "" when none has a fix commit in the window, or a not-read line."""
    counts = fix_churn.fix_commit_counts(repo, paths=files)
    if counts is None:
        return "Churn: not read, git could not read the log."
    return "\n".join(fix_churn.churn_summary(counts))


def run_notes_block(notes):
    """The run notes block of a reviewer or coder prompt: the heading, then the text."""
    return RUN_NOTES_HEADING + "\n" + notes.strip("\n")


def listed_texts(texts, full_file, noun):
    """The lines that list `texts` in the coder prompt, overflowing long lists to `full_file`."""
    listed = texts[:MAX_LISTED_FINDINGS]
    collapsed = [script_utils.one_line(text, None) for text in listed]
    shown = [text[:FINDING_CHARS] for text in collapsed]
    lines = [f"{index}. {text}" for index, text in enumerate(shown, 1)]
    overflow = len(texts) > MAX_LISTED_FINDINGS
    too_long = any(len(text) > FINDING_CHARS for text in collapsed)
    if not (overflow or too_long):
        return lines

    full_file.parent.mkdir(parents=True, exist_ok=True)
    full_texts = [f"{index}. {text}" for index, text in enumerate(texts, 1)]
    script_utils.write_text_atomically(full_file, "\n\n".join(full_texts) + "\n")
    if overflow:
        lines.append(f"{noun.capitalize()}s {MAX_LISTED_FINDINGS + 1} to {len(texts)} are only in {full_file}.")
    lines.append(f"Full text of every {noun}, in the same numbers: {full_file}. Read it before you fix.")
    return lines


def path_list(paths, list_file, in_scope=()):
    """The paths as one comma-separated line, folding lists over MAX_LISTED_PATHS into `list_file`."""
    paths = list(paths)
    entries = path_summary.collapse_paths(paths, MAX_LISTED_PATHS, in_scope)
    if entries == paths:
        return ", ".join(paths)
    list_file.parent.mkdir(parents=True, exist_ok=True)
    script_utils.write_text_atomically(list_file, "\n".join(paths) + "\n")
    return f"{', '.join(entries)} (every path is listed in {list_file})"


def repo_plan(repo, plan):
    """`plan` relative to `repo` when it sits inside the repo, else unchanged: an absolute plan path reads the
    same as its repo-relative form, so its folder, exclusion and criteria survive either spelling."""
    if not plan:
        return plan
    return script_utils.repo_relative(pathlib.Path(repo).resolve(), plan) or plan


def fix_plan_lines(repo, plan, phase):
    """The fix coder's plan, phase, binding terms and criteria; [] with no plan."""
    if not plan:
        return []
    plan = repo_plan(repo, plan)
    lines = [f"Plan: `{plan}`"]
    read_line = plan_read_line(repo, plan, phase)
    if read_line:
        lines.append(read_line)
    plan_path = pathlib.Path(repo) / plan
    if plan_path.is_file():
        terms = domain_language.coder_requirements(plan_path)
        if terms:
            lines.append(terms)
    folder = plan_format.plan_folder(plan)
    if not folder:
        return lines
    criteria = f"{folder}{plan_format.CRITERIA_FILE_NAME}"
    if (pathlib.Path(repo) / criteria).is_file():
        lines.append(f"Acceptance criteria: `{criteria}`")
    return lines


def coder_prompt(repo, findings, files, list_dir, run_notes="", plan_lines_text=()):
    """The fix coder's prompt."""
    body = [f"Repo root: {repo}", *plan_lines_text, "", FENCE, "", "## Findings", ""]
    body += listed_texts(findings, list_dir / "findings.txt", "finding")
    body += [
        "",
        "For each finding you skip, write one line in your report "
        f"in the form `{SKIPPED_MARKER} <n>: <reason>`, "
        "where n is the finding's number. When you stop on a PLAN-IMPACT, write that line for each finding "
        "you left unapplied.",
        "",
        SCOPED_TESTS,
        "",
        "Files in scope: " + path_list(files, list_dir / "files-in-scope.txt"),
        "",
        OUT_OF_SCOPE_RULE,
    ]
    if run_notes:
        body += ["", run_notes_block(run_notes)]
    return "\n".join(body)


COMMENT_FINDING_RULE = (
    "When a finding says a code comment is wrong, stale or misleading, fix it by editing or deleting the comment. "
    "Never change code behavior to make a comment true. When a finding says the code is wrong and the comment is "
    "right, the finding is about the code: fix the code."
)


def finding_text(item):
    """A finding as the fixer and the ask ruler read it: `file:line title: detail`, the ruling that accepted it, then
    its plan_impact record."""
    text = f"{item['file']}:{item['line']} {item['title']}: {item['detail']}"
    if item.get("ruling_reason"):
        text = f"{text}\nRuling: {item['ruling_reason']}"
    if not item.get("plan_impact"):
        return text
    record = plan_impact.record_from_fields(item["plan_impact"])
    return f"{text}\n{plan_impact.records_line([record])}"


def base_role(role):
    return role.split("@", 1)[0]


def strip_output_format(text):
    kept = []
    skipping = False
    in_fence = False
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("```"):
            in_fence = not in_fence
            if not skipping:
                kept.append(line)
            continue
        if not in_fence and line.startswith("## "):
            heading = line[3:].strip().lower()
            skipping = heading.startswith(("output format", "report format", "hand-back", "handoff"))
        if not skipping:
            kept.append(line)
    return "\n".join(kept).strip()


def plan_lines(repo, plan):
    return (pathlib.Path(repo) / plan).read_text(errors="replace").splitlines()


def plan_read_line(repo, plan, phase):
    """The brief line naming the phase's section in the plan on disk, or None."""
    if not phase:
        return None
    if not (pathlib.Path(repo) / plan).is_file():
        return None
    lines = plan_lines(repo, plan)
    line_range = plan_format.phase_line_range(lines, phase)
    if line_range is None:
        return None
    first, last = line_range
    heading = lines[first - 1].strip()
    return (
        f"Phase {phase} is the `{heading}` section of the plan, lines {first}-{last} at the run's start. "
        "Read only that section of it."
    )


def reviewer_brief(header, handoff, repo):
    """The plan brief every reviewer of the run gets, keeping plan documents out of review scope."""
    plan = repo_plan(repo, header.get("plan", ""))
    lines = [f"plan: {plan}"] if plan else []
    if header.get("phase"):
        lines.append(f"phase: {header['phase']}")
    plan_folder = plan_format.plan_folder(plan)
    read_line = plan_read_line(repo, plan, header.get("phase"))
    if read_line:
        lines.append(read_line)
    if plan_folder:
        plan_part = "the plan section named here" if read_line else f"`{plan}`"
        has_decisions = (pathlib.Path(repo) / plan_folder / plan_format.DECISION_LOG_NAME).is_file()
        names = [plan_part, f"`{plan_format.CRITERIA_FILE_NAME}`", f"`{plan_format.TICKET_FILE_NAME}`"]
        if has_decisions:
            names.append(f"`{plan_format.DECISION_LOG_NAME}`")
        openable = ", ".join(names[:-1]) + " and " + names[-1]
        lines.append(
            f"The files under {plan_folder} are plan documents, not the change: do not review them, and "
            f"open none of them but {openable}."
        )
        if has_decisions:
            lines.append(
                f"A point that a ruling recorded in `{plan_format.DECISION_LOG_NAME}` or in the plan "
                "answers is not an ask: do not file it."
            )
    lines += ["Handoff:", handoff]
    return "\n".join(lines)


def context_block(role, action, repo):
    """Live /review's reviewer context: prior findings, the plan brief with the notes as its handoff, and the plan's
    test strategy for the test-reviewer."""
    notes = action.get("notes")
    parts = []
    prior_findings = action.get("prior_findings") or []
    if prior_findings:
        scope_lines = review_scope_lines(repo, action["files"], prior_findings)
        parts.append("\n".join(scope_lines))
    if action.get("fix_diff"):
        parts.append(FIX_DIFF_LINE + action["fix_diff"])
    if not action.get("plan"):
        if notes:
            parts.append(f"Caller notes: {notes}")
        return parts
    header = {"plan": action["plan"], "phase": action.get("phase")}
    parts.append(reviewer_brief(header, notes or "", repo))
    if base_role(role) == "test-reviewer":
        strategy = plan_format.test_strategy_section(plan_lines(repo, action["plan"]))
        if strategy:
            parts.append(TEST_STRATEGY_RULE + strategy)
    return parts


def role_review_prompt(role, action, repo, agents_dir=None):
    files = action["files"]
    base_commit = action["base_commit"]
    diff_source = f"git diff {base_commit}"
    if action.get("tracked_diff"):
        diff_source = f"the tracked diff in {action['tracked_diff']} (read it in pages as needed)"
    file_list = ", ".join(files)
    context = context_block(role, action, repo)
    churn = churn_block(repo, files) if base_role(role) == "code-reviewer" else ""
    if churn:
        context.insert(0, churn)
    note_line = "".join(f"\n{part}\n" for part in context)
    lens = action.get("lenses", {}).get(role)
    lens_line = f"\n{lens}\n" if lens else ""
    agent = base_role(role)
    instructions = harness_call.role_body(agents_dir, agent)
    prefix = f"{instructions}\n\n---\n\n" if instructions else f"You are {agent}. "
    return (
        f"{prefix}Inspect {diff_source} and read any untracked new files in: {file_list}."
        f"{note_line}{lens_line}"
        "\nYou are read-only: do NOT edit any files and do NOT dispatch subagents."
        "\nReturn ONLY JSON matching the supplied schema (ignore any prose report format). "
        "Severity mapping: 'fix' for verified defects with a clear correction, 'ask' when a premise is unconfirmed "
        "or multiple corrections are defensible, 'advisory' for minor nits. "
        "Every finding carries 'level' and 'rule_id', graded by ~/.claude/skills/_shared/severity-core.md and your "
        "pack (form 'core:M3', 'code:S1'), and 'class', one of "
        f"{', '.join(review_row_vocab.FINDING_CLASSES)}: 'fix' carries must-fix or should-fix, 'advisory' carries "
        "nit, 'ask' carries the level its defect would get. "
        "Return an empty findings list if there are no findings."
    )


def fix_prompt(repo, findings, action, list_dir, agents_dir=None):
    """Live /review's fix coder prompt for the `findings` texts (fence, SKIPPED line, scoped tests, files in scope,
    out-of-scope rule), with the coder role text and the comment rule."""
    plan_lines_text = fix_plan_lines(repo, action.get("plan"), action.get("phase"))
    brief = coder_prompt(repo, findings, action["files"], pathlib.Path(list_dir), run_notes=action.get("notes") or "",
                         plan_lines_text=plan_lines_text)
    instructions = strip_output_format(harness_call.role_body(agents_dir, "coder"))
    prefix = f"{instructions}\n\n---\n\n" if instructions else ""
    return f"{prefix}{brief}\n\n{COMMENT_FINDING_RULE}\n"


def domain_sources(repo, plan):
    """The files a ruler reads before it hands a coder's open question to the user: every glossary the repo tracks,
    then the plan and, when the plan has a folder of its own under the plans directory, the criteria, ticket and
    decision log in it that exist. `plan` is absolute or repo-relative; a plan outside the repo is listed by
    absolute path, alone."""
    sources = domain_language.tracked_glossaries(repo)
    if not plan:
        return sources
    repo_root = pathlib.Path(repo).resolve()
    listed_plan = script_utils.repo_relative(repo_root, plan) or str(plan)
    sources.append(listed_plan)
    folder = plan_format.plan_folder(listed_plan)
    if not folder:
        return sources
    try:
        ticket = plan_format.ticket_beside(repo_root / listed_plan)
    except plan_format.PlanFormatError:
        ticket = None
    names = (plan_format.CRITERIA_FILE_NAME, plan_format.DECISION_LOG_NAME)
    beside = [f"{folder}{name}" for name in names]
    if ticket is not None:
        beside.insert(1, script_utils.repo_relative(repo_root, str(ticket)) or str(ticket))
    sources += [candidate for candidate in beside if (repo_root / candidate).is_file()]
    return sources


def rule_asks_prompt(asks, notes=None):
    bullets = "\n".join(f"- [{ask['id']}] {finding_text(ask)}" for ask in asks)
    note_line = f"\nCaller notes: {notes}\n" if notes else ""
    return (
        "Nobody is at the keyboard: decide each review ask on its own merits from the codebase and diff."
        f"{note_line}\nYou are read-only: do NOT edit files and do NOT dispatch subagents.\n"
        "Return ONLY JSON matching the schema with ruling 'accept' (fix it), 'reject' (leave as is) or "
        "'user' (only the user can settle it: a product, scope or acceptance-criteria choice the code and plan "
        f"do not answer) and a short reason for each id:\n{bullets}\n"
    )


def coder_questions_prompt(questions, sources):
    numbered = "\n".join(f"{number}. {question}" for number, question in enumerate(questions, 1))
    source_line = f" and these files: {', '.join(sources)}" if sources else ""
    return (
        "A coder finished its work and left the open questions below for the user. Nobody is at the keyboard.\n"
        "You are read-only: do NOT edit files and do NOT dispatch subagents.\n"
        f"For each open question, read the code it names{source_line}.\n"
        "- One of them answers it: ruling 'settled', the answer in one or two sentences, the file:line that "
        "answers it as the source, and needs_edit true when the answer calls for a change the coder has not made.\n"
        "- A tradeoff between defensible behaviors, a change to a contract or an AC, or a step only "
        "the user can take (a sign-off, a live check, a credential), or none of them answers it: ruling 'user', "
        "with the files you read as the source.\n"
        f"Return ONLY JSON matching the schema, one ruling per question number:\n{numbered}\n"
    )
