---
type: "Change"
change_type: "fixed"
title: "review_core keeps the coder's skip reasons across a failing check or a no-change pass"
description: "A finding the coder skipped stays skipped with its reason when the check fails after the fix pass, and when the coder changed nothing, in place of reading as fixed or open."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T15:14:02-06:00"}
seq: 21
kind: "fix"
components: ["script/review-core"]
evidence: ["none"]
watches: []
test: "tests/scripts/test_review_core.py::ReviewCoreFailureClassesTest::test_skip_survives_a_failing_check_then_passing_verify"
asked: ""
proof: []
unmeasured: "found by the dogfood /review of this branch; no intake metric reads a skip reason."
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

`review_core.command_verify` holds the `--skipped` reasons in the state's `pending_skips` until a verify settles the
pass, so a check-fix pass that passes no skip file keeps them. A pass that changes nothing marks the skipped findings
`skipped` with their reasons before it stops on `no_code_change`.

## Evidence

None: the dogfood /review of feat/review-core found both losses.

## Result

Not measured.

## Watch

None.

## Back-out

Read the skips from `--skipped` alone and drop `apply_skips` from the no-change branch.
