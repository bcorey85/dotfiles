---
type: "Change"
change_type: "changed"
title: "Add plan_edit.py, relay findings counts in code_relay, and guard git index in review loop"
description: "Add plan_edit.py for one-line plan edits, print applied/skipped/open counts from review.out in code_relay.py, and fail review-loop runs if the git index changed."
generated: {"by": "antigravity/gemini", "at": "2026-12-05T08:49:48-06:00"}
seq: 1
kind: "fix"
components: ["script/plan-edit", "skill/code", "script/review-loop-closure"]
evidence: ["test"]
watches: []
test: "tests/scripts/test_plan_edit.py::PlanEditAndRelayCountsTests"
queue: "code-fork-final-report-says-all-findings-applied"
---

## Change

1. Added `claude/.claude/scripts/code/plan_edit.py` (`deviation` and `tick` verbs only; refuses any other edit) and updated `claude/.claude/skills/code/SKILL.md` to call it instead of dispatching a coder for one-line `## Plan Deviations` entries and `## Phase Status` ticks.
2. Updated `claude/.claude/scripts/code/code_relay.py` to append `Findings (from review record): <applied> applied, <skipped> skipped, <open> open` derived from `<run folder>/review.out` whenever a `/code` stop is relayed.
3. Added a read-only git index snapshot (`git diff --cached --raw -z`) at start and end of `run_loop` in `claude/.claude/scripts/review/review_loop_main.py`; if staged index entries differ at loop end, the run stops with `critical-blocker`.

## Evidence

`tests/scripts/test_plan_edit.py` (2/2 pass), `tests/scripts/test_code_relay.py` (37/37 pass), `tests/scripts/test_review_loop_script.py` (399/399 pass), `tests/scripts/test_rule_anchors.py` (4/4 pass), `tests/scripts/test_toolkit_self_location.py` (4/4 pass), `tests/duplicate_code.py` exits 0, and `tests/lint.sh` passes on all changed files.

## Result

One-line plan updates no longer spawn a coder subagent, relayed `/code` stops always show exact applied/skipped/open counts from the review packet, and review-loop runs fail loudly if any step mutates the git index.

## Watch

-

## Back-out

Revert this commit and remove `claude/.claude/scripts/code/plan_edit.py` and `tests/scripts/test_plan_edit.py`.
