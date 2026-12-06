---
type: "Change"
change_type: "fixed"
title: "review_core applies fixes before it returns asks"
description: "next_action now orders fix, review, ask, done, so a round-one ask no longer holds back the fixes or the second review round."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T09:50:58-06:00"}
seq: 8
kind: "fix"
components: ["script/review-core"]
evidence: ["none"]
watches: []
test: "tests/scripts/test_review_core.py::ReviewCoreFailureClassesTest::test_round_one_ask_does_not_hold_back_the_fixes"
---

## Change

`next_action` in `scripts/review_core.py` returns the fix action first, then the next review round, then the asks.
`review_driver.run_loop` returns only when every pending ask is one the ruler handed to the user.

## Evidence

None: a port of live /review, which applies fixes and returns asks at the end.

## Result

Not measured.

## Watch

None.

## Back-out

Put the ask branch back ahead of the fix branch in `next_action`.
