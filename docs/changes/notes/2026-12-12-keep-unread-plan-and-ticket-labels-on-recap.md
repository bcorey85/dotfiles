---
type: "Change"
change_type: "fixed"
title: "Keep unread plan and ticket labels on recap refresh"
description: "A refresh without a task folder carries the prior plan and ticket failures until a close rereads those sources."
generated: {"by": "openai-codex/gpt-6.2-sol", "at": "2026-12-12T11:33:41-06:00"}
seq: 26
kind: "fix"
components: ["script/log-branch-row"]
evidence: ["reproduction"]
watches: []
test: "tests/scripts/test_log_branch_row.py::LogBranchRowTest.test_a_refresh_preserves_ticket_source_failure_until_the_ticket_is_read"
---

## Change

A refresh without a task folder carries the prior plan and ticket failures until a close rereads those sources.

## Evidence

Focused local command run. Reproducer: `tests/scripts/test_log_branch_row.py::LogBranchRowTest.test_a_refresh_preserves_ticket_source_failure_until_the_ticket_is_read`.

## Result

A refresh without a task folder carries the prior plan and ticket failures until a close rereads those sources.

## Watch

-

## Back-out

-
