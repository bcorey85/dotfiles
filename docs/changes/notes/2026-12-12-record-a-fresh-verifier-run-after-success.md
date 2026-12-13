---
type: "Change"
change_type: "fixed"
title: "Record a fresh verifier run after success"
description: "A completed recording retires its retry identity, so a later session records a new run for the same report and HEAD."
generated: {"by": "openai-codex/gpt-6.2-sol", "at": "2026-12-12T11:33:39-06:00"}
seq: 23
kind: "fix"
components: ["script/verifier-rows"]
evidence: ["reproduction"]
watches: []
test: "tests/scripts/test_verifier_rows.py::RecordVerbTest.test_recording_an_identical_report_after_success_logs_a_new_run"
---

## Change

A completed recording retires its retry identity, so a later session records a new run for the same report and HEAD.

## Evidence

Focused local command run. Reproducer: `tests/scripts/test_verifier_rows.py::RecordVerbTest.test_recording_an_identical_report_after_success_logs_a_new_run`.

## Result

A completed recording retires its retry identity, so a later session records a new run for the same report and HEAD.

## Watch

-

## Back-out

-
