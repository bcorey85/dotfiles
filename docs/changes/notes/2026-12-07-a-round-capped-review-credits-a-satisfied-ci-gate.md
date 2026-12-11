---
type: "Change"
change_type: "fixed"
title: "A round-capped review credits a satisfied CI-gate full check"
description: "At the round cap, review_driver credits a passed full check or a full_check --ci-gate run that verifies the final tree; full_check marks the CI-gate receipt with ci_gate."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-07T07:12:50-06:00"}
seq: 3
kind: "fix"
components: ["script/review-driver", "script/full-check"]
evidence: ["judgment"]
watches: []
test: "tests/scripts/test_review_driver.py::ReviewDriverFailureClassesTest.test_round_cap_is_credited_on_a_ci_gate_check_and_refused_on_a_check_that_found_nothing_to_run"
---

## Change

`full_check.py` writes `ci_gate: true` on the receipt of a run a caller ruled the test gate. `round_cap_coverage_problem` credits a round-capped tree on a passed receipt or a satisfied CI-gate one. Any other satisfied result (no check found, lint only, expected red) and a caller's skip are still refused; the suites-on-GitHub setting skip keeps its suite-or-CI rule.

## Evidence

agent-evals #187: every round-capped run with a `--ci-gate` check was refused with `no passed full check covers the final tree`.

## Result

test_review_driver, test_review_core and test_review_credit pass. No new test: the refusal is visible to the caller and loses no work.

## Watch

None.

## Back-out

Revert the commit; round-capped runs again need a `passed` result.
