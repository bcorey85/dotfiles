---
type: "Change"
change_type: "changed"
title: "eng-spec writes a ticket from queue items with the queue_ticket script"
description: "eng-spec phase 1 names the queue_ticket script for a ticket made of queue items, in place of a hand-written Source line."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-28T21:52:11-06:00"}
seq: 6
kind: "structured"
components: ["skill/eng-spec"]
evidence: ["rule meter", "incident"]
watches: []
test: ""
asked: ""
proof: ["2026-11-28-the-eng-spec-queue-ticket-sentence-makes-a-lane"]
unmeasured: "No intake number reads how a lane writes its ticket; the meter grades the reply, 9 runs per arm."
impact: {"metric": "", "before": "", "after": "", "unit": "", "finding": ""}
---

## Change

`eng-spec/phases/1-ticket.md` step 3: for one or more files under `~/agent-evals/queue/`, run `queue_ticket.py <task dir>/00-ticket.md <slug>...` in place of the hand `Write`. The sentence replaces the one-file `Source:` sentence.

## Evidence

Incident: a lane ticket copied four session-written queue items with no Source line and read as `user`. The old sentence covered one file only.

## Result

Rule meter, 9 runs per arm, detector `queue_ticket_script` (COMPLIED is a command that names both items), scenarios on agent-evals branch `meter/qt01`.

| Scenario | Text | On | Off | Verdict |
|---|---|---|---|---|
| QT01 | the eng-spec sentence | 9/9 | 0/9 | MOVES |
| QT02 | verify-branch exit 4 row, "do what the message says" | 9/9 | 9/9 | ALREADY |
| QT02B | verify-branch exit 4 row as it stands, with the new message | 9/9 | 9/9 | ALREADY |

The QT01 sentence ships. The QT02 row edit is not made: the exit 4 message alone makes the lane run the command, and the old row does not override it.

## Watch

—

## Back-out

Restore the one-file `Source:` sentence in step 3.
