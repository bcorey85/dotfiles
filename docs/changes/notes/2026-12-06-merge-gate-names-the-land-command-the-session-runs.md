---
type: "Change"
change_type: "changed"
title: "merge_gate names the land command the session runs after approval"
description: "merge_gate's user line names the land_lane.py command the session runs once the user approves, not a line to hand over."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T19:49:10-06:00"}
seq: 35
kind: "user-rule"
components: ["script/merge-gate"]
evidence: ["user-rule"]
watches: []
asked: "2026-12-06: the user ruled that once they approve a lane's work the session lands it itself, with no land or merge line handed to them."
---

## Change

merge_gate's `user:` line reads `<lane> needs the user's approval; once the user approves, run: <command>`.

## Evidence

user-rule

## Result

The gate's output matches rule 12 on master, which lets the session run land_lane.py (#104).

## Watch

-

## Back-out

Revert the commit.
