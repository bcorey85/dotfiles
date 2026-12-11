---
type: "Change"
change_type: "changed"
title: "Queue form cut from queue_ticket and the criteria owner"
description: "queue_ticket takes GitHub issue refs only, and criteria_owner reads issue Source lines only; the ~/agent-evals/queue folder and slug form are gone."
generated: {"by": "claude-opus-5-5/main", "at": "2026-12-07T01:00:00-06:00"}
seq: 1
kind: "user-rule"
components: ["script/queue-ticket", "script/plan-format"]
evidence: ["judgment"]
watches: []
test: "tests/scripts/test_queue_ticket.py"
asked: "2026-12-06: collapse the branch-verify stack onto review_driver (#137); queue form cut (G3)"
proof: []
unmeasured: "Owner read of old lane tickets that carry a queue Source line, run by hand on a real ticket."
---

## Change

queue_ticket refuses a ref that is not a GitHub issue (exit 2, naming the issue forms). plan_criteria no longer reads queue items, queue paths in free text or a queue item's `generated.by`; a ticket with no issue Source line is `plan` without a criteria heading and `user` otherwise.

## Evidence

user request: cut the queue form (G3); the slug and queue-owner tests are deleted with it.

## Result

An old ticket with a queue Source line still prints an owner and does not raise.

## Watch

-

## Back-out

Revert this commit; the queue form returns.
