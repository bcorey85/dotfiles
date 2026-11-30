---
type: "QueueItem"
title: "Memory-cap deny text teaches a test command whose pipe into tail hides a failing exit"
description: "A test run the hook suggests keeps its real exit code, so a failing suite is never read as a pass and committed."
generated: {"by": "claude-opus-5-5/main", "at": "2026-11-27T10:48:48-06:00"}
kind: "chore"
status: "running"
rank: 9023
blocked_by: []
source: "claude/.claude/scripts/lib/memory_cap_scope.py"
components: ["script/memory-cap-scope"]
not_dup: "the 2026-10-26 change stops a piped runner being failed as matching no test; this one is the exit code the pipe hides from the caller"
---

## Context
The memory-cap hook's deny text gives the example form python3 -m unittest discover piped into tail -20. A pipe or a semicolon into tail returns tail's exit code. On 2026-11-27 a backgrounded suite written as test-run-into-log then tail exited 0 while 1 test failed and 2 errored; the session read the completion notice as green and committed before reading the log. Only a rejected push stopped it.

## Done when
- The hook's example forms keep the test runner's exit code (for example set -o pipefail, or the runner's own exit printed after the tail).
- A test under tests/scripts asserts every example command in the deny text exits non-zero when the runner fails.
- What it lets the toolkit delete: nothing.
