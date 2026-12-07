---
type: "Change"
change_type: "changed"
title: "Let a session run land_lane.py once the user approves the lane"
description: "git-discipline-gate denies land_lane.py only to coders; merge_gate's user line tells the session to run it once the user approves."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T19:27:48-06:00"}
seq: 33
kind: "user-rule"
components: ["script/git-discipline-gate", "script/merge-gate"]
evidence: ["user-rule"]
watches: []
asked: "2026-12-06: the user ruled that once they approve a lane's work the session lands it itself, with no land or merge line handed to them."
---

## Change

- Rule 12 no longer denies a non-coder session's `land_lane.py` run; a coder's run stays denied.
- merge_gate's `user:` line names the command the session runs once the user approves.

## Evidence

user-rule

## Result

A session lands approved work itself (#104).

## Watch

-

## Back-out

Revert the commit.
