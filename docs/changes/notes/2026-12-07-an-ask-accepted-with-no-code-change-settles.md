---
type: "Change"
change_type: "fixed"
title: "An ask accepted with no code change settles without a fix round"
description: "review_core rule --decision accept with a reason that says no code change marks the ask skipped with that reason instead of queueing a fix pass."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-07T07:12:51-06:00"}
seq: 4
kind: "fix"
components: ["script/review-core"]
evidence: ["incident"]
watches: []
test: ""
---

## Change

`review_core.py rule` reads the accept reason with `ruled_change_text.is_no_code_ruling`. A no-code accept sets the ask `skipped`, with the reason as its skip reason, so the loop ends or goes on without a fix pass for it. A reason that also asks for a test edit stays a fix.

## Evidence

agent-evals #194: a lane's resumed review ran a fix round for accepted asks that needed no code change.

## Result

Review tests pass; a smoke run of start, record, rule on a temp repo ends `done` with the ask in `skipped`.

## Watch

None.

## Back-out

Revert the commit; every accepted ask is a fix item again.
