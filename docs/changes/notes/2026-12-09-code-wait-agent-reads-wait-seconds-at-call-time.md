---
type: "Change"
change_type: "fixed"
title: "code_wait agent reads WAIT_SECONDS at call time"
description: "code_wait.agent_report reads WAIT_SECONDS when called, so a patched wait reaches it; test_code_wait.py drops from 722.4 s to 2.4 s."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-09T10:33:34-06:00"}
seq: 2
kind: "fix"
components: ["script/code-wait"]
evidence: ["judgment"]
watches: []
test: ""
queue: "357"
---

## Change

`agent_report` takes `seconds=None` and reads `WAIT_SECONDS` at call time. Before, the default was bound at def time, so the tests' patch of `WAIT_SECONDS` to 0 never reached it and each still-working case slept 90 s.

## Evidence

judgment

## Result

`tests/parallel_tests.py test_code_wait.py`, 2 slots, 8 GB cap, same machine: 722.4 s before (two runs), 2.4 s after. 20 tests pass both times.

## Watch

-

## Back-out

-
