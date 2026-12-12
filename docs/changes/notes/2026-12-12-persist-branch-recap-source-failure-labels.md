---
type: "Change"
change_type: "fixed"
title: "Persist branch recap source failure labels"
description: "Record branch recap source failures in the appended row, including both size and commit counts when there is no merge base."
generated: {"by": "openai-codex/gpt-6.2-sol", "at": "2026-12-12T11:16:13-06:00"}
seq: 21
kind: "fix"
components: ["script/log-branch-row"]
evidence: ["census"]
watches: []
test: "tests/scripts/test_log_branch_row.py::LogBranchRowTest.test_an_unresolvable_base_records_size_and_commit_failures"
---

## Change

Include size, commits, plan, ticket and prior recap failures in the branch row's ordered `failed` list. Missing the merge base marks both size and commits. The script owner line identifies when rows are appended and which row counts.

## Evidence

census

## Result

A partial row retains the failed source labels alongside the available fields. Diagnostics and exit 4 still reach the caller.

## Watch

-

## Back-out

-
