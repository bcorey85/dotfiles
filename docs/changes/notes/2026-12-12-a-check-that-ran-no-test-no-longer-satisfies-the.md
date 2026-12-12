---
type: "Change"
change_type: "fixed"
title: "A check that ran no test no longer satisfies the full-check receipt"
description: "An exit 0 from a test command whose output says no test ran, and shows no passed test, leaves an unsatisfied receipt, so no review credit is recorded."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-12T17:12:04-06:00"}
seq: 48
kind: "fix"
components: ["script/full-check"]
evidence: ["census"]
watches: []
test: "tests/scripts/test_full_check_receipt.py::CreditAfterCheckTest.test_a_test_command_that_ran_no_test_earns_no_credit"
---

## Change

full_check.py marks the finished row unsatisfied when the verdict is no tests ran and the output shows no passed test, in a CI repo too. A run that also passed tests keeps its receipt. A CI repo's no-test run now reads `unverified` in place of `passed (check only; CI runs the full suite)`.

## Evidence

census

## Result

loop_credit.py record refuses credit after a run that ran no test and shows no passed test. A run that also passed tests keeps its credit.

## Watch

-

## Back-out

-
