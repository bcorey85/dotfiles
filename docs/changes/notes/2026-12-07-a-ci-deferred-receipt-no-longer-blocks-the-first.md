---
type: "Change"
change_type: "fixed"
title: "A CI-deferred receipt no longer blocks the first push credit"
description: "review_driver checks CI deferral only on a --criteria run, and /close-branch Step 4 says what to do on exit 2."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-07T07:51:11-06:00"}
seq: 5
kind: "fix"
components: ["script/review-driver", "skill/close-branch"]
evidence: ["judgment"]
watches: []
test: "tests/scripts/test_review_driver.py::ReviewDriverFailureClassesTest.test_a_check_deferred_to_ci_earns_credit_without_criteria_and_is_refused_with_them"
---

## Change

A review credit on a `not run (CI)` receipt is refused for lack of green GitHub runs only when the driver ran with `--criteria`. A /code run in a repo that defers its suite to CI records credit, so the push that starts CI is allowed. close-branch Step 4 gains a line for exit 2 with no result JSON and for empty Arguments.

## Evidence

judgment

## Result

The credit and push gates no longer deadlock in a CI-only repo.

## Watch

-

## Back-out

Revert the commit.
