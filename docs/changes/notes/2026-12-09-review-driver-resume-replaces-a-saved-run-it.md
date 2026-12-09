---
type: "Change"
change_type: "fixed"
title: "review_driver --resume replaces a saved run it cannot continue with a new run"
description: "review_driver --resume over a done run that has no review credit starts a new run that takes the resume findings, in place of refusing."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-12-09T07:09:46-06:00"}
seq: 1
kind: "fix"
components: ["script/review-driver"]
evidence: ["judgment"]
watches: []
test: "tests/scripts/test_review_driver.py::ReviewDriverFailureClassesTest.test_resume_over_a_done_run_with_no_credit_starts_a_new_run_that_takes_the_resume_findings"
---

## Change

`scripts/review/review_driver.py`: `--resume` over a saved run whose result is done and that cannot be re-credited (`resume_refusal`) starts a new run, and the new run takes the resume findings.

## Evidence

judgment

## Result

A resume over a done run with no credit reviews again as a new run instead of stopping. No meter run: the behavior is a control-flow rule covered by the named test.

## Watch

None set.

## Back-out

Revert this commit.
