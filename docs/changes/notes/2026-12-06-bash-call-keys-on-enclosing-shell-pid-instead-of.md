---
type: "Change"
change_type: "fixed"
title: "bash_call keys on enclosing shell pid instead of session leader"
description: "bash_call.current_call uses the enclosing shell pid (or own pid) instead of os.getsid(0) so parallel subagents and sequential Bash calls no longer collide on CallAlreadyPrintedError."
generated: {"by": "antigravity/gemini-4-neon", "at": "2026-12-06T09:52:56-06:00"}
seq: 4
kind: "fix"
components: ["skill/hillclimb"]
evidence: ["census"]
watches: []
test: "tests/scripts/test_hillclimb_reads.py::HillclimbReadsTest.test_a_second_page_in_one_bash_call_is_refused"
queue: "collapse-hillclimb-reads-py-reader-loop-so-normal"
---

## Change

Change `lib/bash_call.py` `current_call()` from `os.getsid(0)` to the enclosing shell's pid when the parent process is a shell (`bash`, `zsh`, `sh`, `dash`), else `os.getpid()`.

## Evidence

census

## Result

Parallel hillclimb readers and sequential Bash calls sharing a POSIX session leader no longer collide with `CallAlreadyPrintedError` (2,126 local hits; 84 W49 work `hillclimb_reads.py` failures), while chained `next; next` in one shell call is still refused.

## Watch

-

## Back-out

-
