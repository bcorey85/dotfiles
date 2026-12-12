---
type: "Change"
change_type: "fixed"
title: "Retry verifier logging without duplicate review rows"
description: "Use strict row writes and skip the stable IDs already appended by an earlier attempt to record the same report."
generated: {"by": "openai-codex/gpt-6.2-sol", "at": "2026-12-12T11:08:23-06:00"}
seq: 19
kind: "fix"
components: ["script/verifier-rows"]
evidence: ["census"]
watches: []
test: "tests/scripts/test_verifier_rows.py::RecordVerbTest.test_record_retry_does_not_append_the_run_twice"
---

## Change

Use strict row writes and skip the stable IDs already appended by an earlier attempt to record the same report.

## Evidence

census

## Result

Use strict row writes and skip the stable IDs already appended by an earlier attempt to record the same report.

## Watch

-

## Back-out

-
