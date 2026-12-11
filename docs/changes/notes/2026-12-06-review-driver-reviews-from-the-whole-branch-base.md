---
type: "Change"
change_type: "changed"
title: "review_driver reviews from the whole-branch base and writes credit only"
description: "review_driver reviews from the whole-branch merge base and writes review credit only; its round-cap and receipt helpers move to their own modules."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T23:02:16-06:00"}
seq: 41
kind: "fix"
components: ["script/review-driver", "script/verify-log", "script/suite-receipt"]
evidence: ["tests"]
watches: []
test: "tests/scripts/test_review_driver.py::ReviewDriverFailureClassesTest.test_after_a_conflicted_merge_of_master_the_default_base_is_the_branch_merge_base"
---

## Change

- `scripts/review/review_driver.py`: the default base is `review_credit.review_base` (merge-base of the default branch and HEAD), so a lane that merged master with a hand-resolved conflict reviews without a merge-conflict stop.
- `record_review_credit` and `verify-log review` write through `review_credit.write_credit` only; with no session id the credit is written with the default author.
- The round-cap coverage helpers move to `scripts/review/round_cap_coverage.py`; the suite-receipt reader moves to `scripts/lib/suite_receipts.py`, and `tools/suite_receipt.py` imports it.
- review_driver.py is 789 lines.

## Evidence

tests

## Result

The push denial and the review driver agree on the base: the denial names no base, and the driver starts from the whole branch.

## Watch

-

## Back-out

Revert this commit; the driver returns to the saved-HEAD base and the old store writes.
