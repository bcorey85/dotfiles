---
type: "Change"
change_type: "added"
title: "herdr-lane-continue lists each lane's last turn"
description: "herdr-lane-continue prints one line per lane saying whether its Claude session's last turn was cut off, finished, an API error, interrupted or a pending question; it sends nothing to a pane."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-29T09:25:54-06:00"}
seq: 7
kind: "fix"
components: ["script/herdr-lane-continue", "shared/cut-off-turn"]
evidence: ["test"]
watches: []
test: "tests/scripts/test_cut_off_turn.py::CutOffTurnTest::test_a_notification_of_any_status_after_end_turn_is_cut_off"
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

A new command and a shared transcript classifier list each lane's last turn. Nothing is sent to a pane.

## Evidence

Synthetic-transcript tests cover each kind of last turn; the stub-herdr tests cover lane-to-pane matching.

## Result

The command lists one line per lane.

## Watch

None.

## Back-out

Remove the command and lib/cut_off_turn.py.

