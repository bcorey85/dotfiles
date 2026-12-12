---
type: "Change"
change_type: "fixed"
title: "Require current review credit before ticking a code phase"
description: "A resumed code phase cannot tick a plan after edits invalidate its review."
generated: {"by": "pi/gpt-6.3-astra", "at": "2026-12-12T08:43:58-06:00"}
seq: 1
kind: "fix"
asked: "2026-12-12: The user selected issue 415 to fix the unreviewed resume tick. The handoff stays in skill prose."
components: ["skill/code"]
evidence: ["tests"]
watches: []
test: "tests/scripts/test_plan_edit.py::PlanEditAndRelayCountsTests.test_tick_refuses_resume_edits_after_review"
---

## Change

`claude/.claude/skills/code/SKILL.md` starts each planned phase with `phase_start.py --phase PLAN N`, including closing phases. At tick, match the plan, phase and base in the checkout and require review credit for the current files recorded since that start. An empty diff still passes.

## Evidence

The regression run with the start record but without the tick guard returned success after a reviewed file changed. The live skill records tree credit through loop_credit.py, not the scripted runner’s review-result.json.

## Result

The same CLI walk now refuses the tick and leaves the plan unchanged. Starting a phase without a plan clears the previous phase binding.

## Watch

-

## Back-out

Revert the phase start, tick check and skill invocation together.
