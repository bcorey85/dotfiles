---
type: "Change"
change_type: "fixed"
title: "Fix five staged_claim_gate false positives and background launch blind spots"
description: "staged_claim_gate recognizes forked Skill and background Bash launches, interpretation phrasing, go-ahead plans, and repo-rule-reserved asks."
generated: {"by": "antigravity/gemini-4-neon", "at": "2026-12-04T21:23:40-06:00"}
seq: 15
kind: "fix"
components: ["script/staged-claim-gate"]
evidence: ["judgment"]
watches: []
test: "tests/scripts/test_announced_step.py::AnnouncedStepTest.test_forked_skill_launch_passes_report_promise_and_blocks_without_launch"
queue: "staged-claim-gate-misses-forked-skill-launches"
---

## Change

Batched five `staged_claim_gate` fixes across `user_prompts.py`, `announced_step.py`, and `permission_question.py`:

- Count forked `Skill` launches (`loop_transcript.background_fork_id`) and auto-backgrounded `Bash` results (`backgroundTaskId`) in `user_prompts.turn_launched_background`, and allow background-task progress verbs (`I'm building`, `I'm testing`) when the current turn launched background work.
- Exclude interpretation phrasing (`I'm reading X as Y`) in `announced_step.py` per-announcement so a later unstarted step in the same sentence still blocks.
- Allow proposed plans whose closing paragraph asks the user for a go-ahead (`go`, `yes`, `approve`, `proceed`).
- Allow closing permission questions in `permission_question.py` when a sentence in the reply names a repo rule (`CLAUDE.md`, `AGENTS.md`, `repo rule`, etc.) that reserves the decision for the user.

## Evidence

judgment

## Result

All five false-positive and blind-spot classes pass without weakening existing checks; covered by `test_user_prompts.py`, `test_announced_step.py`, and `test_staged_claim_gate.py`.

## Watch

-

## Back-out

Revert the branch commit on `fix/staged-claim-gate-batch`.
