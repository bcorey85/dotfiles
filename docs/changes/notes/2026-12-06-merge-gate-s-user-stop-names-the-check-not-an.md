---
type: "Change"
change_type: "changed"
title: "Merge gate's user stop names the check, not an approval"
description: "When the merge gate stops at a check only the user clears, its user line names that check and gives the land_lane.py line, with no claim that the lane needs the user's approval."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-06T20:20:32-06:00"}
seq: 35
kind: "user-rule"
components: ["script/merge-gate"]
evidence: ["judgment"]
watches: []
test: ""
asked: "2026-12-06: asked by the user"
proof: []
unmeasured: "No intake metric reads the gate's stop text."
---

## Change

`merge_gate.py` `user_line` now prints `user: <lane> stopped at the <failed check(s)>, which the gate does not clear; the land_lane.py line lands it: <command>`, naming only the user checks (paths, excluded) that failed. The old text said the lane needed the user's approval.

## Evidence

The user ruled that a finished, green lane lands without asking them. Sessions read the old line as an order to ask the user before every landing.

## Result

The stop names what blocked the gate. A session no longer reads it as an approval request. `test_merge_gate.py`: 62 tests, 0 failed.

## Watch

None. No intake number reads the gate's stop text.

## Back-out

Restore the old return string in `user_line`.
