---
type: "Change"
change_type: "changed"
title: "Hillclimb queue template: Done when asks for a command or file read"
description: "The Done when line of the hillclimb queue template asks for a command or a file read that shows the result, and names a test only for a bug that loses work, writes a wrong record, crashes or ships a defect unseen."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-11-30T16:04:32-06:00"}
seq: 9
kind: "fix"
components: ["skill/hillclimb"]
evidence: ["search"]
watches: []
test: ""
asked: ""
proof: []
unmeasured: ""
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

The Queue template in the hillclimb skill asks under `## Done when` for a command or a file read that shows the result. It names a test only for a bug that loses work, writes a wrong record, crashes or ships a defect unseen. It no longer asks for a check that fails before and passes after.

## Evidence

A search of the skill file finds the new line and no longer finds the old one.

## Result

The queue items that hillclimb writes ask for a command or a file read in place of a test by default.

## Watch

The meter runs after the next /code: a queue item's Done when line names a command or a file read.

## Back-out

Revert the Phase 4 commit.
