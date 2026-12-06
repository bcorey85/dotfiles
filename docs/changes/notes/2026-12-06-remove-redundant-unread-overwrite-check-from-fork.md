---
type: "Change"
change_type: "removed"
title: "Remove redundant unread_overwrite check from fork_write_scope"
description: "Delete lib/unread_overwrite.py (269 LOC) and its call in fork_write_scope.py; Claude Code's built-in Write guard already blocks unread and modified-since-read overwrites."
generated: {"by": "antigravity/gemini-4-neon", "at": "2026-12-06T10:14:35-06:00"}
seq: 5
kind: "fix"
components: ["script/fork-write-scope"]
evidence: ["census"]
watches: []
test: "tests/scripts/test_fork_write_scope.py::ForkWriteScopeTest.test_other_agents_and_the_main_session_pass"
queue: "land-fix-unread-overwrite-fork-and-audit-whether"
---

## Change

Delete `lib/unread_overwrite.py` (269 LOC), `tests/scripts/test_unread_overwrite.py` (770 LOC), and the `unread_overwrite_denied` call in `gates/fork_write_scope.py`. `fork_write_scope.py` now exits immediately on every non-`code-fork` Write.

## Evidence

census

## Result

Removes redundant PreToolUse transcript scanning on every Write (10,729 work Writes; 51 W49 subagent blocks, 47 on coder) that duplicated Claude Code's built-in Write read-before-write and mtime-changed checks.

## Watch

-

## Back-out

-
