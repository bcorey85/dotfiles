---
type: "Change"
change_type: "changed"
title: "Fix confirmed duplicate implementations at close"
description: "/close-branch Step 3 sends confirmed duplicate implementations of the same behavior to the fix coder instead of deferring them."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-12T22:52:24-06:00"}
seq: 59
origin: "user"
kind: "user-rule"
components: ["skill/close-branch"]
evidence: ["user ruling"]
watches: []
asked: "2026-12-12: after a close-branch bench round, duplicated code found at close is fixed in the same pass, not deferred"
unmeasured: "Rule-meter on and off arms run on this commit by the orchestrating session; no reading yet."
queue: "548"
---

## Change

The Step 3 blocking bullet adds confirmed duplicate implementations of the same behavior: the item cites both sites and the coder reuses one implementation, even when the copies agree today. The non-blocking bullet now defers every remaining should-fix item. Both edits are pure insertions.

## Evidence

The user ruled that a duplicated block found at close belongs in the immediate fix pass. Severity grades stay as they were: this is a close-branch routing exception, not a must-fix grade.

## Result

Ticket AC asks still go to the user. Similar-looking code with different behavior, stale docs, out-of-bar test requests and repo limits keep their current routing. No new gate, reviewer or dispatch.

## Watch

Check the next close passes for duplicates sent to the coder with both sites cited, and for any look-alike code with different behavior wrongly consolidated.

## Back-out

Remove the two inserted fragments from the Step 3 bullets; the old text returns exactly.
