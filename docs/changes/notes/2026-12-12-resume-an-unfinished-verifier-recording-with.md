---
type: "Change"
change_type: "fixed"
title: "Resume an unfinished verifier recording with telemetry off"
description: "A failed verifier row append can be retried without duplicating the local run or findings, even with telemetry off."
generated: {"by": "openai-codex/gpt-6.2-sol", "at": "2026-12-12T11:33:38-06:00"}
seq: 22
kind: "fix"
components: ["script/verifier-rows"]
evidence: ["reproduction"]
watches: []
test: "tests/scripts/test_verifier_rows.py::RecordVerbTest.test_record_retry_does_not_append_the_run_twice"
---

## Change

A failed verifier row append can be retried without duplicating the local run or findings, even with telemetry off.

## Evidence

Focused local command run. Reproducer: `tests/scripts/test_verifier_rows.py::RecordVerbTest.test_record_retry_does_not_append_the_run_twice`.

## Result

A failed verifier row append can be retried without duplicating the local run or findings, even with telemetry off.

## Watch

-

## Back-out

-
