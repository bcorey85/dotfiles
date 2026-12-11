---
type: "Change"
change_type: "fixed"
title: "Close-branch ticket-only run on a queue item reaches review credit"
description: "A ticket-only /close-branch on a queue issue with no criteria heading gets from Step 1 to review credit with no hand edit and no exit-2 retry."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-07T18:53:22-06:00"}
seq: 31
kind: "fix"
components: ["skill/close-branch", "script/queue-ticket", "script/resolve-task-dir", "script/review-driver", "script/verifier-rows"]
evidence: ["sightings"]
watches: []
test: ""
---

## Change

queue_ticket.py takes the ticket path as optional: with issues only, it writes 00-ticket.md in the folder `resolve-task-dir.sh --branch-home` prints (the branch's ticket key, else the branch name with `/` as `-`). The resolver with no argument on a branch with no ticket key now resolves that folder, so `review_driver --criteria ''` finds the ticket. When the issues hold no criteria, queue_ticket names the one drafting step (spec-criteria writes acceptance-criteria.md beside the ticket; owner `plan`), and the driver's no-criteria refusal names the same step. The driver's exit-4 ticket-only advice names the `--branch-home` folder. `review_driver --plan` takes a folder: its plan file, or no plan when it holds none. The skill's ticket-only line names the issue form (url or owner/name#n) and the branch folder. Zero criteria still never passes. One resolver function (`branch_ticket`) owns the branch's ticket key for both the branch folder and the no-argument lookup.

## Evidence

Six lane sightings on 2026-12-07 (agent-evals #238).

## Result

Proof: this lane's own /close-branch on #238 (no criteria heading) — see the lane report.

## Watch

-

## Back-out

Revert the commit; ticket-only closes need a hand-placed ticket and criteria again.
