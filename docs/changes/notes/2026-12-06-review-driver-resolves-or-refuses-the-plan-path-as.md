---
type: "Change"
change_type: "fixed"
title: "review_driver resolves or refuses the plan path as the run starts"
description: "review_driver reads the plan through review_launch.launch_plan once, inside the launch error guard, so a bad plan path stops the run with the launch error."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T15:27:41-06:00"}
seq: 25
kind: "fix"
components: ["script/review-core"]
evidence: ["none"]
watches: []
test: "tests/scripts/test_review_driver.py::ReviewDriverFailureClassesTest::test_plan_outside_the_repo_exits_2"
asked: ""
proof: []
unmeasured: "found by the /close-branch review of this branch; no run has passed a bad plan path yet."
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

`review_driver.main` calls `review_launch.launch_plan` inside the `LaunchError` guard and drops the second lookup
that ran outside it.

## Evidence

None: the /close-branch code-reviewer found the second lookup could raise past the guard.

## Result

Not measured.

## Watch

None.

## Back-out

Restore the lookup after the guard.
