---
type: "Change"
change_type: "fixed"
title: "review_core keeps a stopped loop's reason when an ask is ruled"
description: "A reject on an ask after the loop stopped at its round cap no longer rewrites the stop to all_asks_rejected or reopens a fix pass, so a capped loop with a rejected ask no longer earns review credit."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T15:14:02-06:00"}
seq: 20
kind: "fix"
components: ["script/review-core"]
evidence: ["none"]
watches: []
test: "tests/scripts/test_review_core.py::ReviewCoreFailureClassesTest::test_reject_after_round_cap_keeps_the_cap_reason"
asked: ""
proof: []
unmeasured: "found by the dogfood /review of this branch; no intake metric reads a done reason."
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

`review_core.command_rule` records a reject but leaves `phase` and `done_reason` alone when the loop already stopped
for a reason other than `all_asks_rejected`, so a reject never reopens a fix pass. An accept after the round cap does
reopen one: see the note "review_core applies an ask accepted after the round cap". Every stop goes through `stop()`,
and the done reasons are named constants.

## Evidence

None: the dogfood /review of feat/review-core found that `rule` turned a `max_rounds_reached` stop into
`all_asks_rejected`, which `review_driver.credit_refusal` credits.

## Result

Not measured.

## Watch

None.

## Back-out

Drop the `loop_stopped` guard in `command_rule`.
