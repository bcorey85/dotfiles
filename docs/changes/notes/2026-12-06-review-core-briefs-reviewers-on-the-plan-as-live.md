---
type: "Change"
change_type: "added"
title: "review_core briefs reviewers on the plan as live /review does"
description: "review_core and review_driver take --plan and --phase; each reviewer gets live /review's plan brief, with the caller notes as its handoff, and the test-reviewer gets the plan's test strategy."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T09:40:01-06:00"}
seq: 4
kind: "fix"
components: ["script/review-core"]
evidence: ["none"]
watches: []
test: ""
queue: "port-the-lens-split-defect-bar-and-a-fix-checks"
---

## Change

`scripts/review_core.py start` takes `--plan` (repo-relative) and `--phase` and puts both on the review action.
`scripts/review_driver.py` renders them through `review_loop_prompt_file.reviewer_brief`, with the caller notes as the
handoff, and gives the test-reviewer `review_loop_prompts.TEST_STRATEGY_RULE` and the plan's
`plan_format.test_strategy_section`. Without a plan the prompt keeps its `Caller notes:` line.

## Evidence

None: a port of live /review's behavior, for parity before a swap bench.

## Result

Not measured.

## Watch

None.

## Back-out

Drop `--plan` and `--phase` from the driver call.
