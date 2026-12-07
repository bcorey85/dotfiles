---
type: "Change"
change_type: "fixed"
title: "Review loop puts back a fix pass that removes a transaction or lock"
description: "The review loop puts back a fix pass that removes a transaction or a lock, and stops for a person."
generated: {"by": "claude-code/claude-fable-5-2", "at": "2026-12-07T11:29:20-06:00"}
seq: 12
kind: "fix"
components: ["agent/review-loop"]
evidence: ["census"]
watches: []
test: "tests/scripts/test_review_core.py::ReviewCoreFailureClassesTest.test_fix_pass_that_removes_a_transaction_is_put_back_and_stops"
queue: "223"
---

## Change

`review_core.py verify` reads the lines a fix pass removed since the last accepted tree (`review/guard_removal.py`). When a removed source line names a transaction or a lock and the pass wrote that word in no other code line, the loop puts the whole pass back and stops with reason `fix_removed_guard` and a blocker that names the line. Removed import lines, comment-only lines of every comment style and triple-quoted string lines are not counted; a Python triple-quoted line that holds `for update` or `savepoint` still is. The word list also reads `with_for_update` and `BeginTx`. The finding stays open, so the run earns no review credit.

## Evidence

census: one review-core run where a smell finding called a transaction around one write redundant, the fix pass removed it, the suite passed inside the test transaction, and production broke.

## Result

A planted run (a write path that needs a surrounding transaction, a fix finding that calls it redundant, a pass that removes it) ends `fix_removed_guard` with the file put back. A block moved to another form or file is not counted. A removed null guard or other plain check is not detected.

## Watch

-

## Back-out

Revert the commit; `guard_removal.py` has no other caller.

`scripts/CLAUDE.md` names the owners: `review/guard_removal.py`, `review/stray_guard.py` `accepted_tree` and `changed_paths`, and `review/review_core.py` `merge_finding`.
