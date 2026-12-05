---
type: "Change"
change_type: "added"
title: "Add plan_edit.py for Phase Status ticks and Plan Deviations, and guard review loop against index staging"
description: "Add code/plan_edit.py to tick Phase Status lines and append Plan Deviations bullets without a coder agent, and guard review_loop_script.py against coder passes that stage files without committing."
generated: {"by": "antigravity/gemini", "at": "2026-12-05T08:45:10-06:00"}
seq: 1
kind: "fix"
components: ["script/plan-edit", "script/review-loop-script", "skill/code"]
evidence: ["transcript read"]
watches: []
test: "tests/scripts/test_plan_edit.py::PlanEditTest::test_tick_phase_marks_open_phase_done_and_refuses_already_done"
---

## Change

- Added `claude/.claude/scripts/code/plan_edit.py` (`tick-phase` and `add-deviation`) and wired `claude/.claude/skills/code/SKILL.md` to call it in place of dispatching a coder for one-line `Phase Status` ticks and `Plan Deviations` entries.
- Updated `claude/.claude/scripts/review/review_loop_script.py` (`stop_on_index_change`) to snapshot `git write-tree` before each coder pass and, when HEAD did not move and the index changed, restore the pre-dispatch index (`git read-tree`) and fail the pass.
- Added `tests/scripts/test_plan_edit.py`.

## Evidence

- Session `54dbb1d0` spent 28k–32k tokens per coder just to tick a Phase Status line or add one Plan Deviations line.
- A `/code` review loop converged with every changed file staged in the git index despite the never-stage rule.

## Result

One-line plan edits run in one deterministic script call instead of a coder session, and a review-loop coder pass that stages files without committing has its index restored and fails loudly.

## Watch

None: covered by deterministic unit tests in `tests/scripts/test_plan_edit.py` and `tests/scripts/test_review_loop_script.py`.

## Back-out

Remove `claude/.claude/scripts/code/plan_edit.py` and `tests/scripts/test_plan_edit.py`, revert `code/SKILL.md` and `stop_on_index_change` in `review_loop_script.py`.
