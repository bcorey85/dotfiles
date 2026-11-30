---
type: "QueueItem"
title: "An ad hoc python script run by an agent has no memory cap and can end every session"
description: "An agent's own script that reads a large input is held under a memory cap, so one script cannot kill every herdr session"
generated: {"by": "claude-opus-5-5/main", "at": "2026-11-29T08:09:30-06:00"}
kind: "chore"
status: "running"
rank: 100024
blocked_by: []
source: "claude/.claude/scripts/gates/quality_check_cap.py"
components: ["script/quality-check-cap"]
not_dup: "the closed items cap test runs and the diff viewer; this process was a scratchpad script, which no cap covers"
hotfix: "One uncapped script ended every session on 2026-11-29; that it loses work in flight is inferred, and the script behind it is not proven"
---

## Context
2026-11-29 06:54:44 CST: a global out-of-memory kill took down the terminal scope that held herdr and every Claude session, until 08:06. The kernel table shows one python3 started by `timeout` at 8.8 GB. Likely a reviewer subagent's scratchpad script that held an `rg` over all transcripts in memory (time and command form match; pid to script not proven). The test-run cap does not cover a script that is not a test run.

## Done when
A scratchpad script run by an agent that allocates over the cap is killed alone, with a test that shows it, and an ordinary short script still runs with no extra step.

Deletes: nothing.
