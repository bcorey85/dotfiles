---
type: "Change"
change_type: "added"
title: "review_driver records review credit on a clean end"
description: "review_driver records the reviewed-tree credit the push check reads when the loop ends with no actionable findings or every ask rejected, or at the round cap with a passed full check of the final tree, and never with an open finding or a blocker."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T14:54:34-06:00"}
seq: 18
kind: "fix"
components: ["script/review-core"]
evidence: ["none"]
watches: []
test: "tests/scripts/test_review_driver.py::ReviewDriverFailureClassesTest::test_loop_ending_with_an_open_finding_records_no_review_credit"
unmeasured: "the credit is a precondition of a push, not a rate; no intake metric reads it."
---

## Change

`review_driver.record_credit` calls `reviewed_tree.record_reviewed` for `CLAUDE_CODE_SESSION_ID` when the last action is
`done` with no blocker and no open finding, and the reason is `no_actionable_findings` or `all_asks_rejected`, or
`max_rounds_reached` with a valid passed full-check receipt, as `capped_review.effective_status` reads a capped packet.
The result JSON carries `credit`: `recorded` or the reason none was. `review_core.py` names the three done reasons as
constants.

## Evidence

None: the git-discipline gate reads this credit before a push, so /review on review_core must write it.

## Result

Not measured.

## Watch

None.

## Back-out

Drop `record_credit` from `review_driver.main`.
