# Design Decisions — ticket-criteria-sections-1128

> Research: ./02-research.md
> Status: 12/12 resolved

Ruler for entries 1 to 10: the lane session, 2026-11-28, under the orchestrating session's brief (rule on recommended choices inside the Done when lines and log them). Depth: STANDARD, backend only.

## Queue

- [x] D1. Shape of the chooser — from backend-architect
- [x] D2. Criteria headings at mixed levels — from backend-architect
- [x] D3. Tests for the nested shape — from backend-architect
- [x] D4. One of several same-level sections is empty — from backend-architect
- [x] D5. Criteria headings in a fence or under Comments — from backend-architect
- [x] D6. verify-log missing-row message — from backend-architect
- [x] D7. Drift row location — from backend-architect
- [x] D8. Finished plans whose ticket now yields more criteria — from backend-architect
- [x] D9. A later section that does not parse — DESIGN GAP from finalization
- [x] D10. Same-level headings with different names — BLOCKER from plan review round 1
- [x] D11. Old name in dated records, and a capped review with only fix findings — ruled by session agent-evals-c3-owner
- [x] D12. Text before a section's first top-level item — from the Phase 1 review

## Resolved

### 1. Shape of the chooser (D1)
- **Choice:** replace `criteria_heading_choice` with one owner `criteria_sections(lines, name)` that returns `[(heading index, items)]`, every section with items at the chosen level, in document order. `ticket_criteria` flattens it. `criteria_span` takes the first pair.
- **Reasoning:** one chooser decides the level for both callers.
- **Alternatives rejected:** a second heading scan in `ticket_criteria` (two choosers can disagree on the level); `(indexes, items)` under the old name (indexes lose their items, so a caller can pair them wrong); joining bodies (a prose section beside a bullet section stops parsing).
- **Trade-off accepted:** a rename at two call sites.

### 2. Criteria headings at mixed levels (D2)
- **Choice:** keep the preference. The highest level that holds items is chosen; lower-level sections are not read.
- **Reasoning:** the second Done when line permits it kept; `Ticket #n` numbers of existing tickets stay a prefix of the new ones.
- **Alternatives rejected:** read both levels (renumbers `Ticket #n` in recorded rulings); raise on mixed levels (stops a shape a test accepts today, with no real input).
- **Trade-off accepted:** a lower-level section in a mixed ticket stays unread. The census found none.

### 3. Tests for the nested shape (D3)
- **Choice:** test both readings. A level 3 section under a different level 2 heading is not read beside a level 2 section. A level 3 criteria heading inside the level 2 criteria section stops with its line, as today.
- **Reasoning:** covers each reading of the second Done when line.
- **Alternatives rejected:** only the first (the literal nested shape has no test).
- **Trade-off accepted:** one more test.

### 4. Empty section among several (D4)
- **Choice:** skip it, as today, and pin it with a test.
- **Reasoning:** an empty heading beside a filled one works today; the Size rule bars code for a case no session hit. Census: none.
- **Alternatives rejected:** raise (stops tickets that work today).
- **Trade-off accepted:** an empty section in a batch ticket is not reported.

### 5. Headings in a fence or under Comments (D5)
- **Choice:** no handling.
- **Reasoning:** no real case; an extra criterion fails loudly by its text, a skip would drop one silently.
- **Alternatives rejected:** skip fenced headings (a new silent drop).
- **Trade-off accepted:** a fenced same-level heading now adds a criterion.

### 6. verify-log missing-row message (D6)
- **Choice:** leave it. It names each missed item by its `Ticket #n` label.
- **Reasoning:** the dispatch the rows answer lists each label with its text, so the label identifies the item.
- **Alternatives rejected:** add the text to the error (a second file and message tests changed for text already shown).
- **Trade-off accepted:** the reader looks the label up in the dispatch.

### 7. Drift row location (D7)
- **Choice:** leave it: criterion number plus the first 100 characters.
- **Reasoning:** it already names the missed item. A test pins it for a criterion in the second section.
- **Alternatives rejected:** a source line per entry (a new field in six readers).
- **Trade-off accepted:** the reader searches the ticket for the text.

### 8. Finished plans (D8)
- **Choice:** leave them and list them in the change note.
- **Reasoning:** all six are finished and their branches have no worktree: code-gates-1123, code-skill-1122, review-loop-nov23, review-owner-1122, review-put-back-nov25, toolkit-prose-1122. Their criteria are not this plan's to rule on.
- **Alternatives rejected:** edit their criteria files (a ruling this plan has no authority for).
- **Trade-off accepted:** a rerun of `plan_check.py check` on one of them fails, naming the criterion.

### 9. A later section that does not parse (D9)
- **Choice:** raise the existing `name:line:` error.
- **Reasoning:** skipping it is the silent loss this ticket removes. Census: none.
- **Alternatives rejected:** skip the section (its items ship unchecked).
- **Trade-off accepted:** a ticket that passes today on its first section alone stops in `verify-prep`, the drift check and, when it names no queue item, the owner check, naming the bad line.

### 10. Same-level headings with different names (D10)
- **Choice:** they are read together too. `## Requirements` beside `## Acceptance Criteria`, or `## Done when` beside `## Acceptance Criteria`, yields both sections' items in document order. Ruled by the lane session, 2026-11-28.
- **Reasoning:** the first Done when line says "several criteria sections at the same level" and names no heading text. Narrowing it to equal names would cut it. The pick rule two tests pin is the 2026-11-15 note's "old pick rule", not a user's criterion.
- **Alternatives rejected:** merge only headings with the same text (narrows the Done when line and keeps the silent drop).
- **Trade-off accepted:** two existing tests change their expected value, and a ticket with both sections owes rows for both. No real ticket on this machine mixes names.

### 11. Old name in dated records, and a capped review with only fix findings (D11)
- **Choice:** (a) dated change notes and the plan folders' records keep the old name `criteria_heading_choice`, so line 17 of the 2026-11-28 queue-ticket note is restored to its text at 5811e6357. (b) Standing for this lane: a capped review that leaves only `fix` findings and changes no Done when line is fixed and logged with no ask. Ruled by session agent-evals-c3-owner, 2026-11-29.
- **Reasoning:** a dated note records the name as it was written. A fix finding that leaves every Done when line as it is needs no ruling.
- **Alternatives rejected:** rename in dated notes; file an ask for each fix finding.
- **Trade-off accepted:** the note names a function the code no longer has.

### 12. Text before a section's first top-level item (D12)
- **Choice:** it stops with `name:line:`, in every section that is read, the only section included. Ruled by the lane session, 2026-11-29.
- **Reasoning:** column-0 prose there stops already; only indented text was dropped without a message, and AC7 says a later section that does not parse is never skipped. One check serves both readers.
- **Alternatives rejected:** check only a section with no items (an indented bullet before a top-level one is still lost).
- **Trade-off accepted:** a ticket with indented text before its first item stops, naming the line. No text on this machine does: 1,716 of 1,845 parse before and after.

## Direction & Constraints

- The criteria file was checked first, as the ticket asks. It does not cover the gap: with a criteria heading present the reader never falls back to it, and the drift check goes only from ticket to file. Nine later items in the six plans above are in no criteria file.
- Census: 12 distinct tickets with more than one criteria heading (the first count of 13 was a miscount). All at one level, every section parses, none empty.
- `queue_ticket.py` keeps its refusal of a second criteria heading. This change makes same-level removal possible only if `item_context` also cuts every section read; a heading at another level must still be refused. No queue item has two, so nothing needs it.
- `docs/plans/code-gates-1123/spec.md:29-31` writes `Ticket #2` for queue item 2, which is criterion 2 only from this change on; the drift check reads it that way from now on. It is a finished plan.
- A verify context saved before the change still gates on its old labels until `verify-prep` runs again.
- Criteria agent's open questions, ruled by the lane session, 2026-11-28, inside the Done when lines: an unread lower-level section (AC5) and a skipped empty section (AC6) stay unreported, as decisions 2 and 4 say; a fenced criteria heading gets no handling (decision 5); a verify context saved before the change stays as it is, because the next `verify-prep` run replaces it. AC3 to AC11 restate decisions 1 to 9 and stay.
