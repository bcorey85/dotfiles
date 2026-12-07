---
type: "Change"
change_type: "fixed"
title: "A round-capped review credits a satisfied CI-gate full check"
description: "At the round cap, review_driver credits any satisfied full-check receipt for the final tree, so a full_check --ci-gate run that verifies the tree earns the credit; a caller's skip still does not."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-07T07:12:50-06:00"}
seq: 3
kind: "fix"
components: ["script/review-driver"]
evidence: ["judgment"]
watches: []
test: ""
---

## Change

`round_cap_coverage_problem` no longer asks for the result `passed`. A valid, satisfied, unskipped receipt covers the final tree, which a `--ci-gate` run that verifies the tree is. The suites-on-GitHub setting skip keeps its suite-or-CI rule; a caller's skip is still refused.

## Evidence

agent-evals #187: every round-capped run with a `--ci-gate` check was refused with `no passed full check covers the final tree`.

## Result

test_review_driver, test_review_core and test_review_credit pass. No new test: the refusal is visible to the caller and loses no work.

## Watch

None.

## Back-out

Revert the commit; round-capped runs again need a `passed` result.
