---
type: "Change"
change_type: "fixed"
title: "review_driver's fixer edits a wrong comment, never the code"
description: "The review_driver fix brief tells the coder to fix a wrong, stale or misleading comment by editing or deleting it, never by changing code behavior to make the comment true."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T11:35:52-06:00"}
seq: 16
kind: "fix"
components: ["script/review-core"]
evidence: ["bench"]
watches: []
test: "tests/scripts/test_review_driver.py::ReviewDriverFailureClassesTest::test_comment_finding_gives_the_fixer_the_comment_rule"
---

## Change

`review_driver.fix_prompt` appends `COMMENT_FINDING_RULE` after the live `coder_prompt` brief: a finding about a comment's wording or claim is fixed in the comment; a finding that the code is wrong and the comment right is a code finding.

## Evidence

A sealed bench run: a reviewer said a comment's claim did not hold, and the fixer changed the code so the comment became true, which shipped a new bug unseen.

## Result

Not measured. The rule is unmeasured by rule-meter: the lane ran no paid model runs; the bench rerun measures it.

## Watch

None.

## Back-out

Drop `COMMENT_FINDING_RULE` and its append in `fix_prompt`.
