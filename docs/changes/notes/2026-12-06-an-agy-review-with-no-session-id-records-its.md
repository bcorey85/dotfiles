---
type: "Change"
change_type: "fixed"
title: "An agy review with no session id records its review credit"
description: "review_driver.py records review credit under review-driver/<harness> when no Claude session id is set, so an agy review leaves credit."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-12-06T22:27:33-06:00"}
seq: 41
kind: "fix"
components: ["script/review-driver"]
evidence: ["tests/scripts/test_review_driver.py"]
watches: []
test: "tests/scripts/test_review_driver.py::ReviewDriverFailureClassesTest::test_an_agy_review_with_no_session_id_records_credit_by_the_driver"
---

## Change

`record_review_credit` takes the harness. With no `CLAUDE_CODE_SESSION_ID` it writes a merge-base credit through `review_credit.write_credit` with `by=review-driver/<harness>`, in place of refusing with "no CLAUDE_CODE_SESSION_ID to credit". A session id still records the reviewed tree as before.

## Evidence

Tests: tests/scripts/test_review_driver.py::ReviewDriverFailureClassesTest::test_an_agy_review_with_no_session_id_records_credit_by_the_driver.

## Result

An agy review run with no session id reports `credit: recorded` and the store holds one row by `review-driver/agy`.

## Watch

-

## Back-out

Revert the commit.
