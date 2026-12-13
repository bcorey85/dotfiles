---
type: "Change"
change_type: "fixed"
title: "A /close-branch phase ticks only on branch-exit review credit"
description: "plan_edit.py tick refuses a Close pass or Recap phase unless the current review credit was recorded by a branch-exit review loop; a phase review, a phase-review receipt or an unchanged tree no longer ticks it."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-13T12:38:50-06:00"}
seq: 8
origin: "bench"
kind: "fix"
components: ["script/plan-edit"]
evidence: ["bench run", "tests"]
watches: []
test: "tests/scripts/test_plan_edit.py::PlanEditAndRelayCountsTests.test_tick_of_close_pass_needs_branch_exit_credit"
queue: "582"
---

## Change

`plan_edit.py tick` on a phase whose Phase Status title makes it a /close-branch phase (Close pass, legacy Recap) accepts only current review credit with review scope branch-exit. The no-change and phase-review-receipt early passes no longer apply to it. The refusal names /close-branch Step 4, the review loop with scope branch-exit. Other phases, legacy Refactor pass, Test audit and Verify pass included, tick as before.

## Evidence

In a headless /code bench run (RAWKIT t2, dotfiles 7d4555493), the close pass stopped. On resume, /code ran a phase review (test-reviewer only, scope phase), and tick accepted that credit. /close-branch Step 4 never ran, so the branch closed with no code review.

## Result

The new test refuses tick on an unchanged tree and on phase-scope credit, and ticks on branch-exit credit. test_plan_edit, test_code_phase, test_fork_close_pass and test_fork_review_gate: 105 tests, 0 failures; full local suite after merging master and ruff-formatting `plan_edit.py`: 6340 tests, 0 failures, lint green. The same diff applies cleanly to plan_edit.py at 7d4555493, for Bench #6's replay.

## Watch

A /code run that stops on this refusal after a close pass, where /close-branch Step 4 ran and recorded no branch-exit credit.

## Back-out

Revert the plan_edit.py change and its test together.
