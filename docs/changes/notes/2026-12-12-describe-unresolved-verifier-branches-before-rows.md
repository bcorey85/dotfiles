---
type: "Change"
change_type: "fixed"
title: "Describe unresolved verifier branches before rows are written"
description: "Warn that any criteria rows written will carry a branch failure instead of saying the rows were already written before verification."
generated: {"by": "openai-codex/gpt-6.2-sol", "at": "2026-12-12T11:33:47-06:00"}
seq: 34
kind: "fix"
components: ["script/review-driver"]
evidence: ["reproduction"]
watches: []
test: ""
---

## Change

Warn that any criteria rows written will carry a branch failure instead of saying the rows were already written before verification.

## Evidence

Inspected the warning at the branch selection call and ran the focused review driver tests.

## Result

Warn that any criteria rows written will carry a branch failure instead of saying the rows were already written before verification.

## Watch

-

## Back-out

-
