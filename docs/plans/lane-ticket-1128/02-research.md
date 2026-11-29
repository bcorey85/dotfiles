---
date: 2026-11-28
git_commit: b1abcf23f2b976ad87f6a4e34e3c0e9163cc035d
branch: fix/lane-ticket-source-lines
topic: plan_check owner, ticket Source lines, queue item format and lane ticket writers
tags: [plan_check, plan_format, queue, ticket, owner]
status: complete
---

# Research: plan_check owner, ticket Source lines, queue items, lane ticket writers

## Findings

### 1. How `plan_check.py owner` finds the owner
- `plan_check.py:79-87` `print_owner` takes one path, calls `plan_format.plan_criteria_owner(Path)`, prints the JSON record; a `PlanFormatError` prints the message and exits 1. Dispatched at `plan_check.py:94`.
- `lib/plan_format.py:1733` `plan_criteria_owner`: if the arg is a folder, anchors on `<folder>/spec.md`; `ticket_beside` (`plan_format.py:1704`) returns the folder's `00-ticket.md`, else the single `*-00-ticket.md` (several and no exact one raises). With no ticket: owner `plan` when the plan is an existing `plan.md` and `acceptance-criteria.md` is beside it, else `user`, `ticket: None` (`plan_format.py:1741-1745`). With a ticket it calls `criteria_owner(ticket_path)` (`plan_format.py:1637`).
- `criteria_owner` order (`plan_format.py:1647-1667`):
  1. Ticket text frontmatter `type: "QueueItem"` (`is_queue_item_text`, `:1600`): the owner is the ticket's own `generated.by`, `source` None.
  2. `queue_source_lines(lines)` (`:1530`): each line matching `SOURCE_LINE` (`:1511`, `^(?:-\s+)?source:\s*(.*)$`, case-insensitive, after markdown marks `*_\`` are stripped) whose value, after stripping marks from the ends of the path word and turning a `<home>/agent-evals/queue/` spelling into `~/`, starts with `~/agent-evals/queue/`. A `Source:` line outside the queue folder is ignored.
  3. `queue_path_mentions(lines)` (`:1548`): any existing queue file path (`~` or home spelling, `<slug>.md` with slug `[a-z0-9-]+`) anywhere in the text that no Source line names; a path whose file does not exist is dropped.
  4. If any of those exist: `queue_sources_owner` (`:1620`) calls `queue_item_author` for each (`:1563`: value must match `QUEUE_SOURCE_FORM`, file must exist, else PlanFormatError `ticket:line:`), reading `generated:` frontmatter JSON `by` through `queue_text_author` (`:1580`). Author starting `human:` gives `user`, else `session` (`author_owner`, `:1608`). Any `user` wins and `source` is the first human item; else `session` with the first named item.
  5. No named items: `ticket_criteria` is run; `NoCriteriaHeadingError` gives `plan`, otherwise `user` (`:1664-1667`).
- Output record: `owner_record` (`:1615`) `{"owner","ticket","source","rule"}`, rule text from `CRITERIA_OWNER_RULES` (`:1499`).

### 2. Owner values
- Defined `plan_format.py:1496-1498` `CRITERIA_OWNER_USER/PLAN/SESSION`; rules `:1499-1507`; `HUMAN_AUTHOR_PREFIX = "human:"` `:1513`; `QUEUE_ITEM_TYPE` `:1514`.
- Consumers: `review/verify_common.py:97-102` `branch_criteria_owner` (used `review/verify-prep:200`, printed `:346-347`); `review/review_fix_plan_impacts.py:91` (a `user` owner refuses a session ruling, `:96-97`); `review/phase_asks.py:115`; `plan_format.py:1140` (`criteria_owner(ticket)["owner"]` into `ac_drift_failures`); `plan_format.py:1784-1830` `ac_drift_failures(owner=...)`; `claude/.claude/skills/code/SKILL.md:37`, `:41`; global rule text in `plan_format.py:891-897` (`PLAN_CHECK_OWNER_COMMAND`, `PLAN_OWNER_RULE_CONDITION`). `review/review_fix_asks.py:332` and `plan_format.py:878` `ruling_owner` use a different meaning (who signs a ruling: `SESSION_RULING_OWNER = "the session, not the user"` `:64`, or git `user.name`).

### 3. Ticket grammar in `lib/plan_format.py`
- Criteria headings: `AC_HEADING` `:1218` (level 2-3: `Acceptance`, `Acceptance criteria`, `Requirements`, `Done when`, optional trailing `:`); `AC_HEADING_LOOSE` `:1220` (a heading starting with those words but not matching raises); `DONE_WHEN_HEADING` `:1219`; names text `CRITERIA_HEADING_NAMES` `:1218`.
- `ticket_criteria(text, name)` `:1407`: raises `PlanFormatError` for a loose heading, `NoCriteriaHeadingError` (class `:112`) with none, `PlanFormatError` with a heading but no items. `criteria_section_items` `:1383` reads a `Done when` section with prose and no list item as paragraphs.
- `Source:` grammar: `SOURCE_LINE` `:1511`, `QUEUE_SOURCE_PREFIX` `:1495`, `QUEUE_SLUG_FORM` `:1509`, `QUEUE_SOURCE_FORM` `:1510` (`~/agent-evals/queue/<slug>.md` optionally followed by a space and text). `LISTITEM` `:1221`.

### 4. Writers of `00-ticket.md`
- `skills/eng-spec/phases/1-ticket.md:16-21`: step 3 writes the ticket verbatim to `00-ticket.md`; "When the ticket is a file under `~/agent-evals/queue/`, the first line under the title is `Source: ~/agent-evals/queue/<slug>.md`." No title/context/Done-when builder exists in scripts; the text is the queue item copied.
- `agents/spec-questions.md:27` snapshots a source document to `DIR/00-ticket.md` (`mv` if inside DIR, else copy verbatim, never overwrite).
- Lane tickets written by hand in existing plans: `docs/plans/code-gates-1123/00-ticket.md`, `lane-tools-1123/00-ticket.md`, `toolkit-scripts-1122/00-ticket.md` (title `# <slug>: <summary>`, one `Source: ~/agent-evals/queue/<slug>.md` line per item, then numbered `## N. <item title>` sections with `### Context`).
- No script under `scripts/.local/bin/herdr-worktree` or `claude/.claude/scripts/tools/lanes.py` mentions `Source` or queue paths (rg returned none). `skills/_shared/lane-brief.md` has no Source, queue or ticket text.
- `review/verify-prep` accepts `--ticket-file` for a queue item as the ticket (`tests/scripts/test_verify_prep_queue_ticket.py`).

### 5. Queue item format and naming
- `~/agent-evals/queue/<slug>.md`, 1781 items. Frontmatter keys seen: `type: "QueueItem"`, `title`, `description`, `generated: {"by": "<actor>", "at": "<iso>"}`, `kind`, `status`, `rank`, `blocked_by`, `source` (repo-relative path), `components`, `not_dup`; body `## Context`, `## Done when`.
- `build_queue.py:495` `new_item`: slug from `build_findings.slugify(title)` (`~/agent-evals/bin/build_findings.py:942`: lowercase, non `[a-z0-9]` runs to `-`, cut at `SLUG_MAX_LENGTH = 50` (`:180`) on a `-` boundary); on a clash appends `-2`, `-3` (`build_queue.py:573-576`); `by` must match `build_findings.ACTOR` (`:560`). Path `queue_items.item_path(slug)` = `f"{QUEUE_DIR}/{slug}.md"` (`queue_items.py:82`); slug form `SLUG` `queue_items.py:75`. Subcommands: new, prior, set, claim, unclaim, claimed, next, idea-log, check-commit, build.

### 6. Existing tickets with `Source:`
- Single: `docs/plans/pasted-brief-source/00-ticket.md:3`. Several consecutive lines: `code-gates-1123/00-ticket.md:3-6`, `lane-tools-1123/00-ticket.md:3-6` (plus free line `Source: four ~/agent-evals queue items (claimed)...`, not a queue path so ignored), `toolkit-scripts-1122/00-ticket.md:3-6` (fourth line `... (dropped, D1)`, a trailing-text form).
- `pasted-brief-source/00-ticket.md` records that eng-spec phase 1 writes Source only when the ticket is a queue file, so a lane forked with a pasted brief reads owner `user` (no Source, no criteria heading difference).
- Lane-brief, claim, snapshot steps: none of `lane-brief.md`, `herdr-worktree`, `lanes.py` handle a Source line. `build_queue.py claim` works on slugs, not tickets. Snapshot is `spec-questions.md:27` (verbatim copy).

### 7. Rulings and gates
- Rules: global CLAUDE.md "Ticket Acceptance Criteria"; `skills/code/SKILL.md:37` (owner session, or plan while ticket words stay met: orchestrating session rules, coder logs one `## Plan Deviations` line with `ruling` and `Ticket #<n>`, who, date).
- `plan_format.ac_drift_failures` (`:1783`): each ticket criterion must equal an AC's text or be named by a line in `acceptance-criteria.md`/`## Plan Deviations` holding `sign-off` (`SIGN_OFF` `:1773`); for `session` owner a `ruled`/`ruling` line also counts (`SESSION_RULING_MARK` `:1774`); `rewords_ruled` lets a `Ticket #<n>` naming AC pass. Called at `plan_format.py:1140-1142` via `spec_ac_rows`.
- `review_fix_plan_impacts.py:91-97` refuses a session ruling when owner is `user`; `phase_asks.py:115`; `verify-prep:200`. `lane-brief.md` "Record rulings" form: `Standing ruling by <who> at <YYYY-MM-DD>: ... covers: rewords` in `03-decisions.md`.

### 8. Tests
- `tests/scripts/test_plan_check.py`: `PlanCheckCliTest` (`:19`), helpers `run_plan_check`, `write_queue_item(home, name, author)`, `queue_home(author, home_name)`, `owner_with_source`, `owner_with_brief_text(author, brief_text, home_name, extra_items)`; owner tests `:45-98`, `:136-260`. Uses `toolkit_paths.CODE_DIR`, `LIB_DIR`, temp `HOME` env.
- `tests/scripts/test_plan_format.py`: owner tests around `:601-733` (`self.ticket(...)`, `self.queue_item(generated_line, slug=...)`), including human-after-session `:704`, missing later item `:714`, `Source: user` `:733`.
- `tests/scripts/test_verify_prep_queue_ticket.py` (queue item as ticket; `queue_item()` helper `:21`), `test_verify_branch_script.py`.
- `tests/scripts/toolkit_paths.py`: `CLAUDE_DIR`, `SCRIPTS_DIR`, `CODE_DIR`, `REVIEW_DIR`, `LIB_DIR`, `TOOLS_DIR`, `GATES_DIR`, `REPO_ROOT`, `script_in`, `first_python_that_starts`. Agent-evals side: `~/agent-evals/bin/test_build_queue.py`.
- No test file for a ticket-writing script exists (none writes tickets).

### 9. Several queue items in one ticket; mixed authorship
- Several `Source:` lines are supported: all are checked (a bad later line raises, `plan_format.py:1624-1627`); any `human:` item makes owner `user` with `source` = first human item (`:1629-1631`); else `session` with the first item. Tests: `test_plan_format.py:704-712`, `test_plan_check.py:~215-245`. The owner is one value for the whole ticket; no per-item or per-criterion owner exists.
- Existing multi-item tickets (section 6) number each item as its own `## N.` section.

## Code References
- `claude/.claude/scripts/code/plan_check.py:79` print_owner
- `claude/.claude/scripts/lib/plan_format.py:1495-1514` owner constants, queue forms, SOURCE_LINE
- `claude/.claude/scripts/lib/plan_format.py:1530,1548,1563,1580,1600,1608,1615,1620,1637,1733` owner readers
- `claude/.claude/scripts/lib/plan_format.py:1218-1221,1383,1407` criteria grammar
- `claude/.claude/scripts/lib/plan_format.py:1783` ac_drift_failures
- `claude/.claude/skills/eng-spec/phases/1-ticket.md:16-21` ticket write and Source line
- `claude/.claude/skills/code/SKILL.md:37,41` owner ruling rule
- `claude/.claude/scripts/review/verify_common.py:97`, `review/verify-prep:200`, `review/review_fix_plan_impacts.py:91`, `review/phase_asks.py:115`
- `~/agent-evals/bin/build_queue.py:495`, `build_findings.py:942`, `queue_items.py:82`

## Patterns Found
- One grammar for Source lines (`queue_source_lines`) plus a second scan of free-text queue paths (`queue_path_mentions`), merged in `criteria_owner`.
- Owner is derived from the queue item's `generated.by`, not from ticket text; `human:` prefix means user.
- Errors carry `ticket:line:` and the expected form.
- Tests build a temp `HOME` with `agent-evals/queue/*.md` stubs holding only `generated:` frontmatter.

## Dormant scaffolding
- No writer script exists for the `Source:` line; only phase prose `1-ticket.md:20-21`.
- `QUEUE_ITEM_TYPE` frontmatter branch (`plan_format.py:1648`) reads a ticket that is itself a queue item; used by `verify-prep --ticket-file`.

## Reuse Inventory
- `plan_format.criteria_owner(ticket_path) → record` — `plan_format.py:1637`
- `plan_format.plan_criteria_owner(plan_path) → record` — `:1733`
- `plan_format.queue_source_lines(lines) → [(n, value)]` — `:1530`
- `plan_format.queue_path_mentions(lines) → [(n, value)]` — `:1548`
- `plan_format.queue_item_author(ticket_name, number, source_value) → str` — `:1563`
- `plan_format.queue_text_author(where, subject, text) → str` — `:1580`
- `plan_format.is_queue_item_text(text) → bool` — `:1600`
- `plan_format.author_owner(author) → owner` — `:1608`
- `plan_format.owner_record(ticket_path, owner, source) → dict` — `:1615`
- `plan_format.tilde_queue_path(value)`, `home_queue_prefix()` — `:1517-1527`
- `plan_format.ticket_beside(plan_path)`, `plan_file_of`, `find_plan_in_dir` — `:1704,1692,1679`
- `plan_format.ticket_criteria(text, name)` — `:1407`
- `script_utils.frontmatter_value(text, key)`, `frontmatter_line_number` — used `plan_format.py:1582,1650`
- `verify_common.branch_criteria_owner(ticket_path, plan_path)` — `review/verify_common.py:97`
- `build_findings.slugify(title)` — `~/agent-evals/bin/build_findings.py:942`
- `queue_items.item_path(slug)` — `~/agent-evals/bin/queue_items.py:82`
- test helpers `write_queue_item`, `queue_home`, `owner_with_brief_text` — `tests/scripts/test_plan_check.py`; `queue_item()` — `tests/scripts/test_verify_prep_queue_ticket.py:21`
