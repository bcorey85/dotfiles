---
type: "Change"
change_type: "fixed"
title: "One verifier row with a test name as its line no longer stops the criteria stage"
description: "A plan-verifier row whose line holds text with no number is kept at line 0 with the text in its evidence; no-criterion's refusal names overridden."
generated: {"by": "claude-code/claude-fable-5-2", "at": "2026-12-07T10:13:56-06:00"}
seq: 12
kind: "fix"
components: ["script/verifier-rows", "script/review-driver"]
evidence: ["census"]
watches: []
test: "tests/scripts/test_verifier_rows.py::CheckedRowsTest.test_a_line_that_names_a_test_keeps_the_row_at_line_zero"
---

## Change

`verifier_rows.normalized` keeps a row whose `line` starts with no number: the line becomes 0 and the text joins the row's evidence. Before, the row raised CriteriaError and `review_driver.py --criteria` returned no rows, gaps or checklist. The refusal of `no-criterion` on a ticket item now names `overridden` with `signoff` as the verdict for an item a recorded ruling moved out.

## Evidence

census

## Result

The criteria stage returns every row when one row names a test as its line.

## Watch

-

## Back-out

Revert the commit.
