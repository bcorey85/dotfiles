---
type: "Change"
change_type: "fixed"
title: "review_driver fails a step on a prose reviewer reply"
description: "A reviewer reply with no findings list is retried once, then the driver stops with an error; it is never recorded as zero findings."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T09:51:00-06:00"}
seq: 9
kind: "fix"
components: ["script/review-core"]
evidence: ["none"]
watches: []
test: "tests/scripts/test_review_driver.py::ReviewDriverFailureClassesTest::test_prose_reviewer_reply_fails_the_step_and_is_not_recorded_clean"
---

## Change

`reviewer_findings` in `scripts/review_driver.py` asks the reviewer twice for a findings list, then raises.

## Evidence

None: the parity audit of 2cd4e5d27 found a prose reply recorded as a clean round.

## Result

Not measured.

## Watch

None.

## Back-out

Restore the single call and `reply.get("findings", [])`.
