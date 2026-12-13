---
type: "Change"
change_type: "fixed"
title: "Goal-blind research refuses a reply that did not finish"
description: "A spec-* agent reply whose subtype is not success stops the research script instead of passing as done."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-12T21:26:56-06:00"}
seq: 58
kind: "fix"
components: ["script/goal-blind-research", "skill/eng-spec"]
evidence: ["reproduction"]
watches: []
test: "tests/scripts/test_goal_blind_research.py::TestGoalBlindResearch.test_a_research_reply_that_stopped_at_its_turn_cap_is_not_reported_written"
---

## Change

`skills/eng-spec/scripts/goal_blind_research.py` raises on an explicit `subtype` other than `success`; a reply with no subtype reads as before. Phase 2 of /eng-spec runs the script once in the background, reads its output at the exit notice, and on a cancel stops the script before it deletes `01-questions.md`.

Rule files: `claude/.claude/skills/eng-spec/phases/2-research.md`.

## Evidence

A turn-capped agent can leave a partial `02-research.md` and a reply with `is_error` false; the script printed it as written.

## Result

The turn-capped reply exits non-zero naming its subtype.

## Watch

-

## Back-out

Revert the change.
