---
type: "Change"
change_type: "fixed"
title: "review_core applies an ask accepted after the round cap"
description: "An ask accepted after the loop stopped at its round cap now runs the fix pass, then stops again as max_rounds_reached; an accept after any other stop is only recorded."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T15:27:41-06:00"}
seq: 23
kind: "fix"
components: ["script/review-core"]
evidence: ["none"]
watches: []
test: "tests/scripts/test_review_core.py::ReviewCoreFailureClassesTest::test_accept_after_round_cap_applies_the_fix_and_keeps_the_cap_reason"
asked: ""
proof: []
unmeasured: "found by the /close-branch review of this branch; no metric counts accepted asks that were dropped."
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

`review_core.command_rule` sets the phase to fix only when an accept lands on a loop stopped with
`max_rounds_reached`, and saves that reason as `resume_reason`. An accept after any other stop (for example
`check_still_failing`) is only recorded. `command_verify` stops again with `max_rounds_reached` after the fix pass; a
pass with no code change stops with that same popped reason, so a skipped accepted ask still ends
`max_rounds_reached`.

## Evidence

None: the /close-branch code-reviewer found that an accept after the round cap was recorded but never fixed.

## Result

Not measured.

## Watch

None.

## Back-out

Drop the `resume_reason` branch from `command_rule` and `command_verify`.
