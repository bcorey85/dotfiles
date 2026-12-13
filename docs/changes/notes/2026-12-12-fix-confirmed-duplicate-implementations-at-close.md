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
evidence: ["user ruling", "rule meter"]
watches: []
asked: "2026-12-12: after a close-branch bench round, duplicated code found at close is fixed in the same pass, not deferred"
unmeasured: "The final wording, with the public-contract and design-ask qualifier, has zero counted meter runs. Its repeat run was excluded: the independent scorer check (agent-evals #509) rejects it because it predates an independent scorer handoff, and it is not sealed after the fact. Both smoke arms ran but do not count. Ships as an unmeasured user-rule on the user's ruling (2026-12-13)."
queue: "548"
---

## Change

In `claude/.claude/skills/close-branch/SKILL.md`, the Step 3 blocking bullet adds confirmed duplicate implementations of the same behavior that can be consolidated without changing a public contract or resolving a design ask: the item cites both sites and the coder reuses one implementation, even when the copies agree today. The non-blocking bullet now defers every remaining should-fix item. Both edits are pure insertions.

## Evidence

The user ruled that a duplicated block found at close belongs in the immediate fix pass. Severity grades stay as they were: this is a close-branch routing exception, not a must-fix grade.

## Result

Ticket AC asks still go to the user. A duplicate whose consolidation changes a public contract or needs a design ruling keeps its ask routing (user ruling 2026-12-12 after review). Similar-looking code with different behavior, stale docs, out-of-bar test requests and repo limits keep their current routing. No new gate, reviewer or dispatch.

Prior wording only, not evidence for the final text. Rule meter on Opus 5.5, 8 runs per arm, on the clause before the public-contract qualifier: with the rule on, the confirmed duplicate went to the coder in 8 of 8 runs; with it off (the parent), 0 of 8 (+100 points). All 16 runs sent both defects to the coder and deferred the stale docs and the wording test.

## Watch

Check the next close passes for duplicates sent to the coder with both sites cited, and for any look-alike code with different behavior wrongly consolidated.

## Back-out

Remove the two inserted fragments from the Step 3 bullets; the old text returns exactly.
