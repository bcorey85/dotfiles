---
type: "Change"
change_type: "fixed"
title: "Skip missing unwritten subagent transcript in branch_facts turn hook"
description: "Stop recording a turn hook ENOENT failure when SubagentStop fires for a subagent that never wrote a transcript file."
generated: {"by": "agy/gemini", "at": "2026-12-13T09:33:42-06:00"}
seq: 3
origin: "session-report"
kind: "fix"
components: ["script/branch-facts"]
evidence: ["session-report"]
watches: []
test: "tests/scripts/test_branch_facts.py::BranchFactsTest.test_subagent_stop_with_unwritten_transcript_logs_no_failure_while_pending_loss_still_fails"
---

## Change

In `claude/.claude/scripts/telemetry/branch_facts.py`, `record_turn_batch` now returns cleanly without recording a `_failed.jsonl` entry when `SubagentStop` fires for a subagent transcript that does not exist on disk and has `offset == 0` with no `pending` bytes. Missing main-session transcripts, previously-read transcripts, and lost transcripts with pending bytes still fail and record to `_failed.jsonl`.

## Evidence

Live `/close-branch` Step 6 sighting on 2026-12-12 (#444): `log_branch_row.py` exited 4 with `hook: turn: ENOENT` for a never-written subagent transcript.

## Result

Unwritten subagent transcripts no longer cause false `hook` failures on branch recaps while genuine missing transcript evidence is preserved.

## Watch

-

## Back-out

Revert the early return in `record_turn_batch` in `claude/.claude/scripts/telemetry/branch_facts.py`.
