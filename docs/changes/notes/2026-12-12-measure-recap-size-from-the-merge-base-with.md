---
type: "Change"
change_type: "fixed"
title: "Measure recap size from the merge base with renames"
description: "Persist the merge-base commit and use normal Git rename detection for change and addition counts."
generated: {"by": "openai-codex/gpt-6.2-sol", "at": "2026-12-12T11:08:21-06:00"}
seq: 16
kind: "fix"
components: ["script/log-branch-row"]
evidence: ["census"]
watches: []
test: "tests/scripts/test_log_branch_row.py::LogBranchRowTest.test_a_moving_base_ref_is_resolved_to_the_merge_base"
---

## Change

Persist the merge-base commit and use normal Git rename detection for change and addition counts.

## Evidence

census

## Result

Persist the merge-base commit and use normal Git rename detection for change and addition counts.

## Watch

-

## Back-out

-
