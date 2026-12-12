---
type: "Change"
change_type: "fixed"
title: "Read verifier details from the report and branch recap status from stderr"
description: "The review loop passes the original criteria input and reads only verdict and counts from JSON. Close passes the folder on ticket-only runs and reports recap failures without claiming the write succeeded."
generated: {"by": "openai-codex/gpt-6.2-sol", "at": "2026-12-12T11:08:24-06:00"}
seq: 20
kind: "procedure-rule"
components: ["skill/close-branch"]
evidence: ["census"]
watches: []
proof: ["Focused test_verifier_rows.py: RecordVerbTest printed the verdict and two counts and retried a failed write without duplicating the run.", "Focused test_log_branch_row.py: LogBranchRowTest exercised --task-dir and exit 4; the prompt path itself was inspected, not run in Claude."]
---

## Change

The review loop passes the original criteria input and reads only verdict and counts from JSON. Close passes the folder on ticket-only runs and reports recap failures without claiming the write succeeded.

## Evidence

census

## Result

The review loop passes the original criteria input and reads only verdict and counts from JSON. Close passes the folder on ticket-only runs and reports recap failures without claiming the write succeeded.

## Watch

-

## Back-out

-
