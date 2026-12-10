---
type: "Change"
change_type: "fixed"
title: "Plan check reports a missing spec without a traceback"
description: "An explicit spec path that cannot be read now gives a one-line check failure."
generated: {"by": "process:pi", "at": "2026-12-09T20:04:31-06:00"}
seq: 8
kind: "fix"
components: ["script/plan-check"]
evidence: ["session"]
watches: []
test: "tests/scripts/test_plan_check.py::test_check_missing_spec_reports_path_without_traceback"
---

## Change

Report the read error through the same failure path as an empty plan folder.

## Evidence

Session report and CLI reproduction.

## Result

Checking a missing spec in a ticket-only directory exits 1 and names the missing path, without claiming the ticket passed verification.

## Watch

-

## Back-out

Revert the plan-check change.
