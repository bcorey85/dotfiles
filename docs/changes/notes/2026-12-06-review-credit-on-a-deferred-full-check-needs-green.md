---
type: "Change"
change_type: "fixed"
title: "Review credit on a deferred full check needs green CI runs"
description: "review_driver.py refuses credit when the full check deferred to CI and a GitHub run on the tree is not green; ci_run owns the run-list read."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-12-06T22:27:34-06:00"}
seq: 42
kind: "fix"
components: ["script/review-driver", "script/ci-run", "script/github-run", "script/branch-ci", "script/verify-common"]
evidence: ["tests/scripts/test_review_driver.py", "tests/scripts/test_ci_run.py"]
watches: []
test: "tests/scripts/test_review_driver.py::ReviewDriverFailureClassesTest::test_a_check_deferred_to_ci_earns_no_credit_while_a_run_on_the_tree_failed"
---

## Change

`credit_refusal` reads the newest receipt after it passes. A `not run (CI)` receipt with a non-empty `ci_run.head_tree_runs_reason` returns `the full check defers to CI and <why>`; at the round cap the same receipt is credited only when that reason is empty. The run-list read moved from `verify_common.py` into `ci_run.head_tree_run_state` and `head_tree_runs_reason`; `verify_common.full_check_state` calls it. `github_run.py` owns `COMPLETED`, `SUCCESS`, `SKIPPED`, `NO_VERDICT_CONCLUSIONS` and `RUN_LIMIT`, which `branch_ci.py` imports.

## Evidence

Tests: tests/scripts/test_review_driver.py::ReviewDriverFailureClassesTest::test_a_check_deferred_to_ci_earns_no_credit_while_a_run_on_the_tree_failed, tests/scripts/test_ci_run.py::HeadTreeRunsTest.

## Result

A deferred check with a failed run on the tree earns no credit; green runs earn it.

## Watch

-

## Back-out

Revert the commit.
