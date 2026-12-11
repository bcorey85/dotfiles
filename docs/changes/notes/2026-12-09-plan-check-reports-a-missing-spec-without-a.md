---
type: "Change"
change_type: "fixed"
title: "Plan check reports a missing spec without a traceback"
description: "Checking an explicit path to a missing spec now prints a one-line error naming the path."
generated: {"by": "process:pi", "at": "2026-12-09T20:04:31-06:00"}
seq: 8
kind: "fix"
components: ["script/plan-check"]
evidence: ["session"]
watches: []
test: "tests/scripts/test_plan_check.py::PlanCheckCliTest::test_check_missing_spec_reports_path_without_traceback"
---

## Change

Like an empty plan folder, a missing spec prints a diagnostic to stdout and exits 1.

## Evidence

Session report and CLI reproduction.

## Result

Checking a missing spec in a ticket-only directory exits 1 and names the missing path, without claiming the ticket passed verification.

## Watch

-

## Back-out

Revert the plan-check change.
