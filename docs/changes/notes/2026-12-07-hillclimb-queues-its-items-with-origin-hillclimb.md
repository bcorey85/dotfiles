---
type: "Change"
change_type: "changed"
title: "Hillclimb queues its items with origin hillclimb"
description: "Both gh_queue.py new commands in the hillclimb skill pass --origin hillclimb, so the queue can count how many hillclimb items land."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-07T13:38:46-06:00"}
seq: 17
kind: "user-rule"
components: ["skill/hillclimb"]
evidence: ["judgment"]
watches: []
test: ""
asked: "2026-12-07: record where each queue item came from so each source can be priced"
proof: []
unmeasured: "A flag on a command line, not a reworded rule; agent-evals gh_queue.py new now refuses an item without --origin."
---

## Change

The candidate and collapse queue commands in hillclimb/SKILL.md pass `--origin hillclimb`.

## Evidence

user request, 2026-12-07: price each source of queue items (agent-evals #234).

## Result

Every item a hillclimb run queues carries the `origin:hillclimb` label, and `gh_queue.py origins` counts its done and dropped items.

## Watch

-

## Back-out

Revert this commit; hillclimb's `new` calls then fail the origin check in gh_queue.py.
