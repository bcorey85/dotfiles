---
type: "Change"
change_type: "fixed"
title: "Bound criteria dry-run checks to one time budget"
description: "Criteria dry runs stream verdicts and report checks they could not start within the shared time budget."
generated: {"by": "process:pi", "at": "2026-12-09T23:59:05-06:00"}
seq: 9
kind: "fix"
components: ["agent/plan-verifier"]
asked: "2026-12-10: The user directed landing the criteria dry-run fix after being told about the plan-verifier HOLD. This ruling applies only to issue 379."
evidence: ["focused regression"]
watches: []
test: "tests/scripts/test_criteria_dry_run.py::DryRunBudgetTest.test_a_slow_check_leaves_explicit_verdicts_for_the_rest_of_the_report"
---

## Change

`criteria_dry_run.py` flushes each verdict and applies one time budget across checks. The default check budget is 540 seconds, 60 seconds below the caller limit; setup and plan parsing happen before the budget starts.

## Evidence

focused regression

## Result

Once timeout cleanup returns, the dry run prints the timed-out check’s verdict. It marks each remaining otherwise runnable command `BROKEN` without an exit code and flags that the command did not run.

## Watch

-

## Back-out

Revert the script change and its regression case together.
