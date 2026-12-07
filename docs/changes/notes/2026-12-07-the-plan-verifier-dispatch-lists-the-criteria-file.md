---
type: "Change"
change_type: "fixed"
title: "The plan-verifier dispatch lists the criteria-file ids beside the ticket labels"
description: "With a ticket criteria list and an acceptance-criteria.md, the dispatch names each AC id no ticket line lists, so the verifier gives each its own row."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-07T15:55:30-06:00"}
seq: 24
kind: "fix"
components: ["script/verifier-rows"]
evidence: ["census"]
watches: []
test: ""
queue: "251"
---

## Change

`verifier_rows.verifier_prompt` adds one `criteria file ids:` line naming the ids that no ticket line lists, with the file path, one row each beside the ticket label rows.

## Evidence

census

## Result

Before, two lanes saw the verifier verdict the Ticket rows only and the AC ids come back missing. Replay: a live plan-verifier run on this branch's own plan folder (five Done-when items, AC1-AC5) returned a row for every Ticket label and every AC id; no row came back `not verdicted by plan-verifier`.

## Watch

-

## Back-out

Revert the commit.
