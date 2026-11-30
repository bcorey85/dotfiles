# A ticket with several criteria sections yields every section's items

> Ticket: ./00-ticket.md (queue item ticket-criteria-reads-only-the-first-criteria)
> Research: ./02-research.md (goal-blind, produced before design began)
> Decisions: ./03-decisions.md (the design-resolution ledger)
> Date: 2026-11-28

<!-- Source precedence: on anything concrete, THIS file wins over the ledger (which records why, not what). A disagreement between them is a spec bug — report it. -->

## Summary

`ticket_criteria` reads every criteria section at the chosen heading level, in document order, where it read only the first. One owner, `criteria_sections`, replaces `criteria_heading_choice` and serves both of its callers.

## Phase Status

- [x] Phase 1: The sections reader and its tests — single slice (risk: low)
- [x] Phase 2: Close pass — /close-branch parallel review, one fix, fix-diff gate, recap (risk: high)

## Decisions

1. D1 Shape — `criteria_sections(lines, name)` returns `[(heading index, items)]`; `ticket_criteria` flattens it, `criteria_span` takes the first pair.
2. D2 Mixed levels — the preference is kept: the highest level that holds items is read, lower levels are not. Trade-off: a lower-level section in a mixed ticket stays unread.
3. D3 Nested shape — both readings are tested.
4. D4 Empty section among several — skipped, as today, and pinned.
5. D5 Headings in a fence or under Comments — no handling.
6. D6 `verify-log` missing-row message — unchanged; it names each missed item by its label.
7. D7 Drift row — unchanged; it holds the number and the first 100 characters, and a test pins it for a second section.
8. D8 Finished plans — left alone and listed in the change note.
9. D9 A later section that does not parse — the existing `name:line:` error. Trade-off: a ticket that passes today on its first section alone stops, naming the bad line.
10. D10 Same-level headings with different names — read together, in document order; the first Done when line names no heading text. Two existing tests change their expected value.
11. D11 Old name in dated records — the change note and plan logs keep `criteria_heading_choice` on purpose.
12. D12 Text before a section's first top-level item — stops with `name:line:` in every section that is read. The check lives in `top_level_items`, so `ticket_criteria` and `queue_ticket.py` share it.

## Approaches Considered and Not Taken

Five.

- Merge all levels in document order: renumbers the `Ticket #n` labels that recorded rulings use.
- A second heading scan in `ticket_criteria`: two choosers can disagree on the level.
- Join the section bodies and parse once: a prose section beside a bullet section stops parsing, and line numbers are lost.
- Merge only same-level headings with the same text: narrows the first Done when line and keeps the silent drop for mixed names.
- Drop equal texts across sections: loses a criterion silently.

## Constraints

- `lib/plan_format.py` is over 1000 lines (exercised: 1838). No verb, route or state field is added, and only the reader named here changes.
- `NoCriteriaHeadingError` still means "no criteria heading at all". "Headings but no items" stays a plain `PlanFormatError` that names the first heading by level and position.
- A plan whose ticket now yields more criteria fails a check only with a message that names the missed item.
- `queue_ticket_text.item_context` keeps its refusal of a second criteria heading. It could go for same-level headings only if `item_context` also cut every section that is read; a heading at another level must still be refused. No queue item holds two, so nothing needs it.
- No edit to any CLAUDE.md file, `settings.json` or `orchestration.md`. No edit to a finished plan's files.
- No full suite on this machine (the user's ruling, 2026-11-28). Run touched test files only, through `python3 tests/parallel_tests.py <file>` under `systemd-run --user --scope --quiet --slice=tests.slice -p MemoryMax=8G -p MemorySwapMax=0`, and `bash tests/lint.sh <files>`. The gate is the GitHub script-tests run on the pushed hash.
- The scripts run on Python 3.10.

## External Contracts

- `ticket_criteria(ticket_text, name)` (exercised): the signature, the `{number, label, text}` entries and the near-miss heading stop are unchanged. For a ticket that still parses (D9, D12), the list returned today is a prefix of the new list, so each recorded `Ticket #n` keeps its criterion.
- Callers of the chooser: `ticket_criteria` (result changes) and `queue_ticket_text.criteria_span` (same result: the first section).
- Callers of `ticket_criteria`:
  - `_ticket_labelled_texts` (changes): the review loop's quote guard covers more spans.
  - `criteria_owner` (same owner; a bad later section now raises).
  - `ac_drift_failures` (changes): more criteria are checked.
  - `verify_common.branch_ticket_criteria` (changes): more labels, dispatch lines, checklist lines and rows owed.
  - `queue_ticket_text.read_queue_item` (same for a valid item; a bad second section stops with the reader's own message).
  - `queue_ticket_text.check_criteria` (same: a generated ticket has one section).
- A verify context saved before the change gates on its old labels until `verify-prep` runs again.

## Approach

Walk the distinct heading levels from the highest. At each level, read every criteria heading's section on its own with `criteria_section_items`, and return the ones that hold items as soon as a level has any. Lower levels are not parsed then, as today. Sections at one level never overlap, because `section_body` ends at a heading of the same level.

## Dependencies

None to install. Builds on `heading_level`, `AC_HEADING`, `NoCriteriaHeadingError` and `CRITERIA_HEADING_NAMES` in `lib/plan_format.py`, used as they are.

## Implementation Plan

### Acceptance Criteria

- **Criteria file**: `acceptance-criteria.md` beside the plan

## Phase 1: The sections reader and its tests

### Overview

A batch ticket yields the items of every same-level section, numbered in document order, and each check that now fails on one names it.

### Changes Required:

#### 1. The reader

**File**: `claude/.claude/scripts/lib/plan_format.py`
**Changes**: replace `criteria_heading_choice` with the function below; no alias of the old name stays. `ticket_criteria` keeps its near-miss loop, then flattens the sections' items in order and numbers them as it does now. Its docstring says that every section at the highest level that holds items is read, in document order, and that lower-level sections are not. `top_level_items` raises PlanFormatError (`name:line`) on a line that holds a word and stands before a section's first top-level item (D12); `criteria_section_items` returns its result, so both readers get the check.

```python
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
```

#### 2. The queue-item reader

**File**: `claude/.claude/scripts/lib/queue_ticket_text.py`
**Changes**: `criteria_span` takes the first pair of `criteria_sections`. The module's own check for text before the first top-level item is deleted: `plan_format.top_level_items` raises it (D12). `criteria_span`'s docstring says "the first criteria section `ticket_criteria` reads", and that `item_context` refuses any other. Nothing else changes; `tests/scripts/test_queue_ticket.py` passes unedited.

#### 3. Tests

**File**: `tests/scripts/test_verify_prep_queue_ticket.py`
**Changes**: a new class `CriteriaSectionsTest`. Move no existing test. One existing test changes: `test_with_acceptance_criteria_and_done_when_the_first_one_with_items_wins` becomes `test_acceptance_criteria_and_done_when_at_one_level_are_both_read`, and expects `["Ticket #1: From done when", "Ticket #2: From acceptance"]` (decision 10).
- `test_every_same_level_section_yields_its_items_numbered_in_document_order`: subtests for level 2 and level 3, three sections under item headings, with `## Context`-style text between and a `---` rule after one. Asserts number, label and text of every entry. Fails before the change.
- `test_a_prose_section_beside_a_bullet_section_is_read_by_its_own_rule`. Fails before the change.
- `test_a_level_3_section_under_another_level_2_heading_is_not_read_beside_a_level_2_section`: two level 2 sections and one level 3 section under a different level 2 heading; only the level 2 items come back. Fails before the change, because the second level 2 section is dropped.
- `test_a_criteria_heading_nested_in_a_criteria_section_stops_naming_its_line`: subtests for bullets and prose outer sections. Passes before and after.
- `test_an_empty_section_beside_a_filled_one_is_skipped`: empty first with two filled after it, numbered from 1. Fails before the change.
- `test_a_bad_later_section_stops_naming_its_line`. Fails before the change.
- `test_text_before_the_first_top_level_item_stops_naming_its_line`: subtests for indented items, indented prose, and indented text before a top-level item, in a later and a middle section (D12). Fails before the change.

**File**: `tests/scripts/test_plan_finalization_checks.py`
**Changes**: in `AcDriftTest`, `test_a_missing_criterion_of_a_second_section_fails_naming_its_number_and_text`, with inline ticket text of two sections and criteria text that holds only the first section's item. Assert exactly one row that holds `ticket criterion 2` and the text.

**File**: `tests/scripts/test_plan_format.py`
**Changes**: in `AcQuotesTest`, a ticket with two sections gives the second section's quoted span under `Ticket #2`.

**File**: `tests/scripts/test_verify_branch_script.py`
**Changes**: one existing test changes (decision 10): `test_the_verifier_payload_lists_each_ticket_label_with_its_text_in_prep_order` expects `Ticket #1: Requirement alpha`, `Ticket #2: Requirement beta` and `Ticket #3: Criterion gamma` as consecutive lines, and its `assertNotIn("Criterion gamma", payload)` goes. One new test: a task dir whose ticket has two sections. The dispatch that `verify-prep` prints lists the second section's `Ticket #n: <text>` line, and `verify-log` with rows for the first section only exits 2 with `no verdict row for` the second section's label.

#### 4. Change note

**Files**: `docs/changes/` (one new note and the generated pages)
**Changes**: the main session writes it with `build_changes.py new`, kind `fix`, with `tests/scripts/test_verify_prep_queue_ticket.py::CriteriaSectionsTest::test_every_same_level_section_yields_its_items_numbered_in_document_order` as its `test`. The Change section states that the level preference is kept, that same-level headings with different names are read together, where the 2026-11-15 note said the first in the file wins, that a bad later section now stops, and that `queue_ticket.py` keeps its refusal (with what its removal would need). The Result lists the six finished plans of decision 8, with the `ticket criterion` drift rows measured: code-gates-1123 0 to 1, code-skill-1122 0 to 1, review-loop-nov23 0 to 2, review-owner-1122 0 to 1, review-put-back-nov25 0 to 1, toolkit-prose-1122 0 to 3. It also says that code-gates-1123 writes `Ticket #2` for a queue item, which the check reads as criterion 2.

### Success Criteria

#### Automated Verification:

- [ ] **Test-verified**: every same-level section is read, in order; the level preference, nested, empty and bad-section cases pass — `python3 tests/parallel_tests.py test_verify_prep_queue_ticket.py`
- [ ] **Test-verified**: a missed criterion of a second section is named by the drift check — `python3 tests/parallel_tests.py test_plan_finalization_checks.py`
- [ ] **Test-verified**: the quote guard reads a second section — `python3 tests/parallel_tests.py test_plan_format.py`
- [ ] **Test-verified**: the dispatch lists the second section and a missing row names its label — `python3 tests/parallel_tests.py test_verify_branch_script.py`
- [ ] **Test-verified**: the queue-item refusal and read-back are unchanged, file unedited — `python3 tests/parallel_tests.py test_queue_ticket.py`
- [ ] **Agent-run**: the change note is valid: `python3 ~/agent-evals/bin/build_changes.py --root docs/changes --check` exits 0.
- [ ] **Agent-run**: no caller keeps the old name: `rg -n criteria_heading_choice claude tests` finds nothing (the old change note and plan logs under `docs/` keep it).
- [ ] **Lint-verified**: lint and complexity pass — `bash tests/lint.sh claude/.claude/scripts/lib/plan_format.py claude/.claude/scripts/lib/queue_ticket_text.py tests/scripts/test_verify_prep_queue_ticket.py tests/scripts/test_plan_finalization_checks.py tests/scripts/test_plan_format.py tests/scripts/test_verify_branch_script.py`
- [ ] **Agent-run**: a read-only sweep runs the new reader over every `00-ticket.md` under `~/dev` and `~/dotfiles*` and every queue item, and reports parsed N of M with the stops by cause. No file stops that parsed before. The 12 tickets with several sections give: code-gates-1123 4, code-skill-1122 6, gate-false-positives-nov25 9, herdr-tools-1122 16, review-loop-nov23 10, review-owner-1122 5, review-put-back-nov25 9, review-scope-guard-1126 2, stage-fullcheck-skills-nov25 12, toolkit-prose-1122 7, toolkit-rules-nov22 5, toolkit-scripts-1122 5. The first section's items are a prefix of each.

#### Manual Verification:

- [ ] N/A: the tests run the real readers and the real verify scripts.

---

## Phase 2: Close pass

### Overview

`/close-branch` over the whole branch diff.

### Success Criteria

#### Automated Verification:

- [ ] **Lint-verified**: lint passes on the changed scripts — `bash tests/lint.sh claude/.claude/scripts/lib/plan_format.py claude/.claude/scripts/lib/queue_ticket_text.py tests/scripts/test_verify_prep_queue_ticket.py tests/scripts/test_plan_finalization_checks.py tests/scripts/test_plan_format.py tests/scripts/test_verify_branch_script.py`
- [ ] **Test-verified**: the touched test files pass on the final tree — `python3 tests/parallel_tests.py test_verify_prep_queue_ticket.py test_plan_finalization_checks.py test_plan_format.py test_verify_branch_script.py test_queue_ticket.py`
- [ ] **CI-verified**: the GitHub script-tests run on the pushed hash is green.
- [ ] **Agent-run**: every reviewer finding is fixed, shown wrong, or put to the owner; the fix-diff gate passed; every acceptance criterion maps to a test; the diff size is reported against the estimate (about 20 script lines, 120 test lines); the recap is delivered.

#### Manual Verification:

- [ ] N/A: `/verify-branch` runs the branch-end checks.

## Testing Strategy

Reader tests use inline ticket text. The verify test runs the real `verify-prep` and `verify-log` by subprocess, through the file's existing helpers. Nothing is mocked. The level 2 preference test already there (`test_a_level_2_done_when_wins_over_an_earlier_level_3_acceptance_criteria`) stays unedited, and so does `test_the_first_heading_with_items_wins_when_the_earlier_one_is_empty`.

## Plan Deviations

- Phase 2, 2026-11-29, close pass (no criterion changes): assumed the first-item check stayed in queue_ticket_text.py -> found D12 moved it into plan_format; the spec text now says so.
