---
type: "Change"
change_type: "fixed"
title: "full_check does not credit a red or unreadable --ci-gate run with the setting on"
description: "With the suites-on-GitHub setting on, full_check --ci-gate falls back to the setting's skip only for a green run the tree moved past; a red, unfinished, unnamed or unreadable run leaves the receipt unsatisfied."
generated: {"by": "claude-code/claude-fable-5-2", "at": "2026-12-07T09:25:47-06:00"}
seq: 9
kind: "fix"
components: ["script/full-check"]
evidence: ["census"]
watches: []
test: "tests/scripts/test_full_check.py::FullCheckTest.test_main_with_an_on_setting_does_not_credit_a_red_ci_gate_run"
---

## Change

lib/ci_run.py run_verdict gives the reason with a kind (RUN_VERIFIED, RUN_BEHIND_TREE, RUN_UNVERIFIED) and replaces unverified_reason. full_check.py drops the CI gate only on RUN_BEHIND_TREE with the setting on; every other unverified run fails closed. The run's result check and its head check are two helpers in lib/ci_run.py, so the verdict tells them apart.

## Evidence

census: agent-evals #178 item 1; reproduced with a fake gh on the full_check.py command before and after.

## Result

A red --ci-gate run with the setting on: before, `not run (skipped by the suites-on-GitHub setting)`, satisfied; after, `not run (CI gate: ...); not verified: ...`, unsatisfied. A green run behind the tree still gives the setting's skip.

## Watch

-

## Back-out

-
