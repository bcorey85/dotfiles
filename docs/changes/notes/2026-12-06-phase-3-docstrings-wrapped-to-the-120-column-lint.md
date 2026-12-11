---
type: "Change"
change_type: "fixed"
title: "Phase 3 docstrings wrapped to the 120-column lint limit"
description: "Two Phase 3 docstrings are re-wrapped to fit the 120-column lint limit."
generated: {"by": "claude-code/claude-sonnet-5-5", "at": "2026-12-06T22:53:45-06:00"}
seq: 46
kind: "fix"
components: ["script/review-core"]
evidence: ["none"]
watches: []
test: ""
---

## Change

A docstring in `claude/.claude/scripts/lib/plan_criteria.py` and one in `claude/.claude/scripts/tools/queue_ticket.py` are re-wrapped to the 120-column lint limit. No code changes.

## Evidence

None: whitespace-only docstring re-wrap.

## Result

Not measured.

## Watch

None.

## Back-out

Revert the commit.
