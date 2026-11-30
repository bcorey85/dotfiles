---
type: "Change"
change_type: "added"
title: "herdr-lane-continue prompts each cut-off lane once"
description: "After it prints every lane, herdr-lane-continue sends one prompt to each lane whose last turn was cut off, once per cut-off record, and skips a pane that shows a login line, the reset prompt or typed text."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-29T09:41:20-06:00"}
seq: 8
kind: "fix"
components: ["script/herdr-lane-continue", "script/herdr-wake-limited", "shared/claude-pane-screen", "shared/herdr-agents"]
evidence: ["test"]
watches: []
test: "tests/scripts/test_herdr_lane_continue.py::HerdrLaneContinueTest::test_only_the_cut_off_lane_is_prompted_and_the_finished_one_is_not"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

herdr-lane-continue prompts each cut-off lane once, after the list, under a lock, and keeps the answered cut-offs per session id. The screen helpers of herdr-wake-limited and its herdr-api wrapper moved to shared modules.

## Evidence

Stub-herdr tests cover the prompt, the once-only state, each refusal and each failure exit; the moved helpers have their own tests.

## Result

A lane cut off by a server restart gets one prompt and goes on.

## Watch

None.

## Back-out

Revert the prompt step of herdr-lane-continue; the shared modules stay.
