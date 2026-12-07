---
type: "Change"
change_type: "changed"
title: "Close-branch routes a TRIGGERED or Collapse pass line to the recap's Next line"
description: "When concentration.py prints TRIGGERED or a Collapse pass churn line, close-branch's recap Next line starts with that /refactor simplify run instead of a passive Open items line."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-07T15:13:12-06:00"}
seq: 21
kind: "fix"
components: ["skill/close-branch", "script/concentration"]
evidence: ["judgment"]
watches: []
test: ""
proof: ["concentration.py run on this branch, 2026-12-07: Collapse pass lines name the /refactor simplify command per flagged module"]
queue: "184"
---

## Change

Close-branch Step 1: a `TRIGGERED` line or a `Collapse pass:` churn line from `concentration.py` makes the recap's `Next:` line start with that `/refactor simplify` run. The old rule listed TRIGGERED under Open items, where nothing routed it.

## Evidence

judgment: procedure rule, no rule-meter run. Proof: `concentration.py <base>` on this branch printed the churn of its files with the Collapse pass command for each file at 5 or more fix commits; the branch's own /close-branch run shows the route.

## Result

A concentrated or heavily fixed module ends the branch with a ready collapse-pass command.

## Watch

-

## Back-out

Revert the commit.
