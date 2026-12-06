---
type: "Change"
change_type: "fixed"
title: "review_core stops after two fix passes on a check that keeps failing"
description: "review_core verify hands back done with reason check_still_failing and the failed check named once the check fails a third time in a row, in place of asking for another fix_checks pass until the run times out."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T09:30:26-06:00"}
seq: 3
kind: "fix"
components: ["script/review-core"]
evidence: ["bench"]
watches: []
test: "tests/scripts/test_review_core.py::ReviewCoreFailureClassesTest::test_check_the_fixer_cannot_pass_stops_with_the_check_named"
queue: "port-the-lens-split-defect-bar-and-a-fix-checks"
---

## Change

`scripts/review_core.py` counts failing checks in a row in `failed_check_passes` (a passing check resets it). Past
`MAX_CHECK_FIX_PASSES` (2) fix passes, `verify` ends the run with `reason: check_still_failing` and `failed_check` set
to the last check. A `full_check.py` check that hit a setup fault (read from
its receipt) stops at once with `reason: check_setup_fault` and a `blocker`, and no fix pass is sent.

## Evidence

Bench runs where the fixer could not pass the check looped fix_checks until the run timed out.

## Result

A check the fixer cannot pass now ends the run after two fix passes, with the failure named.

## Watch

None: proved by test.

## Back-out

Drop `record_check_failure` and return `fix_checks` on every failing check.
