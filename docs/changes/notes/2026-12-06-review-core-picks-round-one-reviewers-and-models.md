---
type: "Change"
change_type: "changed"
title: "review_core picks round-one reviewers and models as live /review does"
description: "review_core's first round picks reviewers through review_loop_plan.first_round_plan, and reads each role's model from its agent file."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T15:29:03-06:00"}
seq: 26
kind: "fix"
components: ["script/review-core"]
evidence: ["none"]
watches: []
test: "tests/scripts/test_review_core.py::ReviewCoreFailureClassesTest::test_large_change_with_tests_adds_the_test_and_smell_reviewers"
asked: ""
proof: []
unmeasured: "found by the /close-branch smell review of this branch as a second copy of live /review's rules; no run compares reviewer picks."
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

`review_core.select_reviewers` calls `review_loop_plan.first_round_plan` on the `base_scope` result. The
test-reviewer runs only on a large change that has tests; then the code-reviewer reads the non-test files.
`review_driver.model_for_role` reads `model:` from the agent file in place of its own table; `--model`, `--review-model` and `--fix-model` still override it.

## Evidence

None: the /close-branch smell-reviewer found review_core held its own copy of rules that `source_paths` owns.

## Result

Not measured.

## Watch

None.

## Back-out

Revert the `select_reviewers` and `model_for_role` hunks.
