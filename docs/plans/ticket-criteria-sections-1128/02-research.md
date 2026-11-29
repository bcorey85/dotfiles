---
date: 2026-11-28
git_commit: 028c0b7399c766024db8d202831be9b61c80dfd9
branch: fix/ticket-criteria-sections
topic: ticket criteria reader in lib/plan_format.py, its callers, owner detection and tests
tags: [plan_format, ticket_criteria, criteria_owner, plan_check, tests]
status: complete
---

# Research: ticket criteria reader in lib/plan_format.py

All paths under `claude/.claude/scripts/` unless prefixed `tests/`. `PF` = `lib/plan_format.py` (1838 lines).

## Findings

### Q1. Heading and list-item shapes; the single reader

- Criteria headings: `AC_HEADING` (`PF:1219`) matches `##` or `###`, then `acceptance`, `acceptance criteria`, `requirements` or `done when` (`DONE_WHEN = r"done\s+when"`, `PF:1216`), optional `:`, case-insensitive, nothing after. `DONE_WHEN_HEADING` (`PF:1220`) is the `Done when` alone.
- Loose near-match: `AC_HEADING_LOOSE` (`PF:1221`) = `##`/`###` + `acceptance|requirements|done when` + `\b` (so `## Acceptance Stubs`, `## Done when (narrowed by ruling)` match it but not `AC_HEADING`).
- List item: `LISTITEM` (`PF:1222`) = indent, `-`/`*` or `N.`/`N)`, space, optional `[ ]`/`[x]`, text. A top-level item has indent under 2 chars (`_fold_item_line`, `PF:1395-1404`).
- `heading_level(line)` (`PF:1229`) returns the count of leading `#` followed by whitespace, else 0.
- Comments heading: `COMMENTS_HEADING` (`PF:1443`), `##`/`###` `Comments`.
- Queue items write `## Done when` as bullets or prose paragraphs (comment at `PF:1215`).
- The reader of a ticket's criteria is `ticket_criteria(ticket_text, name="ticket")` at `PF:1427`; the heading choice is `criteria_heading_choice(lines, name)` at `PF:1407`.

### Q2. How `ticket_criteria` walks headings and items

1. `ticket_criteria` (`PF:1427-1440`) loops all lines; any line matching `AC_HEADING_LOOSE` but not `AC_HEADING` raises `PlanFormatError` `name:line: heading ... is not a recognized criteria heading` (`PF:1433-1437`). This runs over every line, fenced or not, before any heading is chosen.
2. It calls `criteria_heading_choice` (`PF:1407-1424`): candidates are all line indexes matching `AC_HEADING`; none -> `NoCriteriaHeadingError` (`PF:1412-1414`). Candidates are sorted by `(heading_level, index)` (`PF:1415`), so the lowest level number (`##` before `###`), then the earliest line, comes first. The first candidate whose `criteria_section_items` is non-empty is returned `(index, items)` (`PF:1416-1419`). No candidate with items -> `PlanFormatError` naming the first candidate heading (`PF:1420-1424`).
3. `criteria_section_items` (`PF:1382`): `body = section_body(lines, heading_index)`; first line number `heading_index + 2`. For a `Done when` heading whose body has no `LISTITEM` line it uses `paragraph_items`; otherwise `top_level_items`.
4. `section_body` (`PF:1294`): lines after the heading until a heading of the same or higher level (level number <= the heading's) or a line equal to `---`. It does not skip fenced blocks.
5. `top_level_items` (`PF:1337`): each top-level `LISTITEM` starts an item; indented list lines and indented continuation lines are folded into the item above with a space (`_fold_item_line`). A column-0 non-list line holding a word raises `PlanFormatError` `name:line: prose in the criteria section ...`. Blank and wordless lines (`***`) are skipped.
6. `paragraph_items` (`PF:1357`): blank-line-separated paragraphs, lines joined with a space; a fence opener, any heading line, or a `>` line raises `PlanFormatError` (`PROSE_CRITERIA_FIX`, `PF:1354`).
7. Per input shape: no criteria heading -> `NoCriteriaHeadingError` (subclass of `PlanFormatError`, `PF:108,112`); loose heading -> `PlanFormatError`; heading with no items -> `PlanFormatError`; several criteria headings -> only the first by (level, position) that holds items is read, the rest are ignored (`PF:1415-1419`); a `##` heading wins over an earlier `###` (test `tests/scripts/test_verify_prep_queue_ticket.py:244-251`).

### Q3. Return type, numbering and fields

- Returns `list[dict]`, one per item: `{"number": n, "label": f"Ticket #{n}", "text": text}`, `n` from `enumerate(items, 1)` in section order (`PF:1440`). Never uses an id from the criteria file (docstring `PF:1428-1431`).
- Entries from the criteria file (`parse_criteria_file`, `PF:1233` area) are `{"id","text"}`; `verify_common.criteria_entries_as_labelled` (`review/verify_common.py:77-83`) converts them to `{"number", "label": id, "text"}`.
- Comments: `comment_entries` gives `{"number","label": "Comment #n","text"}` (`PF:1455`, `COMMENT_LABEL`).

### Q4. Callers of `ticket_criteria` and readers of its output

Direct callers of `plan_format.ticket_criteria`:
- `PF:1098` `_ticket_labelled_texts`: returns `(label, text)` pairs, `NoCriteriaHeadingError` -> `[]`; feeds `plan_ac_quotes`.
- `PF:1682` `criteria_owner`: runs it only to see whether it raises `NoCriteriaHeadingError` (-> owner `plan`) or not (-> `user`); result discarded.
- `PF:1811` `ac_drift_failures`: `NoCriteriaHeadingError` -> `[]`; otherwise each entry's `text` is compared (normalised) against `criteria_by_id` values and sign-off lines; `entry["number"]` is used for `Ticket #n` matching.
- `review/verify_common.py:73` `branch_ticket_criteria` (wrapped by `raising_verify_error`, which turns `PlanFormatError` into `VerifyError`, `verify_common.py:55-62`): on `NoCriteriaHeadingError` with `criteria_entries` falls back to criteria-file entries labelled by id (`:74-77`); without them re-raises. Called by `branch_criteria_entries` (`:86-93`), which `review/verify-prep` (`:229,231`, in `ticket_and_comment_entries`) and `review/verify-log` (`:307`, in `checklist`) call. verify-prep puts `ticket` count, `ticketLabels`, `ticketLines` in its counts (`verify-prep:208-211`); verify-log renders `- [ ] {label}: {text}` checklist lines (`verify-log:311-312`).
- `lib/queue_ticket_text.py:115` `read_queue_item`: `criteria = tuple(entry["text"] ...)` of a queue item. `:136` `check_criteria`: reads back the written ticket and compares criteria texts with the items' own, raising `PlanFormatError` on a difference.
- Indirect, via `criteria_heading_choice`: `lib/queue_ticket_text.py:46` `criteria_span` (heading index; plus `section_body`, `LISTITEM`, `top_level_items`); `item_context` (`queue_ticket_text.py:~96`) uses `AC_HEADING` and `COMMENTS_HEADING` to reject a second criteria or a comments heading.
- Other owners reading the output: `plan_ac_quotes` -> `review/review_loop_criteria_quotes.py:60`; `spec_ac_failures` (`PF:1124`) -> `code/plan_check.py:55`; `criteria_owner`/`plan_criteria_owner` -> `verify_common.branch_criteria_owner` (`:97-102`), `code/plan_check.py:83`, `review/review_fix_plan_impacts.py:91`.
- Skills and agents (text only, no call of the function): `skills/code/SKILL.md:37` (runs `plan_check.py owner`, uses `Ticket #<n>` naming); `agents/plan-verifier.md:38` and `skills/verify-branch/SKILL.md:76` (read the `criteria owner:` line); `skills/code/phase-end-block.md:19`. No hook calls `ticket_criteria`.

### Q5. The criteria file beside the ticket

- Name: `CRITERIA_FILE_NAME = "acceptance-criteria.md"` (`PF:1028`); lines `- **ACn** — text`. `criteria_by_id(text, name)` (`PF:1032`) -> `{"AC<n>": text}` using `CRITERION_LINE` (`PF:1021`); duplicate id raises `PlanFormatError`. `parse_criteria_file` (`PF:~1233`) -> `(entries, manual_entries)` with `{id,text}`; `## Manual only` section lines go to manual entries.
- Ticket path: `ticket_beside(plan_path)` (`PF:1722`): folder's `00-ticket.md` (`TICKET_FILE_NAME`, `PF:1689`), else a single `*-00-ticket.md`, else None; several -> `PlanFormatError`.
- Relation: independent files, joined only by consumers. `ac_drift_failures` (`PF:1801`) requires each ticket criterion text to equal some AC's text (after `normalized_words`) or be named by a sign-off line; `spec_ac_failures` (`PF:1124`) runs it only when both files exist. `plan_ac_quotes` (`PF:1072`) merges quoted spans from both, labels `AC<n>` and `Ticket #n`. `branch_ticket_criteria` substitutes the criteria file's non-manual entries when the ticket has no criteria heading. The plan-author owner rule uses the file's existence (`plan_author_criteria_missing`, `PF:~1735`).
- Read-through: verify-prep reads the file at `review/verify-prep:200-204`; verify-log re-reads it at `review/verify-log:299-303`.

### Q6. Real ticket layouts (counts taken on this machine, 2026-11-28)

- `~/agent-evals/queue/`: 1806 entries. Count of files with a criteria-shaped heading line: 1705, each with exactly one such line, and every heading text is `## done when` (level 2). Frontmatter: `type: "QueueItem"`, `generated: {"by": ...}`; body headings seen in a sample: `## Context`, `## Done when` (`a-capped-wait-script-replaces-repeated-polls-of-a.md:15,18`).
- `00-ticket.md` / `*-00-ticket.md` under `~/dev` and `~/dotfiles/docs` (4764 files listed by `rg --files`, worktrees included): heading texts matching `AC_HEADING` shape: `## acceptance` 611, `## acceptance criteria` 573, `## requirements` 48, `### done when` 40, `## done when` 28. Per-file count of `AC_HEADING` lines: 1240 files with 1; 12 files with 2 to 9, all under `~/dotfiles/docs/plans/` (`toolkit-scripts-1122` 4, `stage-fullcheck-skills-nov25` 6, `review-scope-guard-1126` 2, `review-put-back-nov25` 5, `review-loop-nov23` 7, `gate-false-positives-nov25` 9, `code-gates-1123` 4, `review-owner-1122` 2, `toolkit-prose-1122` 7, `code-skill-1122` 3, `toolkit-rules-nov22` 3, `herdr-tools-1122` 8).
- Multi-item tickets layout: `review-owner-1122/00-ticket.md` has `# Lane brief`, `## Brief (verbatim)`, `## Queue item 1 (verbatim): ...` (`:30`), `## Context` (`:46`), `## Done when` (`:50`), `## Queue item 2 ...` (`:56`), `## Context` (`:71`), `## Done when` (`:74`), `## Comments` (`:78`). `herdr-tools-1122/00-ticket.md` has eight `# <title>` level-1 sections (`:7,34,60,...`), each with `## Context` and `## Done when`. `review-scope-guard-1126/00-ticket.md`: `## Ticket 1` (`:6`), `## Context` (`:22`), `## Done when` (`:25`), `## Root cause` (`:28`), `## Ticket 2` (`:31`), `## Context`, `## Done when` (`:50`). Repeated same-level `## Done when` is the shape; `ticket_criteria` reads only the first of them (documented: `docs/plans/review-scope-guard-1126/03-decisions.md:46`, `docs/plans/lane-ticket-1128/03-decisions.md:96`).
- Generated ticket form (`queue_ticket_text.ticket_text`, `queue_ticket_text.py` around `:121-131`): title, `Source:` lines, `## <title>` + context per item, one `TICKET_CRITERIA_HEADING` list, `## Comments` / `none`.
- No `###` repeats inside one ticket of the 12 were checked beyond the counts above.

### Q7. `plan_check.py owner` and shared functions

- `code/plan_check.py:94` routes `owner` to `print_owner` (`:78-87`): `plan_format.plan_criteria_owner(Path(arg))`, prints `json.dumps(owner)`; `PlanFormatError` -> prints message, exit 1.
- `plan_criteria_owner` (`PF:1751`): anchors on `spec.md` in a folder; `ticket_beside`; no ticket -> owner `plan` when `plan.md` exists and `acceptance-criteria.md` is in its folder (`plan_author_criteria_missing`), else `user`, `ticket: None`; otherwise `criteria_owner(ticket)`.
- `criteria_owner` (`PF:1660`) order: (1) ticket text `type: "QueueItem"` (`is_queue_item_text`) -> its own `generated.by` via `queue_text_author`; (2) `named_queue_items(lines)` (queue `Source:` lines then free-text queue paths, `PF:1576`) -> `queue_sources_owner`: `user` if any `generated.by` starts `human:` (`author_owner`, `HUMAN_AUTHOR_PREFIX`), else `session`; (3) `ticket_criteria` raising `NoCriteriaHeadingError` -> `plan`; (4) `user`. Record = `owner_record` `{owner, ticket, source, rule}`; `CRITERIA_OWNER_RULES` texts above `PF:1510`.
- Shared with `ticket_criteria`: only `NoCriteriaHeadingError`/`PlanFormatError` and `ticket_criteria` itself (owner calls it as step 3). The owner reader's own parse errors propagate (any non-no-heading `PlanFormatError`).

### Q8. Tests

- `tests/scripts/test_plan_format.py`: `CriteriaOwnerTest` (`:577`, owner records, `ticket_beside` `:816-830`), `AcQuotesTest` (`:1061`, `plan_ac_quotes` `:1073-1128`), ac drift tests (`:844-891, 987-1005`), `RealPlansTest` (`:1138`), `RealPlansOptInTest` (`:1192`).
- `tests/scripts/test_plan_finalization_checks.py`: `AcDriftTest` (`:17`), fixtures `tests/scripts/fixtures/plan_finalization/{ticket,criteria_exact,criteria_drifted,criteria_signed,criteria_reordered,criteria_split,criteria_missing,spec_plain,spec_signs_off}.md`; `:44` calls `ticket_criteria(ticket_text)` expecting `NoCriteriaHeadingError`. Fixture helper `fixture(name)` used at `:19`.
- `tests/scripts/test_verify_branch_script.py`: `:418` `test_ticket_criteria_wrapping_nesting_and_stop` (const `TICKET`), `:463-485` heading variants, loose-heading stop, prose stop, wordless lines; helper `load_common()`.
- `tests/scripts/test_verify_prep_queue_ticket.py:213-251` `CriteriaReaderStopsTest`: `Done when` suffix beside a real criteria heading, sub-heading and blockquote in prose `Done when`, level 2 beats level 3.
- `tests/scripts/test_queue_ticket.py:125` read-back via `ticket_criteria`.
- `tests/scripts/test_plan_check.py:21` `PlanCheckCliTest`; `:45` and `:284` `owner` command tests.
- Fixtures/dirs: `tests/scripts/fixtures/spec_ac_check/` (spec_*.md, criteria.md). Path helper `tests/scripts/toolkit_paths.py` (`REAL_PLANS_ENABLED`, `REAL_PLANS_SKIP_REASON`, `:72-75`).

### Q9. `ac_quotes` / `plan_ac_quotes` with repeated or nested sections

- `ac_quotes(text)` (`PF:1047`) works on a text only; no sections. Unique inner spans of quoted spans (`message_text.QUOTED_SPAN`), backtick spans only when they hold whitespace.
- `plan_ac_quotes(plan_path)` (`PF:1072`): `{span: [labels]}`; reads `acceptance-criteria.md` via `criteria_by_id` (labels `AC<n>`) and the ticket via `_ticket_labelled_texts` -> `ticket_criteria` (labels `Ticket #n`). Repeated or nested sections are handled only inside `ticket_criteria`: the first section with items only; extra `Done when` sections of a multi-item ticket add nothing. Missing files add nothing; a ticket with no criteria heading adds nothing; other `PlanFormatError`s propagate (message begins with the file path); `_read_utf8` (`PF:1063`) turns non-UTF-8 into `PlanFormatError`.
- `section_body` (`PF:1294`) is the only section-end rule shared by `ticket_comments` (`PF:1466`), `criteria_section_items`, `queue_ticket_text.criteria_span`, and `heading_section_indexes` is used separately for `## Plan Deviations` (`PF:1811-1815` area, `script_utils.heading_section_indexes`). `ticket_comments` takes the first `Comments` heading only (`PF:1473`).

### Q10. `REAL_PLANS=1` sweep

- `tests/run.sh:6` comment: `REAL_PLANS=1 bash tests/run.sh` also parses every real plan under `~/dev`. `run.sh` itself holds no sweep logic; it is the env var read by `tests/scripts/toolkit_paths.py:74` (`REAL_PLANS_ENABLED = os.environ.get("REAL_PLANS") == "1"`).
- `tests/scripts/test_plan_format.py:1138` `RealPlansTest` (skipUnless enabled): `test_every_real_plan_parses` (`:1149`) calls `plan_format.manual_verification` on each `~/dev/*/docs/{plans,eng-specs}/**/*.md`; `test_every_real_plan_folder_s_ac_quotes_parse` (`:1162`) calls `plan_format.plan_ac_quotes` on each `~/dev/*/docs/plans/*/spec.md` (so `ticket_criteria` and `criteria_by_id` run); a moved-phase test calls `plan_format.parse_plan` (`:1170` area). `RealPlansOptInTest` (`:1192`) runs the class in a subprocess with a temp HOME to check skip vs fail.
- `tests/scripts/test_verify_branch_script.py:2154` `RealPlansTest` (task dirs with `00-ticket.md` or `*-00-ticket.md` under `~/dev/*/docs/{plans,eng-specs}/*`): `test_every_real_ticket_yields_criteria_and_every_criteria_id_parses` calls `common.parse_criteria_file` and `common.branch_ticket_criteria` (`:2185`), `common.manual_items`; `:2211` stub-list plans must raise `VerifyError`; a prep end-to-end test follows (`:2215`).
- `tests/scripts/test_plan_format.py:1748` repo-plan deviation-line sweep (`signoff_lines`, `REPO_ROOT/docs/plans/*/plan.md`).

## Dormant scaffolding

- `ticket_criteria`'s result on the `criteria_owner` path (`PF:1682`) is called and discarded; only the exception type is used.
- `criteria_heading_choice` returns `(index, items)`; `ticket_criteria` drops `index` (`PF:1439`); `criteria_span` (`queue_ticket_text.py:46`) drops `items`.
- `ticket_and_comment_entries` is a verify-prep-local helper; `plan_format.py:1098` is the only reader of `_ticket_labelled_texts`.
- The `label` field `Ticket #n` is read by `verify-prep` and `verify-log`; `number` read by `ticket_label_pattern`/`names_ticket_criterion` (`PF:~1788-1797`).

## Code References

- `lib/plan_format.py:1216-1222` — `DONE_WHEN`, `CRITERIA_HEADING_NAMES`, `AC_HEADING`, `DONE_WHEN_HEADING`, `AC_HEADING_LOOSE`, `LISTITEM`
- `lib/plan_format.py:1294` — `section_body`
- `lib/plan_format.py:1337,1357,1382,1395` — `top_level_items`, `paragraph_items`, `criteria_section_items`, `_fold_item_line`
- `lib/plan_format.py:1407` — `criteria_heading_choice`
- `lib/plan_format.py:1427` — `ticket_criteria`
- `lib/plan_format.py:1443,1466` — `COMMENTS_HEADING`, `ticket_comments`
- `lib/plan_format.py:1660,1722,1751` — `criteria_owner`, `ticket_beside`, `plan_criteria_owner`
- `lib/plan_format.py:1801` — `ac_drift_failures`
- `lib/plan_format.py:1032,1047,1072,1095` — `criteria_by_id`, `ac_quotes`, `plan_ac_quotes`, `_ticket_labelled_texts`
- `lib/plan_format.py:108,112` — `PlanFormatError`, `NoCriteriaHeadingError`
- `review/verify_common.py:68,86,97,112` — `branch_ticket_criteria`, `branch_criteria_entries`, `branch_criteria_owner`, `branch_ticket_comments`
- `lib/queue_ticket_text.py:43,115,136` — `criteria_span`, `read_queue_item` call, `check_criteria` call
- `code/plan_check.py:78-94` — `print_owner`, `owner` verb

## Patterns Found

- One reader per format; errors are `PlanFormatError` with `name:line:` prefix; callers wrap (`raising_verify_error`) or catch `NoCriteriaHeadingError` separately (`PF:1098`, `PF:1811`, `verify_common.py:74`).
- Heading choice sorts by `(level, index)` and picks the first that holds items (`PF:1415`).
- Section end is `section_body`: next heading of same or higher level, or `---`.
- Tests use temp files/dirs plus inline text strings; the real-input sweeps are gated on `REAL_PLANS=1`.

## Reuse Inventory

- `ticket_criteria(ticket_text, name="ticket") -> [{number,label,text}]` — `lib/plan_format.py:1427` — ticket criteria reader.
- `criteria_heading_choice(lines, name) -> (index, items)` — `PF:1407` — which criteria heading is read.
- `criteria_section_items(lines, heading_index, name) -> [str]` — `PF:1382` — items under one heading.
- `top_level_items(body, name, first_line) -> [str]` — `PF:1337`; `paragraph_items(body, name, first_line) -> [str]` — `PF:1357`.
- `section_body(lines, start_index) -> [str]` — `PF:1294`; `heading_level(line) -> int` — `PF:1229`.
- `ticket_comments(text, name) -> [{number,label,text}]` — `PF:1466`; `comment_entries(texts)` — `PF:1455`.
- `ticket_beside(plan_path) -> Path|None` — `PF:1722`; `plan_file_of(path)` — `PF:1708` area.
- `criteria_owner(ticket_path)`, `plan_criteria_owner(plan_path) -> dict` — `PF:1660,1751`.
- `named_queue_items(lines)`, `queue_source_path(value)`, `queue_item_author(name, number, value)` — `PF:1576,1571,1586`.
- `criteria_by_id(text, name) -> dict`, `parse_criteria_file(text, name) -> (entries, manual)` — `PF:1032`, `PF:~1233`.
- `ac_quotes(text)`, `plan_ac_quotes(plan_path)` — `PF:1047,1072`.
- `ac_drift_failures(...)`, `spec_ac_failures(spec_path, rewords_ruled)` — `PF:1801,1124`.
- `normalized_words`, `sign_off_names`, `ticket_label_pattern`, `names_ticket_criterion` — `PF:~1770-1797`.
- `verify_common.branch_ticket_criteria`, `branch_criteria_entries`, `criteria_entries_as_labelled`, `raising_verify_error` — `review/verify_common.py:68,86,77,55`.
- `queue_ticket_text.criteria_span(item_path, lines)`, `check_no_text_before_first_item`, `item_context` — `lib/queue_ticket_text.py:43,~68,~88`.
- Test helpers: `toolkit_paths.REAL_PLANS_ENABLED`, `REAL_PLANS_SKIP_REASON` — `tests/scripts/toolkit_paths.py:74-75`; `fixture(name)` — `tests/scripts/test_plan_finalization_checks.py`; `load_common()` — `tests/scripts/test_verify_branch_script.py`.
