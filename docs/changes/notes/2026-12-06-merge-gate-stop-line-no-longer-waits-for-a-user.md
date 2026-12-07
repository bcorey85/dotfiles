---
type: "Change"
change_type: "changed"
title: "merge_gate stop line no longer waits for a user approval"
description: "merge_gate's paths/excluded stop names the failed check and the land_lane.py line the session runs, with no approval wait."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T21:54:51-06:00"}
seq: 39
kind: "user-rule"
components: ["script/merge-gate"]
evidence: ["user-ruling"]
watches: []
test: ""
asked: "2026-12-06: the yes to start a lane also covers landing it, and the user does not approve merges"
---

## Change

`tools/merge_gate.py` drops "once the user approves" from its docstring (exit 3) and from the stop line for a `paths`
or `excluded` check. The stop line names the failed check and the `land_lane.py` command the session runs.

## Evidence

User ruling 2026-12-06, relayed by the orchestrating session.

## Result

Not measured; `test_merge_gate.py` passes.

## Watch

None.

## Back-out

Revert the commit.
