---
type: "Change"
change_type: "fixed"
title: "review_core puts back only the stray files when the check passes without them"
description: "A fix pass that edits files outside the review scope keeps its in-scope fixes when the check passes with only those files put back."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-08T13:44:32-06:00"}
seq: 8
kind: "fix"
components: ["script/review-core"]
evidence: ["sightings"]
watches: []
test: "tests/scripts/test_review_core.py::ReviewCoreFailureClassesTest.test_stray_put_back_keeps_the_in_scope_fix_when_the_check_passes_without_it"
---

## Change

`review_core.py verify` no longer puts back a whole fix pass for a stray file at once. It puts back only the stray
files (outside the scope, existing lines changed or deleted) to the last accepted tree and runs the check on the rest.
Their diff is saved first, as `<state>.round<N>-stray-put-back.diff`, so a killed check loses nothing. When the check
passes, the rest of the pass is kept and the verify goes on with that check result. A `full_check.py` check counts
only when its receipt shows a satisfied, unskipped run with a step that runs tests
(`full_check_receipt.run_tested_tree`); a skipped or test-free run exits 0 but keeps nothing. When the check fails or
ran no test, or the run has no check command, the whole pass goes back to `accepted_tree` and the loop stops with
`stray_files` as before. The pass stays one unit for that decision: a kept rest is a tree a check that ran accepted
without the strays, so no kept edit calls code the put-back removed unseen. The verify output adds
`stray_put_back_diff` and fills `check` on a stray stop. A pass that removed a transaction or a lock is found before
the stray put-back: it goes back whole, strays included in the undone diff, and no check runs. A guard the pass moved
into a stray file shows up only after the stray put-back, so there the check runs and its result is dropped.

## Evidence

Two sightings (2026-12-07 work review, 2026-12-08 dotfiles fix/verifier-dry-run round 1): an out-of-scope edit made
the loop discard every in-scope fix of the pass, which had to be redone by hand. Queue item agent-evals #304.

## Result

The new test fails on the old `review_core.py` and passes on the new one; `test_review_core.py` and
`test_review_driver.py`, `test_full_check.py` and `test_full_check_receipt.py` 254/254; a second `test_review_core.py` test pins the whole put-back when a `full_check.py` run was skipped.

## Watch

None.

## Back-out

Revert the commit.
