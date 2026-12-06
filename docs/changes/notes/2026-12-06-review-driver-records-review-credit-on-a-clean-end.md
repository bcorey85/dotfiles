---
type: "Change"
change_type: "added"
title: "review_driver records review credit on a clean end"
description: "review_driver records the reviewed-tree credit the push check reads when the loop ends with no actionable findings, every ask rejected, every fix skipped or at the round cap, and a valid full-check receipt covers the final tree (a passed one at the round cap, any the hand-back gate accepts otherwise, including one the setting skipped); never with an open finding or a blocker."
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
`done` with no blocker and no open finding, the reason is `no_actionable_findings`, `all_asks_rejected`,
`all_fixes_skipped` (the coder skipped every finding as a false positive) or `max_rounds_reached`,
and a valid full-check receipt covers the final tree: a passed one (`capped_review.passed_receipt_covers`) at
`max_rounds_reached`, else any `full_check_receipt.receipt_problem(accepts_skipped=True)` accepts, as the live loop's
hand-back gate does, so a run the suites-on-GitHub setting skipped earns credit. `review_core.py` runs the check once
at a zero-findings ending, where no verify pass ran it, unless a receipt already covers the tree. When the user
rejects every ask, `rule` only marks the final check due; the driver runs it on `--resume` (`review_core.py check-final`)
before it reads the ending.
A clean run with no valid full check records no credit. The result JSON carries `credit`: `recorded` or the reason none was.
`review_core.py` names the done reasons as constants.

## Evidence

None: the git-discipline gate reads this credit before a push, so /review on review_core must write it.

## Result

Not measured.

## Watch

None.

## Back-out

Drop `record_credit` from `review_driver.main`.
