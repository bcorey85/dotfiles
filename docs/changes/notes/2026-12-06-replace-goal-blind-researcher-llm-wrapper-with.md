---
type: "Change"
change_type: "changed"
title: "Replace goal-blind-researcher LLM wrapper with deterministic research script"
description: "Replaces agents/goal-blind-researcher.md (which busy-waited 186-261 Glob calls per dispatch, burning 68.8M cache read in wks 45-48) with a deterministic CLI script goal_blind_research.py driving spec-questions -> spec-leak-check -> spec-research."
generated: {"by": "antigravity/gemini-4-neon", "at": "2026-12-06T15:00:01-06:00"}
seq: 9
kind: "fix"
components: ["agent/goal-blind-researcher", "skill/eng-spec", "agent/spec-research"]
evidence: ["work-log"]
watches: []
test: "tests/scripts/test_goal_blind_research.py::TestGoalBlindResearch::test_clean_pass_keeps_leak_check_and_research_goal_blind"
---

## Change

- Added `claude/.claude/skills/eng-spec/scripts/goal_blind_research.py` to run `spec-questions`, `spec-leak-check`, the bounded 2-cycle repair loop, and `spec-research` synchronously via `claude -p --agent`.
- Deleted `claude/.claude/agents/goal-blind-researcher.md` and removed its rows from `docs/rule-anchors.md`.
- Updated `claude/.claude/skills/eng-spec/phases/2-research.md` and `claude/.claude/README.md` to invoke `goal_blind_research.py`.

## Evidence

work-log: `data-ingest/agent-tokens.txt` (ISO weeks 202645-202648, 20 dispatches, 1,755 requests, 68.8M cache read, 233.7K output) corroborated by `agent-ledger` transcripts showing 186-261 consecutive `Glob` busy-wait calls per dispatch after commit `fb8643a99`.

## Result

Deletes `agents/goal-blind-researcher.md`, eliminates 100% of wrapper tokens and Glob spin loops, and enforces goal-blindness structurally in Python.

## Watch

-

## Back-out

Restore `claude/.claude/agents/goal-blind-researcher.md`, its `docs/rule-anchors.md` rows, `spec_budget_gate.py`, and `2-research.md`, and remove `goal_blind_research.py`.
