---
type: "Change"
change_type: "fixed"
title: "Warn at plan finalization when no full check resolves"
description: "Plan finalization reports a missing full-check route before implementation."
generated: {"by": "pi/gpt-6.2-astra", "at": "2026-12-10T01:05:41-06:00"}
seq: 3
kind: "fix"
components: ["script/plan-check"]
evidence: ["reproduction"]
watches: []
test: ""
queue: "407"
---

## Change

Reuse the normal check resolver on finalization and warn when neither configuration nor discovery provides a full check.

## Evidence

In a disposable repo, the CLI warned with no check and stayed quiet after the repo declared one. Both valid plans exited zero.

## Result

The missing check is visible before /code. The warning does not write a receipt, grant review credit, or require a repo edit.

## Watch

-

## Back-out

Revert the finalization warning.
