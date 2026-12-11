---
type: "Change"
change_type: "changed"
title: "The review prompt text moves into review_loop_plan"
description: "The reviewer scope and fix-coder prompt text lives in review_loop_plan.py; review_loop_prompts.py is deleted."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-12-06T22:27:34-06:00"}
seq: 43
kind: "fix"
components: ["script/review-loop-plan", "script/review-driver"]
evidence: ["tests/scripts/test_review_driver.py", "tests/scripts/test_change_removal.py"]
watches: []
test: "tests/scripts/test_review_driver.py::ReviewDriverFailureClassesTest::test_every_fix_prompt_carries_the_comment_rule"
---

## Change

`review_loop_plan.py` holds the prompt constants and functions of `review_loop_prompts.py`, which is deleted. `review_scope_lines` loses its unused `open_asks` argument and `coder_prompt` its unused small-items argument. `review_driver.py` calls `review_loop_plan`. The scripts owner line names `review_loop_plan.py`.

## Evidence

Tests: tests/scripts/test_review_driver.py::ReviewDriverFailureClassesTest::test_every_fix_prompt_carries_the_comment_rule.

## Result

The driver's reviewer and coder prompts are unchanged; no module named `review_loop_prompts` remains.

## Watch

-

## Back-out

Revert the commit.
