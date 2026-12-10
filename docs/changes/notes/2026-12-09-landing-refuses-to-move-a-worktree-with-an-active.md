---
type: "Change"
change_type: "fixed"
title: "Landing refuses to move a worktree with an active review"
description: "Landing stops before a pull or base merge when the worktree has an active review."
generated: {"by": "pi/openai", "at": "2026-12-09T23:58:43-06:00"}
seq: 9
kind: "fix"
components: ["script/merge-gate", "script/land-lane"]
evidence: ["census"]
watches: []
test: "tests/scripts/test_merge_gate.py::MergeGateTest.test_an_active_review_keeps_the_lane_at_its_reviewed_head"
---

## Change

`claude/.claude/scripts/tools/merge_gate.py` checks for a live review PID before pulling the lane. `claude/.claude/scripts/tools/land_lane.py` checks again immediately before each pass can merge the base. Both report the active PID and leave the review alone.

## Evidence

census

## Result

The regression advances the remote base while the review PID is live. Before the fix the gate merged and pushed; after it, the gate returns without moving either the lane HEAD or remote master.

## Watch

Covered by the CLI regression; no separate telemetry watch.

## Back-out

Revert the landing checks and their regression together.
