---
type: "Change"
change_type: "fixed"
title: "A herdr-lane-continue prompt is no longer read as the user's ruling"
description: "human_turn_lookup refuses a human-origin turn whose text starts with the herdr-lane-continue marker, so ruling_relay no longer records that prompt as the user's ruling."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-29T10:34:02-06:00"}
seq: 10
kind: "fix"
components: ["shared/human-turn-lookup", "script/herdr-lane-continue"]
evidence: ["test"]
watches: []
test: "tests/scripts/test_human_turn_lookup.py::HumanTurnLookupTest::test_the_lane_continue_prompt_is_not_a_user_turn"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

`human_turn_of_line` in `lib/human_turn_lookup.py` returns no turn when the text starts with `cut_off_turn.PROMPT_MARKER`, the marker `herdr-lane-continue` puts on the prompt it types into a pane. That prompt's transcript row carries the human origin, so a relay could back a ruling with it. The marker is imported from `cut_off_turn`, its owner.

## Evidence

Tests in `tests/scripts/test_human_turn_lookup.py`: a transcript whose only human-origin turn is the prompt is refused, also with leading whitespace or a reminder before the marker; a real turn typed before the ask, with the prompt after it, is refused; a real turn after the prompt backs the relay. The first two fail without the change; the last pins that a later real turn still counts.

## Result

The lookup skips the prompt. The 167 tests in `test_human_turn_lookup.py`, `test_ruling_relay.py`, `test_cut_off_turn.py` and `test_herdr_lane_continue.py` pass.

## Watch

None. Prompts that `herdr-wake-limited` and `herdr-phase-change` send are not covered by this change.

## Back-out

Revert the commit.
