---
type: "Change"
change_type: "fixed"
title: "one check decides the lane-continue prompt"
description: "cut_off_turn and human_turn_lookup now share one test for the herdr-lane-continue prompt, so a reminder block before the marker no longer splits them."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-11-29T18:03:00-06:00"}
seq: 7
kind: "fix"
components: ["script/cut-off-turn", "script/human-turn-lookup", "script/lane-status"]
evidence: ["tests"]
watches: []
test: "tests/scripts/test_cut_off_turn.py::CutOffTurnTest::test_the_commands_own_prompt_after_a_reminder_block_is_not_judged"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

`cut_off_turn.is_own_prompt_text` reads the user's words of a text (reminder and pasted blocks left out) and tests for the herdr-lane-continue marker. `cut_off_turn` judges a record by it, and `human_turn_lookup.human_text` calls it, so both agree when a reminder block comes first. `lane_status` asks `herdr_agents.is_waiting` in place of its own copy of the idle and done statuses.

## Evidence

Tests:

- `tests/scripts/test_cut_off_turn.py::CutOffTurnTest::test_the_commands_own_prompt_after_a_reminder_block_is_not_judged`

## Result

Before, a lane-continue prompt with a reminder block first was judged a typed prompt by `cut_off_turn` (the turn read as cut off) while `human_turn_lookup` skipped it. Now both skip it.

## Watch

—

## Back-out

Revert the change; the two modules decide the prompt separately again.
