---
type: "Change"
change_type: "removed"
title: "loop_transcript drops helpers nothing calls"
description: "loop_transcript.py loses written_paths, two of its line helpers and the prompt field, which had only test callers; fork_write_scope's docstring loses a paragraph about a check the gate no longer makes."
generated: {"by": "claude-code/claude-opus-5-5", "at": "2026-12-07T07:53:04-06:00"}
seq: 7
kind: "fix"
components: ["script/loop-transcript", "script/fork-write-scope"]
evidence: ["caller sweep"]
watches: []
test: ""
queue: "141"
---

## Change

`lib/loop_transcript.py` deletes `written_paths`, `call_paths_by_id`, `recorded_after` and the `LoopTranscript.prompt` field, with the tests of the deleted functions. `refused_call_ids` stays: `gates/overload_retry.py` reads it. `gates/fork_write_scope.py` deletes its docstring paragraph about `asks_launch_pending` and review-stop.md, a check no code makes.

## Evidence

An `rg` sweep of dotfiles and agent-evals finds no non-test caller of the deleted names and no reader of `asks_launch_pending`. The hand-back fields stay: `code_wait.py`, `open_child_gate.py` and `fork_children.py` read them.

## Result

The callers' test files (loop_transcript, code_wait, open_child_gate, fork_children, fork_close_pass, code_fork_runs, lane_status, cut_off_turn, transcript_waste, fork_review_gate, user_prompts, fork_write_scope, overload_retry, gate_replay): all pass.

## Watch

None.

## Back-out

Revert the commit.
