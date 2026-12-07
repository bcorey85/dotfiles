---
type: "Change"
change_type: "fixed"
title: "Plan-verifier marks a ticket item the decision log moved out as overridden"
description: "The plan-verifier prompt names overridden, never no-criterion, for a ticket item the plan or 03-decisions.md moved out of the lane, with the ruling quoted in signoff."
generated: {"by": "claude-code/claude-fable-5-2", "at": "2026-12-07T10:13:57-06:00"}
seq: 13
kind: "fix"
components: ["agent/plan-verifier"]
evidence: ["census"]
watches: []
test: ""
---

## Change

The `### Ticket ACs` bullet of `agents/plan-verifier.md` now covers a ticket AC that the plan or the plan folder's `03-decisions.md` moves out of the lane: the verdict is `overridden`, never `no-criterion`, and the recorded sign-off line goes in `signoff`.

## Evidence

census

## Result

A procedure rule, so no rule-meter arms. Proof is one real plan-verifier run (sonnet, the worktree's prompt) on a two-item ticket whose `03-decisions.md` moves item 2 out: the reply gave `Ticket #2` the verdict `overridden` with the decision line in `signoff`, and `checked_rows` accepted both rows. The ported opencode copy has no such bullet and is left as it is.

## Watch

-

## Back-out

Revert the commit.
