---
type: "Change"
change_type: "fixed"
title: "Report branch recap append outcomes as JSON"
description: "Push diagnostics read the recap writer JSON to distinguish an appended partial row from a failed append without parsing stderr."
generated: {"by": "openai-codex/gpt-6.2-sol", "at": "2026-12-12T11:33:43-06:00"}
seq: 28
kind: "fix"
components: ["script/log-branch-row"]
evidence: ["reproduction"]
watches: []
test: ""
---

## Change

Push diagnostics read the recap writer JSON to distinguish an appended partial row from a failed append without parsing stderr.

## Evidence

The local recap CLI run returned exit 4 with appended true for a partial row and false for a blocked sink.

## Result

Push diagnostics read the recap writer JSON to distinguish an appended partial row from a failed append without parsing stderr.

## Watch

-

## Back-out

-
