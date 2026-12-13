---
type: "Change"
change_type: "fixed"
title: "Hide stale criteria when verifier recording is unfinished"
description: "An unfinished verifier recording reports criteria_state in a branch recap instead of reusing a previous verdict."
generated: {"by": "openai-codex/gpt-6.2-sol", "at": "2026-12-12T11:33:40-06:00"}
seq: 24
kind: "fix"
components: ["script/log-branch-row"]
evidence: ["reproduction"]
watches: []
test: "tests/scripts/test_verifier_rows.py::RecordVerbTest.test_a_failed_new_verdict_does_not_leave_an_earlier_pass_in_the_recap"
---

## Change

An unfinished verifier recording reports criteria_state in a branch recap instead of reusing a previous verdict.

## Evidence

Focused local command run. Reproducer: `tests/scripts/test_verifier_rows.py::RecordVerbTest.test_a_failed_new_verdict_does_not_leave_an_earlier_pass_in_the_recap`.

## Result

An unfinished verifier recording reports criteria_state in a branch recap instead of reusing a previous verdict.

## Watch

-

## Back-out

-
