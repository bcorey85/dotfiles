---
type: "Change"
change_type: "added"
title: "The Stop hook asks for one timed retry when a /code run dies on a server error"
description: "A main session whose /code run died on an overload or 5xx error is sent back, once per stop chain, to launch a timed wait that names the run."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-11-30T02:01:55-06:00"}
seq: 1
kind: "fix"
components: ["script/staged-claim-gate", "script/overload-retry"]
evidence: ["tests"]
watches: []
test: "tests/scripts/test_overload_retry.py::OverloadRetryTest::test_incident_notice_blocks_with_the_whole_wait_command"
---

## Change

`gates/overload_retry.py` (new) reads the last 8 MB of the transcript on Stop. When a /code run (or /claude:code) ended with status `failed` and a server error (`server_error` or an HTTP 5xx), and the session has launched no background wait that names the run and has not relaunched it, `staged_claim_gate.py` blocks the stop with a two-line reason: the whole wait command (`sleep 300; echo "Send <id> a message to go on"`), then the SendMessage and the blocker rule. One retry covers the whole spell: after a wait, later failures pass until a /code run finishes or the user types. 429, login failures, headless sessions, other forks and quoted notice text never block. An unreadable transcript fails open with one stderr line that names the check. The code skill names come from `lib/code_fork_runs.py`.

## Evidence

Tests:

- `tests/scripts/test_overload_retry.py` (the real gate by subprocess, over records built from real notices)

Replay: the new notice parse reads all 1,553 delivered /code notices in `~/.claude/projects`, with exactly two server failures (the incident's `af1cd5adefb0ee435` and `af510fee3910ad97d`). The incident transcript cut after line 1129 blocks naming `af510fee3910ad97d`; cut after line 1106 it passes.

## Result

Added Stop time, median of 20 gate runs: +26.9 ms on a 4.4 MB transcript (56.0 to 82.9 ms) and +16.5 ms on the largest, 139 MB (55.8 to 72.3 ms). Without the change a session sits idle for hours after a /code run dies on an overload error.

## Watch

—

## Back-out

Revert the change; a dead /code run is no longer sent back for a retry.
