---
type: "Change"
change_type: "fixed"
title: "Bound criteria dry-run checks to one time budget"
description: "Criteria dry runs stream verdicts and report checks they could not start within the shared time budget."
generated: {"by": "process:pi", "at": "2026-12-09T23:59:05-06:00"}
seq: 9
kind: "fix"
components: ["agent/plan-verifier"]
evidence: ["focused regression"]
watches: []
test: "tests/scripts/test_criteria_dry_run.py::DryRunBudgetTest.test_a_slow_check_leaves_explicit_verdicts_for_the_rest_of_the_report"
---

## Change

`criteria_dry_run.py` flushes each verdict and applies one time budget across the run. It reports a timed-out command and flags unstarted commands as broken without giving them an exit code. The default leaves one minute before the 600-second caller limit.

## Evidence

focused regression

## Result

On the old command a check after a timeout still ran; now the dry run reports that it did not run, and preserves the earlier successful check and the timeout verdict.

## Watch

-

## Back-out

Revert the script change and its regression case together.
