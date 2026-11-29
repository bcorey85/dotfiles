# Design Decisions — moment-price-1129

> Research: ./02-research.md
> Status: 12/12 resolved

Every block below was ruled on 2026-11-29 by the lane session (claude-opus-5-5) under the orchestrating session's
brief, which lets the lane rule on its own recommended choices inside the Done when lines. The one cut Done when
sentence is the orchestrating session's ruling, at the end.

## Queue

- [x] D1. Command line shape — from backend-architect
- [x] D2. Unequal --since/--until counts — from backend-architect
- [x] D3. Identity of one request across ranges — from backend-architect
- [x] D4. A window with no rows — from backend-architect
- [x] D5. Minutes over several ranges — from backend-architect
- [x] D6. Label of a multi-range line — from backend-architect
- [x] D7. --json shape — from backend-architect
- [x] D8. Duplicate identical ranges — from backend-architect
- [x] D9. Which range a stop names — from backend-architect
- [x] D10. Phase order — from backend-architect
- [x] Q1. Subagent requests in flight during a short range — from backend-architect
- [x] Q2. Which meter scenario the skill line needs — from backend-architect

## Resolved

### 1. Command line shape (D1)
- **Choice:** repeated `--since`/`--until`, the nth since with the nth until, and `<file> <range> [<range> ...]` for an export. Both sources take several ranges.
- **Reasoning:** it is the form the ticket names, and the skill shows a form for each source.
- **Alternatives rejected:** a new `--range S..U` option: the ticket's own form would fail. One source only: half of the skill's price step would send a user to a form that stops.
- **Trade-off accepted:** `--since a --since b --until c --until d` is legal, and the pairing is by position.

### 2. Unequal counts (D2)
- **Choice:** usage error, exit 2, that names the form and both counts. An empty string stays a usage error.
- **Reasoning:** it is a command-line fault, as a missing `--until` is today.
- **Alternatives rejected:** `zip`: the extra start is dropped and the line reads too low.
- **Trade-off accepted:** none.

### 3. Identity of one request (D3)
- **Choice:** one ledger query whose `ts` clauses are OR-ed per window, then a Python overlap test with both bounds per window. A row comes back once, so each row is in the result once; an export's merged block ranges are disjoint, so each block is too (plan review ALT, accepted 2026-11-29 by the lane session: no de-duplication helper). One window gives today's exact SQL text.
- **Reasoning:** each row is one request and the query returns each row once, so no key column is needed.
- **Alternatives rejected:** one query per window with the `id` column: a single range would change its SQL and stop text, and N waits add up. One query per merged window: a long request that overlaps two separate windows is counted twice. One query over the hull: a bad row between the windows stops a call that neither window alone would stop.
- **Trade-off accepted:** the lower bound is tested in SQL and again in Python.

### 4. A window with no rows (D4)
- **Choice:** every window needs at least one overlapping row, or the whole call stops. The stop names that window and gives the query for that window alone.
- **Reasoning:** a range that stops today must stop the whole call.
- **Alternatives rejected:** stop only when the union is empty: the line would be a sum of the rest.
- **Trade-off accepted:** one uncollected row stops a four-range call.

### 5. Minutes (D5)
- **Choice:** merge overlapping ranges, add the seconds, round once. Windows merge in time. Export ranges merge by block number, and each merged range is last block's time minus first's. Every range as given passes its own span check first.
- **Reasoning:** shared blocks and requests count once, so shared time does too.
- **Alternatives rejected:** a plain sum: a repeated range doubles the minutes. First to last: it is the defect. Rounding each range: four 20 second ranges read 0 min.
- **Trade-off accepted:** blocks `1-3` and `4-6` share no block, stay two ranges, and read fewer minutes than `1-6`.

### 6. Label (D6)
- **Choice:** every range as given, in command-line order, joined by `, `: `blocks 1-3, 7-9`, `S1..U1, S2..U2`.
- **Reasoning:** the report line shows which turns were priced.
- **Alternatives rejected:** a count with the first and last time: it reads as the whole span. Merged ranges: the line hides what was asked.
- **Trade-off accepted:** four live ranges make a long label.

### 7. JSON shape (D7)
- **Choice:** the same five keys; `label` carries the ranges.
- **Reasoning:** one shape for one and several ranges.
- **Alternatives rejected:** a `ranges` list: it changes the single-range bytes, or makes two shapes that nothing reads.
- **Trade-off accepted:** a reader that wants each range reads the label.

### 8. Duplicate identical ranges (D8)
- **Choice:** accepted, counted once, and the label shows both.
- **Reasoning:** it is full overlap, which counts once.
- **Alternatives rejected:** a stop: an overlap rule with one special case. Dropping it from the label: the line no longer matches the call.
- **Trade-off accepted:** a paste error shows only in the label.

### 9. Which range a stop names (D9)
- **Choice:** the messages stay as they are, each with its own range's text as label. The unread-ledger stop names the session and the combined query.
- **Reasoning:** each message already carries the range text.
- **Alternatives rejected:** a `range 2 of 4` prefix: it changes the single-range text.
- **Trade-off accepted:** none.

### 10. Phase order (D10)
- **Choice:** phase 1 the script, its helper, tests, docstring and change file; phase 2 the hillclimb line, with a stop before any rule-meter arm.
- **Reasoning:** the orchestrating session's brief sets it.
- **Alternatives rejected:** one phase: an unmeasured skill line would hold up the script commit.
- **Trade-off accepted:** none.

### 11. Subagent requests in flight (Q1)
- **Choice:** no `agent_name` filter. The lane reports it to the orchestrating session as a possible queue item.
- **Reasoning:** no Done when line asks for it, and a moment can be a subagent's own cost.
- **Alternatives rejected:** a filter in this change: every live line would change its total.
- **Trade-off accepted:** a subagent request that overlaps a short window is priced in it.

### 12. Meter scenario (Q2)
- **Choice:** decided at the phase 2 stop, after the rule-meter files are read and the cost is predicted.
- **Reasoning:** the brief says to stop and report the cost before any arm.
- **Alternatives rejected:** choosing now: no scenario text has been read.
- **Trade-off accepted:** none.

## Direction & Constraints

- The single-range line, JSON, SQL text and stop messages stay byte for byte as they are (orchestrating session, 2026-11-29).
- A range that fails today stops the whole call with its message (orchestrating session, 2026-11-29).
- All ranges are validated before the ledger runs.
- No package: the interval merge is a few lines, and a package needs the user's yes.
- Never edit a CLAUDE.md, `settings.json` or `orchestration.md`. No full suite on this machine (the user, 2026-11-28); GitHub's script-tests run on the pushed hash is the full check.
- Ruled 2026-11-29 by the lane session on the criteria draft's open questions: a user-only block range among several
  adds 0 calls and does not stop the call, because it does not stop today; no cap on the number of ranges; one query
  serves every window, so an unread ledger stops the whole call with today's `not read` message. Criteria AC1 to AC14
  accepted with no strike.
- Plan review, ruled 2026-11-29 by the lane session: unequal counts print both counts when either flag is given twice or
  more, and a lone flag keeps today's text (AC8 reworded; AC8 is lane-written, not a Done when line). The skill line's
  change note, and the stop when no arms are ruled, are in Phase 2. A merged block range that fails its span check stops
  with the merged range.
- Q2 ruled 2026-11-29 by agent-evals-c3-owner: the rule-meter arms run, on 2 fixtures, after a smoke of 2 runs per arm;
  an agent-evals lane builds and runs them. The skill line and its test are committed on the branch before the arms. The
  export form is measured; the `--since`/`--until` form is written as unmeasured. The change note waits for the finding
  stem and the counts, or CUT. `/verify-branch` waits for the same answer.
- 2026-11-29, lane session: the commit check refused the skill line with no change note, and the change-log build
  refuses a structured note with no proof. So the line and its test stay uncommitted until the finding stem arrives.
- Ruled 2026-11-29 by agent-evals-c3-owner (criteria owner session): the Done when sentence on the hillclimb skill's
  price step is cut, and that part of AC1 is overridden. Basis: finding
  `2026-11-29-hillclimb-repeated-moment-line-shows-no-off-arm` (smoke only, n=16, no off-arm violation, path confound
  open). The skill line and its test are dropped; no change note is written for them.
- Ruled 2026-11-29 by agent-evals-c3-owner: one phase is added. A comma list of block ranges is read as the space list,
  because all 4 off runs of the two fixtures wrote `5-6,14-15` and hit the range error.
- 2026-11-29, lane session: the split is on `,` with no trim. An empty part or a part with a space stops the call with
  that part's message.
- Ruled (b) 2026-11-29 by the lane session under agent-evals-c3-owner's brief: the Phase 1 change note's evidence line reads "and 14 other new tests of this change in `test_moment_price.py` failed" (23 tests added, 15 fail on the old script); the earlier run note that kept the note as it is is withdrawn.
- 2026-11-29, lane session: the close pass added tests, so the count in ruling (b) above is replaced: the Phase 1 change
  note reads "and 19 other new tests of this change" (20 Phase 1 tests fail on the base script).
- 2026-11-29, lane session: AC14 was run live on session 302dfd3b with windows 08:10 to 08:12 and 08:40 to 08:43 UTC:
  7 + 42 = 49 calls, 760,982 + 2,446,096 = 3,207,078 tokens. It passes.
- 2026-11-29, lane session: the smell-reviewer's one nit (no line for `merged_ranges` in the owner list) is in a
  CLAUDE.md, which the brief says never to edit. The proposed line goes in the report to agent-evals-c3-owner.
- 2026-11-29, lane session, correction: the first fix-diff gate left W7 and N1 partial, so by /close-branch it did not
  pass; the second gate, on 64e522d39, left one test string partial. The finding and gate boxes of Phase 3 are open
  again. The verify-log row "/close-branch reports no open finding" was logged as done too early, and the ask on the
  owner-list line was marked ruled on the lane brief's rule; nobody ruled on that ask itself.
- Ruled 2026-11-29 by agent-evals-c3-owner (criteria owner session; not the user): the owner line for `merged_ranges` is
  dropped. Gate 2 did not pass and is not recorded as passed; the phase is accepted on that session's own read of
  64e522d39..1427a316f. The gate box and the "/close-branch reports no open finding" line are overridden: gate 2 NEEDS
  CHANGES, its one test string fixed and not re-gated. The finding box and the recap box are ticked (recap read by that
  session). The verify-log row for that line is logged again as overridden, with the ask ruled by the owner-line ruling.
- 2026-11-29, lane session: GitHub script-tests run 46250692006 on 1427a316f is green. Phase 3 is ticked on the acceptance
  above, not on a passed gate. The overridden verify-log row is measured against origin/weekend-toolkit-fixes-v3, whose
  diff is the 3 files after the 64e522d39 merge. Against fa9e6da0e verify-log refused it, because no branch-wide review
  counts on that tree, and no further review was run, by the same ruling. Gate 2 read 64e522d39; its logged review row
  counts on the 1427a316f tree, whose one test string gate 2 did not read.
